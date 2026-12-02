import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from core.paths import DATA_DIR
from core.protection import load_protected_folders


class Database:

    def __init__(
        self,
        db_path: str | Path | None = None,
        projects_path: str | Path | None = None,
    ):
        self.db_path = Path(db_path) if db_path is not None else DATA_DIR / "vault.db"
        self.projects_path = (
            Path(projects_path) if projects_path is not None else DATA_DIR / "projects.json"
        )
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.projects_path.parent.mkdir(parents=True, exist_ok=True)
        self._write_lock = threading.RLock()
        self._schema_ready = False
        self._fts_ready = False
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.execute("PRAGMA busy_timeout = 30000;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        conn.execute("PRAGMA temp_store = MEMORY;")
        return conn

    @staticmethod
    def _like_prefix(folder_path: str) -> str:
        """Muodostaa turvallisen LIKE-etuliitteen myös juuriasemille (esim. E:\\ -> E:\\%)."""
        return f"{folder_path.rstrip('\\/')}\\%"

    # --- Turvalliset sarakemigraatiot ---

    def _ensure_duplicates_column(self, conn: sqlite3.Connection) -> None:
        cols = [
            row[1]
            for row in conn.execute("PRAGMA table_info(scan_stats)").fetchall()
        ]
        if "duplicates" not in cols:
            conn.execute(
                "ALTER TABLE scan_stats ADD COLUMN duplicates INTEGER NOT NULL DEFAULT 0"
            )
            conn.commit()

    def _ensure_files_columns(self, conn: sqlite3.Connection) -> None:
        if self._schema_ready:
            return

        cols = [
            row[1]
            for row in conn.execute("PRAGMA table_info(files)").fetchall()
        ]

        if "content_text" not in cols:
            conn.execute(
                "ALTER TABLE files ADD COLUMN content_text TEXT NOT NULL DEFAULT ''"
            )

        cloud_columns = [
            ("cloud_provider", "TEXT NOT NULL DEFAULT 'local'"),
            ("cloud_status", "TEXT NOT NULL DEFAULT 'synced'"),
            ("is_placeholder", "INTEGER NOT NULL DEFAULT 0"),
            ("remote_id", "TEXT"),
            ("remote_path", "TEXT"),
            ("remote_modified", "TEXT"),
            ("remote_hash", "TEXT"),
        ]

        for col_name, col_def in cloud_columns:
            if col_name not in cols:
                conn.execute(f"ALTER TABLE files ADD COLUMN {col_name} {col_def}")

        conn.commit()

    def _ensure_duplicate_runs_table(self, conn: sqlite3.Connection) -> None:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS duplicate_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ran_at TEXT NOT NULL,
                source TEXT NOT NULL DEFAULT 'manual',
                strategy TEXT NOT NULL DEFAULT 'oldest',
                groups_count INTEGER NOT NULL DEFAULT 0,
                removable_count INTEGER NOT NULL DEFAULT 0,
                reclaimable_bytes INTEGER NOT NULL DEFAULT 0,
                moved_to_master INTEGER NOT NULL DEFAULT 0,
                deleted_count INTEGER NOT NULL DEFAULT 0,
                duration_sec REAL NOT NULL DEFAULT 0.0,
                status TEXT NOT NULL DEFAULT 'ok',
                notes TEXT NOT NULL DEFAULT ''
            )
            """
        )
        conn.commit()

    def _ensure_hash_columns(self, conn: sqlite3.Connection) -> None:
        if self._schema_ready:
            return

        cur = conn.execute("PRAGMA table_info(files)")
        existing = {row[1] for row in cur.fetchall()}
        if "sha256" not in existing:
            conn.execute("ALTER TABLE files ADD COLUMN sha256 TEXT NOT NULL DEFAULT ''")
        if "hashed_mtime" not in existing:
            conn.execute("ALTER TABLE files ADD COLUMN hashed_mtime REAL NOT NULL DEFAULT 0.0")
        if "hashed_size" not in existing:
            conn.execute("ALTER TABLE files ADD COLUMN hashed_size INTEGER NOT NULL DEFAULT -1")
        conn.commit()

    def _ensure_fts5(self, conn: sqlite3.Connection) -> None:
        if self._fts_ready:
            return
        try:
            conn.execute(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS files_fts USING fts5(
                    name,
                    path,
                    category,
                    content_text,
                    content='files',
                    content_rowid='id'
                );
                """
            )
            conn.executescript(
                """
                CREATE TRIGGER IF NOT EXISTS files_ai AFTER INSERT ON files BEGIN
                    INSERT INTO files_fts(rowid, name, path, category, content_text)
                    VALUES (new.id, new.name, new.path, new.category, new.content_text);
                END;

                CREATE TRIGGER IF NOT EXISTS files_ad AFTER DELETE ON files BEGIN
                    INSERT INTO files_fts(files_fts, rowid, name, path, category, content_text)
                    VALUES ('delete', old.id, old.name, old.path, old.category, old.content_text);
                END;

                CREATE TRIGGER IF NOT EXISTS files_au AFTER UPDATE ON files BEGIN
                    INSERT INTO files_fts(files_fts, rowid, name, path, category, content_text)
                    VALUES ('delete', old.id, old.name, old.path, old.category, old.content_text);
                    INSERT INTO files_fts(rowid, name, path, category, content_text)
                    VALUES (new.id, new.name, new.path, new.category, new.content_text);
                END;
                """
            )
            files_cnt = int(conn.execute("SELECT COUNT(*) FROM files").fetchone()[0] or 0)
            fts_cnt = int(conn.execute("SELECT COUNT(*) FROM files_fts").fetchone()[0] or 0)
            if files_cnt > 0 and fts_cnt == 0:
                conn.execute(
                    """
                    INSERT INTO files_fts(rowid, name, path, category, content_text)
                    SELECT id, name, path, category, content_text FROM files;
                    """
                )
            conn.commit()
            self._fts_ready = True
        except sqlite3.OperationalError:
            self._fts_ready = False

    def _init_db(self) -> None:
        with self._write_lock, self._connect() as conn:
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS scan_stats (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    folder_path TEXT NOT NULL,
                    files INTEGER NOT NULL DEFAULT 0,
                    folders INTEGER NOT NULL DEFAULT 0,
                    images INTEGER NOT NULL DEFAULT 0,
                    scripts INTEGER NOT NULL DEFAULT 0,
                    duplicates INTEGER NOT NULL DEFAULT 0,
                    scanned_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS files (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    path TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL,
                    ext TEXT NOT NULL,
                    category TEXT NOT NULL,
                    size INTEGER NOT NULL DEFAULT 0,
                    folder_path TEXT NOT NULL,
                    content_text TEXT NOT NULL DEFAULT '',
                    scanned_at TEXT NOT NULL,
                    cloud_provider TEXT NOT NULL DEFAULT 'local',
                    cloud_status TEXT NOT NULL DEFAULT 'synced',
                    is_placeholder INTEGER NOT NULL DEFAULT 0,
                    remote_id TEXT,
                    remote_path TEXT,
                    remote_modified TEXT,
                    remote_hash TEXT,
                    sha256 TEXT NOT NULL DEFAULT '',
                    hashed_mtime REAL NOT NULL DEFAULT 0.0,
                    hashed_size INTEGER NOT NULL DEFAULT -1
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL DEFAULT ''
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS workspace_links (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    master_path TEXT NOT NULL,
                    project_name TEXT NOT NULL,
                    project_path TEXT NOT NULL,
                    derived_path TEXT NOT NULL UNIQUE,
                    export_format TEXT NOT NULL DEFAULT '',
                    width INTEGER NOT NULL DEFAULT 0,
                    height INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

            # 1. Migroi vanhan kannan sarakkeet ja taulut ENSIN
            self._schema_ready = False
            self._ensure_duplicates_column(conn)
            self._ensure_files_columns(conn)
            self._ensure_duplicate_runs_table(conn)
            self._ensure_hash_columns(conn)
            self._schema_ready = True

            # 2. Luo indeksit ja FTS5 vasta kun kaikki sarakkeet ovat varmasti olemassa
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_files_category ON files (category)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_files_folder_path ON files (folder_path)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_files_cloud_provider ON files (cloud_provider)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_files_cloud_status ON files (cloud_status)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_files_size ON files (size)"
            )
            conn.commit()
            self._ensure_fts5(conn)

    # --- Dashboard-tilastot ---

    def get_dashboard_stats(self) -> dict[str, int]:
        with self._connect() as conn:
            indexed_count = int(
                conn.execute("SELECT COUNT(*) FROM files").fetchone()[0] or 0
            )
            images_count = int(
                conn.execute(
                    "SELECT COUNT(*) FROM files WHERE LOWER(category) = 'image'"
                ).fetchone()[0]
                or 0
            )
            documents_count = int(
                conn.execute(
                    "SELECT COUNT(*) FROM files WHERE LOWER(category) = 'document'"
                ).fetchone()[0]
                or 0
            )
            scripts_count = int(
                conn.execute(
                    "SELECT COUNT(*) FROM files WHERE LOWER(category) = 'script'"
                ).fetchone()[0]
                or 0
            )
            dup_row = conn.execute(
                "SELECT duplicates FROM scan_stats ORDER BY id DESC LIMIT 1"
            ).fetchone()
            duplicates_count = int(dup_row[0] or 0) if dup_row else 0

        projects_count = len(self.load_projects())
        protected_count = len(load_protected_folders())

        return {
            "images": images_count,
            "documents": documents_count,
            "scripts": scripts_count,
            "projects": projects_count,
            "protected": protected_count,
            "duplicates": duplicates_count,
            "indexed": indexed_count,
        }

    # --- Skannausmetodit ---

    def save_scan_stats(self, folder_path: str | Path, stats: dict[str, int]) -> None:
        timestamp = datetime.now(timezone.utc).isoformat()
        with self._write_lock, self._connect() as conn:
            self._ensure_duplicates_column(conn)
            conn.execute(
                """
                INSERT INTO scan_stats (
                    folder_path,
                    files,
                    folders,
                    images,
                    scripts,
                    duplicates,
                    scanned_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(folder_path),
                    int(stats.get("files", 0)),
                    int(stats.get("folders", 0)),
                    int(stats.get("images", 0)),
                    int(stats.get("scripts", 0)),
                    int(stats.get("duplicates", 0)),
                    timestamp,
                ),
            )
            conn.commit()

    def save_scanned_files(
        self,
        folder_path: str | Path,
        entries: list[dict[str, Any]],
    ) -> None:
        root_str = str(Path(folder_path))
        like_prefix = self._like_prefix(root_str)
        timestamp = datetime.now(timezone.utc).isoformat()

        with self._write_lock, self._connect() as conn:
            self._ensure_files_columns(conn)
            self._ensure_hash_columns(conn)
            self._ensure_fts5(conn)

            existing_hashes: dict[str, tuple[str, int, float]] = {}
            cur = conn.execute(
                """
                SELECT path, sha256, hashed_size, hashed_mtime
                FROM files
                WHERE (folder_path = ? OR folder_path LIKE ?) AND sha256 != ''
                """,
                (root_str, like_prefix),
            )
            for p_val, h_val, sz_val, mt_val in cur.fetchall():
                existing_hashes[str(p_val)] = (
                    str(h_val or ""),
                    int(sz_val or 0),
                    float(mt_val or 0.0),
                )

            rows = []
            for entry in entries:
                p_str = str(entry["path"])
                f_size = int(entry.get("size", 0))
                f_mtime = float(entry.get("mtime", 0.0) or 0.0)

                cached = existing_hashes.get(p_str)
                sha_val = ""
                h_size = -1
                h_mtime = 0.0

                if cached:
                    c_hash, c_size, c_mtime = cached
                    if c_hash and c_size == f_size and (f_mtime == 0.0 or abs(c_mtime - f_mtime) < 1e-6):
                        sha_val = c_hash
                        h_size = c_size
                        h_mtime = c_mtime

                rows.append(
                    (
                        p_str,
                        str(entry["name"]),
                        str(entry.get("ext", "")),
                        str(entry.get("category", "other")),
                        f_size,
                        str(entry.get("folder_path", root_str)),
                        str(entry.get("content_text", "")),
                        str(entry.get("scanned_at", timestamp)),
                        str(entry.get("cloud_provider", "local")),
                        str(entry.get("cloud_status", "synced")),
                        int(entry.get("is_placeholder", 0)),
                        entry.get("remote_id"),
                        entry.get("remote_path"),
                        entry.get("remote_modified"),
                        entry.get("remote_hash"),
                        sha_val,
                        h_size,
                        h_mtime,
                    )
                )

            conn.execute(
                """
                DELETE FROM files
                WHERE folder_path = ? OR folder_path LIKE ?
                """,
                (root_str, like_prefix),
            )
            conn.executemany(
                """
                INSERT OR REPLACE INTO files (
                    path,
                    name,
                    ext,
                    category,
                    size,
                    folder_path,
                    content_text,
                    scanned_at,
                    cloud_provider,
                    cloud_status,
                    is_placeholder,
                    remote_id,
                    remote_path,
                    remote_modified,
                    remote_hash,
                    sha256,
                    hashed_size,
                    hashed_mtime
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
            conn.commit()

    def _row_to_dict(self, row: tuple) -> dict[str, Any]:
        return {
            "path": row[0],
            "name": row[1],
            "ext": row[2],
            "category": row[3],
            "size": row[4],
            "folder_path": row[5],
            "content_text": row[6],
            "scanned_at": row[7],
            "cloud_provider": row[8],
            "cloud_status": row[9],
            "is_placeholder": bool(row[10]),
            "remote_id": row[11],
            "remote_path": row[12],
            "remote_modified": row[13],
            "remote_hash": row[14],
            "sha256": row[15] if len(row) > 15 else "",
            "hashed_size": int(row[16]) if len(row) > 16 and row[16] is not None else -1,
            "hashed_mtime": float(row[17]) if len(row) > 17 and row[17] is not None else 0.0,
        }

    def get_files_by_category(self, category: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT path, name, ext, category, size, folder_path, content_text, scanned_at,
                       cloud_provider, cloud_status, is_placeholder, remote_id, remote_path,
                       remote_modified, remote_hash, sha256, hashed_size, hashed_mtime
                FROM files
                WHERE category = ?
                ORDER BY name COLLATE NOCASE ASC
                """,
                (category,),
            ).fetchall()

        return [self._row_to_dict(row) for row in rows]

    def get_all_files(
        self,
        category: str | None = None,
        include_content: bool = True,
        include_placeholders: bool = True,
    ) -> list[dict[str, Any]]:
        content_col = "content_text" if include_content else "'' AS content_text"
        where_clauses: list[str] = []
        params: list[Any] = []

        if category and category.lower() != "all":
            where_clauses.append("category = ?")
            params.append(category.lower())

        if not include_placeholders:
            where_clauses.append("is_placeholder = 0")

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

        with self._connect() as conn:
            rows = conn.execute(
                f"""
                SELECT path, name, ext, category, size, folder_path, {content_col}, scanned_at,
                       cloud_provider, cloud_status, is_placeholder, remote_id, remote_path,
                       remote_modified, remote_hash, sha256, hashed_size, hashed_mtime
                FROM files
                {where_sql}
                ORDER BY name COLLATE NOCASE ASC
                """,
                params,
            ).fetchall()

        return [self._row_to_dict(row) for row in rows]

    def search_fts(
        self,
        query: str = "",
        category: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        clean_q = (query or "").strip()
        cat = (category or "all").strip().lower()
        if not clean_q:
            return self.search_files(query="", category=cat)[:limit]

        tokens = [tok.replace('"', "").strip() for tok in clean_q.split() if tok.strip()]
        if not tokens:
            return []
        fts_query = " ".join(f'"{t}"*' for t in tokens)

        with self._connect() as conn:
            if not self._fts_ready:
                return self.search_files(query=clean_q, category=cat)[:limit]

            try:
                sql = """
                SELECT f.path, f.name, f.ext, f.category, f.size, f.folder_path, f.content_text, f.scanned_at,
                       f.cloud_provider, f.cloud_status, f.is_placeholder, f.remote_id, f.remote_path,
                       f.remote_modified, f.remote_hash, f.sha256, f.hashed_size, f.hashed_mtime
                FROM files_fts
                JOIN files f ON f.id = files_fts.rowid
                WHERE files_fts MATCH ?
                """
                params: list[Any] = [fts_query]
                if cat and cat != "all":
                    sql += " AND LOWER(f.category) = ?"
                    params.append(cat)
                sql += " ORDER BY bm25(files_fts) LIMIT ?"
                params.append(int(limit))
                rows = conn.execute(sql, params).fetchall()
                return [self._row_to_dict(row) for row in rows]
            except sqlite3.OperationalError:
                return self.search_files(query=clean_q, category=cat)[:limit]

    def search_files(
        self,
        query: str = "",
        category: str | None = None,
    ) -> list[dict[str, Any]]:
        q = f"%{query.strip().lower()}%"
        cat = (category or "all").strip().lower()

        with self._connect() as conn:
            sql = """
            SELECT path, name, ext, category, size, folder_path, content_text, scanned_at,
                   cloud_provider, cloud_status, is_placeholder, remote_id, remote_path,
                   remote_modified, remote_hash, sha256, hashed_size, hashed_mtime
            FROM files
            WHERE 1=1
            """
            params: list[object] = []

            if cat and cat != "all":
                sql += " AND LOWER(category) = ?"
                params.append(cat)

            if query.strip():
                sql += """
                AND (
                    LOWER(name) LIKE ?
                    OR LOWER(path) LIKE ?
                    OR LOWER(content_text) LIKE ?
                )
                """
                params.extend([q, q, q])

            sql += " ORDER BY name COLLATE NOCASE ASC"
            rows = conn.execute(sql, params).fetchall()

        return [self._row_to_dict(row) for row in rows]

    # --- Pilvitiedostojen metodit ---

    def upsert_cloud_file_metadata(
        self,
        path: str | Path,
        cloud_provider: str,
        cloud_status: str = "synced",
        is_placeholder: bool = False,
        remote_id: str | None = None,
        remote_path: str | None = None,
        remote_modified: str | None = None,
        remote_hash: str | None = None,
        size: int = 0,
        category: str = "other",
    ) -> None:
        p = Path(path)
        timestamp = datetime.now(timezone.utc).isoformat()

        with self._write_lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO files (
                    path, name, ext, category, size, folder_path, scanned_at,
                    cloud_provider, cloud_status, is_placeholder,
                    remote_id, remote_path, remote_modified, remote_hash
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(path) DO UPDATE SET
                    cloud_provider = excluded.cloud_provider,
                    cloud_status = excluded.cloud_status,
                    is_placeholder = excluded.is_placeholder,
                    remote_id = COALESCE(excluded.remote_id, files.remote_id),
                    remote_path = COALESCE(excluded.remote_path, files.remote_path),
                    remote_modified = COALESCE(excluded.remote_modified, files.remote_modified),
                    remote_hash = COALESCE(excluded.remote_hash, files.remote_hash),
                    size = CASE WHEN excluded.size > 0 THEN excluded.size ELSE files.size END,
                    scanned_at = excluded.scanned_at
                """,
                (
                    str(p),
                    p.name,
                    p.suffix.lower(),
                    category,
                    size,
                    str(p.parent),
                    timestamp,
                    cloud_provider.lower(),
                    cloud_status.lower(),
                    1 if is_placeholder else 0,
                    remote_id,
                    remote_path,
                    remote_modified,
                    remote_hash,
                ),
            )
            conn.commit()

    def bulk_update_cloud_metadata(self, entries: list[dict[str, Any]]) -> int:
        if not entries:
            return 0

        timestamp = datetime.now(timezone.utc).isoformat()
        rows = []
        for entry in entries:
            p = Path(entry["path"])
            rows.append(
                (
                    str(p),
                    p.name,
                    p.suffix.lower(),
                    str(entry.get("category", "other")),
                    int(entry.get("size", 0)),
                    str(p.parent),
                    timestamp,
                    str(entry.get("cloud_provider", "onedrive")).lower(),
                    str(entry.get("cloud_status", "synced")).lower(),
                    1 if entry.get("is_placeholder") else 0,
                    entry.get("remote_id"),
                    entry.get("remote_path"),
                    entry.get("remote_modified"),
                    entry.get("remote_hash"),
                )
            )

        with self._write_lock, self._connect() as conn:
            conn.executemany(
                """
                INSERT INTO files (
                    path, name, ext, category, size, folder_path, scanned_at,
                    cloud_provider, cloud_status, is_placeholder,
                    remote_id, remote_path, remote_modified, remote_hash
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(path) DO UPDATE SET
                    cloud_provider = excluded.cloud_provider,
                    cloud_status = excluded.cloud_status,
                    is_placeholder = excluded.is_placeholder,
                    remote_id = COALESCE(excluded.remote_id, files.remote_id),
                    remote_path = COALESCE(excluded.remote_path, files.remote_path),
                    remote_modified = COALESCE(excluded.remote_modified, files.remote_modified),
                    remote_hash = COALESCE(excluded.remote_hash, files.remote_hash),
                    size = CASE WHEN excluded.size > 0 THEN excluded.size ELSE files.size END,
                    scanned_at = excluded.scanned_at
                """,
                rows,
            )
            conn.commit()
            return len(rows)

    def get_files_by_cloud_provider(
        self,
        provider: str,
        include_placeholders: bool = True,
    ) -> list[dict[str, Any]]:
        with self._connect() as conn:
            sql = """
            SELECT path, name, ext, category, size, folder_path, content_text, scanned_at,
                   cloud_provider, cloud_status, is_placeholder, remote_id, remote_path,
                   remote_modified, remote_hash, sha256, hashed_size, hashed_mtime
            FROM files
            WHERE LOWER(cloud_provider) = ?
            """
            params: list[Any] = [provider.lower()]

            if not include_placeholders:
                sql += " AND is_placeholder = 0"

            sql += " ORDER BY name COLLATE NOCASE ASC"
            rows = conn.execute(sql, params).fetchall()

        return [self._row_to_dict(row) for row in rows]

    def get_cloud_stats(self) -> dict[str, dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT cloud_provider, is_placeholder, COUNT(*), SUM(size)
                FROM files
                GROUP BY cloud_provider, is_placeholder
                """
            ).fetchall()

        stats: dict[str, dict[str, Any]] = {}
        for provider, is_placeholder, count, total_size in rows:
            prov_key = provider or "local"
            if prov_key not in stats:
                stats[prov_key] = {
                    "total_count": 0,
                    "total_size": 0,
                    "downloaded_count": 0,
                    "downloaded_size": 0,
                    "placeholder_count": 0,
                    "placeholder_size": 0,
                }

            c = int(count or 0)
            sz = int(total_size or 0)

            stats[prov_key]["total_count"] += c
            stats[prov_key]["total_size"] += sz

            if is_placeholder:
                stats[prov_key]["placeholder_count"] += c
                stats[prov_key]["placeholder_size"] += sz
            else:
                stats[prov_key]["downloaded_count"] += c
                stats[prov_key]["downloaded_size"] += sz

        return stats

    def mark_cloud_placeholder(
        self,
        path: str | Path,
        is_placeholder: bool,
        status: str | None = None,
    ) -> bool:
        p_str = str(Path(path))
        with self._write_lock, self._connect() as conn:
            if status:
                cur = conn.execute(
                    """
                    UPDATE files
                    SET is_placeholder = ?, cloud_status = ?
                    WHERE path = ?
                    """,
                    (1 if is_placeholder else 0, status.lower(), p_str),
                )
            else:
                cur = conn.execute(
                    """
                    UPDATE files
                    SET is_placeholder = ?
                    WHERE path = ?
                    """,
                    (1 if is_placeholder else 0, p_str),
                )
            conn.commit()
            return cur.rowcount > 0

    # --- Apumetodit ---

    def delete_files_by_paths(self, paths: list[str]) -> int:
        if not paths:
            return 0
        with self._write_lock, self._connect() as conn:
            placeholders = ",".join("?" for _ in paths)
            cur = conn.execute(
                f"DELETE FROM files WHERE path IN ({placeholders})",
                paths,
            )
            conn.commit()
            return int(cur.rowcount or 0)

    def get_latest_duplicates_count(self) -> int:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT duplicates FROM scan_stats ORDER BY id DESC LIMIT 1"
            ).fetchone()
            return int(row[0]) if row and row[0] is not None else 0

    def update_latest_duplicates_count(self, duplicates_count: int) -> None:
        with self._write_lock, self._connect() as conn:
            row = conn.execute(
                "SELECT id FROM scan_stats ORDER BY id DESC LIMIT 1"
            ).fetchone()
            if row:
                conn.execute(
                    "UPDATE scan_stats SET duplicates = ? WHERE id = ?",
                    (int(duplicates_count), int(row[0])),
                )
                conn.commit()

    def update_file_path(self, old_path: str | Path, new_path: str | Path) -> int:
        old_str = str(Path(old_path))
        new_p = Path(new_path)
        new_str = str(new_p)
        if old_str == new_str:
            return 0

        with self._write_lock, self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE files
                SET path = ?, name = ?, folder_path = ?
                WHERE path = ?
                """,
                (new_str, new_p.name, str(new_p.parent), old_str),
            )
            conn.commit()
            return int(cur.rowcount or 0)

    # --- Projektit (JSON) ---

    def load_projects(self) -> list[dict[str, str]]:
        if not self.projects_path.exists():
            return []
        try:
            raw = json.loads(self.projects_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []

        if isinstance(raw, list):
            return [item for item in raw if isinstance(item, dict) and "path" in item]
        if isinstance(raw, dict) and isinstance(raw.get("projects"), list):
            return [
                item
                for item in raw["projects"]
                if isinstance(item, dict) and "path" in item
            ]
        return []

    def _save_projects(self, projects: list[dict[str, str]]) -> None:
        with self._write_lock:
            self.projects_path.write_text(
                json.dumps(projects, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )

    def add_project(
        self,
        folder_path: str | Path,
        name: str | None = None,
        description: str = "",
        vault_name: str = "",
    ) -> dict[str, str]:
        normalized = str(Path(folder_path))
        project_name = name.strip() if name and name.strip() else Path(normalized).name
        projects = self.load_projects()

        for existing in projects:
            if Path(existing["path"]) == Path(normalized):
                existing["name"] = project_name
                existing["description"] = description.strip()
                if vault_name:
                    existing["vault_name"] = vault_name
                self._save_projects(projects)
                return existing

        entry = {
            "name": project_name,
            "path": normalized,
            "description": description.strip(),
            "vault_name": vault_name,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        projects.append(entry)
        self._save_projects(projects)
        return entry

    def remove_project(self, folder_path: str | Path) -> None:
        target = Path(folder_path)
        projects = [
            item for item in self.load_projects() if Path(item["path"]) != target
        ]
        self._save_projects(projects)

    # --- Duplikaattiajojen historia & Hash-välimuisti ---

    def log_duplicate_run(
        self,
        *,
        source: str = "manual",
        strategy: str = "oldest",
        groups_count: int = 0,
        removable_count: int = 0,
        reclaimable_bytes: int = 0,
        moved_to_master: int = 0,
        deleted_count: int = 0,
        duration_sec: float = 0.0,
        status: str = "ok",
        notes: str = "",
    ) -> int:
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._write_lock, self._connect() as conn:
            self._ensure_duplicate_runs_table(conn)
            cur = conn.execute(
                """
                INSERT INTO duplicate_runs (
                    ran_at, source, strategy, groups_count, removable_count,
                    reclaimable_bytes, moved_to_master, deleted_count,
                    duration_sec, status, notes
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    now_str,
                    source,
                    strategy,
                    int(groups_count),
                    int(removable_count),
                    int(reclaimable_bytes),
                    int(moved_to_master),
                    int(deleted_count),
                    float(duration_sec),
                    status,
                    notes,
                ),
            )
            conn.commit()
            return int(cur.lastrowid or 0)

    def get_recent_duplicate_runs(self, limit: int = 10) -> list[dict]:
        with self._connect() as conn:
            cur = conn.execute(
                """
                SELECT id, ran_at, source, strategy, groups_count, removable_count,
                       reclaimable_bytes, moved_to_master, deleted_count,
                       duration_sec, status, notes
                FROM duplicate_runs
                ORDER BY id DESC
                LIMIT ?
                """,
                (int(limit),),
            )
            cols = [c[0] for c in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]

    def get_cached_hashes(self) -> dict[str, tuple[str, int, float]]:
        cache: dict[str, tuple[str, int, float]] = {}
        with self._connect() as conn:
            cur = conn.execute(
                "SELECT path, sha256, hashed_size, hashed_mtime FROM files WHERE sha256 != ''"
            )
            for path_val, h_val, sz_val, mt_val in cur.fetchall():
                cache[str(path_val)] = (
                    str(h_val or ""),
                    int(sz_val or 0),
                    float(mt_val or 0.0),
                )
        return cache

    def save_file_hashes(self, entries: list[tuple[str, str, int, float]]) -> None:
        if not entries:
            return
        with self._write_lock, self._connect() as conn:
            conn.executemany(
                """
                UPDATE files
                SET sha256 = ?, hashed_size = ?, hashed_mtime = ?
                WHERE path = ?
                """,
                [(h, int(sz), float(mt), p) for p, h, sz, mt in entries],
            )
            conn.commit()

    # --- Master & Workspace ---

    def get_setting(self, key: str, default: str = "") -> str:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT value FROM app_settings WHERE key = ?",
                (key,),
            ).fetchone()
            return str(row[0]) if row and row[0] is not None else default

    def set_setting(self, key: str, value: str) -> None:
        with self._write_lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO app_settings (key, value)
                VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, str(value)),
            )
            conn.commit()

    def is_project_password_required(self) -> bool:
        return self.get_setting("require_project_password", "0") == "1"

    def set_project_password_required(self, required: bool) -> None:
        self.set_setting("require_project_password", "1" if required else "0")

    def get_master_folder(self) -> str:
        return self.get_setting("master_folder", "")

    def set_master_folder(self, folder_path: str | Path) -> None:
        self.set_setting("master_folder", str(Path(folder_path)) if folder_path else "")

    def get_master_files(
        self,
        category: str = "all",
        query: str = "",
    ) -> list[dict[str, Any]]:
        master_dir = self.get_master_folder().strip()
        if not master_dir:
            return []

        norm_master = str(Path(master_dir))
        like_prefix = self._like_prefix(norm_master)
        cat = (category or "all").strip().lower()
        q = f"%{query.strip().lower()}%"

        with self._connect() as conn:
            sql = """
            SELECT path, name, ext, category, size, folder_path, content_text, scanned_at,
                   cloud_provider, cloud_status, is_placeholder, remote_id, remote_path,
                   remote_modified, remote_hash, sha256, hashed_size, hashed_mtime
            FROM files
            WHERE (folder_path = ? OR folder_path LIKE ?)
            """
            params: list[Any] = [norm_master, like_prefix]

            if cat and cat != "all":
                sql += " AND LOWER(category) = ?"
                params.append(cat)

            if query.strip():
                sql += " AND (LOWER(name) LIKE ? OR LOWER(path) LIKE ?)"
                params.extend([q, q])

            sql += " ORDER BY name COLLATE NOCASE ASC"
            rows = conn.execute(sql, params).fetchall()

        return [self._row_to_dict(row) for row in rows]

    def add_workspace_link(
        self,
        *,
        master_path: str | Path,
        project_name: str,
        project_path: str | Path,
        derived_path: str | Path,
        export_format: str = "",
        width: int = 0,
        height: int = 0,
    ) -> None:
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._write_lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO workspace_links (
                    master_path, project_name, project_path, derived_path,
                    export_format, width, height, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(derived_path) DO UPDATE SET
                    master_path = excluded.master_path,
                    project_name = excluded.project_name,
                    project_path = excluded.project_path,
                    export_format = excluded.export_format,
                    width = excluded.width,
                    height = excluded.height,
                    created_at = excluded.created_at
                """,
                (
                    str(Path(master_path)),
                    project_name,
                    str(Path(project_path)),
                    str(Path(derived_path)),
                    export_format.upper(),
                    int(width),
                    int(height),
                    now_str,
                ),
            )
            conn.commit()

    def get_workspace_links(
        self,
        *,
        project_path: str | Path | None = None,
        master_path: str | Path | None = None,
    ) -> list[dict[str, Any]]:
        where: list[str] = []
        params: list[Any] = []
        if project_path:
            where.append("project_path = ?")
            params.append(str(Path(project_path)))
        if master_path:
            where.append("master_path = ?")
            params.append(str(Path(master_path)))

        where_sql = f"WHERE {' AND '.join(where)}" if where else ""
        with self._connect() as conn:
            cur = conn.execute(
                f"""
                SELECT id, master_path, project_name, project_path, derived_path,
                       export_format, width, height, created_at
                FROM workspace_links
                {where_sql}
                ORDER BY id DESC
                """,
                params,
            )
            cols = [c[0] for c in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]