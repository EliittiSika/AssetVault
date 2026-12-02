# Asset Vault

**Asset Vault** is a local-first Python and CustomTkinter desktop application for indexing, organizing, cleaning, protecting, and encrypting files, projects, scripts, images, and secrets — complete with bilingual UI support (`en` / `fi`), duplicate detection, automated sensitive-file classification, and a multi-provider AI Hub.

> **Yhteenveto (suomeksi):** Asset Vault on paikallinen Python- ja CustomTkinter-työpöytäsovellus tiedostojen, projektien, kuvien, skriptien, kaksoiskappaleiden, salattujen kansioiden, avainten ja AI-työnkulkujen hallintaan. Käyttöliittymä tukee suomea ja englantia, ja arkaluonteinen data pysyy oletuksena paikallisesti omalla koneella (`vault.db`, `data/` ja salattujen holvien tallennuskansiot).

---

## Key Features

* **File & Asset Indexing:** Scan folders into a local SQLite database (`vault.db`) with cached image thumbnails and category filtering.
* **Project & Master Workflows:** Track project folders, inspect derived/build files, batch-clean unwanted derivatives, and export resized or format-converted copies from a Master library without altering originals.
* **Duplicate Detection & Cleanup:** Find exact duplicates via size + SHA-256 hashing, select retention strategies (*Oldest*, *Newest*, *Shortest path*), move kept originals to a Master folder, and recycle or delete copies.
* **Sensitive File Protection & Vaults:** Classify sensitive extensions, filenames, and text patterns; protect files into an encrypted vault (with optional Desktop Auto-Watcher and preview/restore/delete); manage named AES project vaults; and store API keys, recovery codes, and passwords in an encrypted Key Vault with auto-clearing clipboard support.
* **Bulk Mover & Security Center:** Plan disk space and move multiple folders/files (with optional `.lnk` shortcut updates) and review a local security score, findings, and tag coverage.
* **AI Hub & Bilingual UI:** Connect to Gemini, OpenAI, Claude, GitHub Models, or local Ollama, and switch seamlessly between English and Finnish in Settings.

---

## Tech Stack

* **Language & UI:** Python 3, CustomTkinter
* **Storage & Media:** SQLite (`vault.db`), Pillow (`PIL`)
* **Localization & Automation:** JSON translation dictionaries (`language/en.json`, `language/fi.json`), background tasks & desktop watcher

---

## Installation & Running

1. Clone the repository and enter the project directory:

       git clone <your-repo-url>
       cd asset-vault

2. Create and activate a virtual environment:

       python -m venv .venv
       # Windows (PowerShell)
       .venv\Scripts\Activate.ps1
       # Linux / macOS
       source .venv/bin/activate

3. Install dependencies:

       pip install -r requirements.txt

   *(Ensure `customtkinter` and `pillow` are installed; install `send2trash` if you want Recycle Bin support in Duplicates and Cleanup.)*

4. Run the application:

       python main.py

---

## Privacy & Local Storage Notes

* Local runtime data (`data/`, `vault.db`, cached thumbnails, encrypted vault storage, and `data/settings.json`) is intended to stay local and should be excluded from version control via `.gitignore`.
* Always sanitize personal emails, usernames, private domains, and API keys before sharing screenshots or logs publicly.

---

## Application Walkthrough (All 16 Views)

### 1. Dashboard
![Dashboard](docs/1.%20Dashboard.png)

Central overview of indexed counts, security status summary (*Protected*, *Review*, *Attention*), cached image previews (`cache/thumbnails`), recent duplicate/background runs (`vault.db`), and quick actions (*Scan Folder*, *Run Background Duplicates*, *Backup Now*).

### 2. Projects
![Projects](docs/2.%20Projects.png)

Manage tracked project folders, view file/image/script/text/derivative statistics, inspect all indexed files or *Derivatives Only*, and clean selected or individual derived files while respecting Protected Folders.

### 3. Workspace (Master -> Project)
![Workspace](docs/3.%20Workspace.png)

Browse original files from a configured *Master* folder (or import new files into it), inspect dimensions and metadata, create or lock/unlock projects, and export resized or format-converted copies (`JPG` / `WEBP`) into a target project without touching Master originals.

### 4. Photo Album
![Photo Album](docs/4.%20Photo%20album.png)

Browse indexed images with search, file-extension filters, paginated loading, Pillow-powered image previews, and file metadata details.

### 5. Script Library
![Script Library](docs/5.%20Script%20library.png)

Filter and search indexed scripts and code/text files by name, path, or extension, with safe text/binary preview handling and size/path metadata.

### 6. Assets
![Assets](docs/6.%20Assets.png)

Unified browser across all indexed files with category filters (*All*, *Image*, *Script*, *Text*, *Database*, *Other*), search across names, paths, and indexed `.txt`/`.csv`/`.db` content, plus file info and preview actions.

### 7. Duplicates
![Duplicates](docs/7.%20Duplicates.png)

Scan indexed files for duplicate groups, choose which copy to keep (*Oldest*, *Newest*, *Shortest path*), optionally move kept originals to a configured *Master* folder, and remove duplicate copies (with optional Recycle Bin support).

### 8. Cleanup & Tags
![Cleanup & Tags](docs/8.%20Cleanup%20&%20Tags.png)

Scan a folder (optionally including subfolders) and filter or quick-select files such as *WhatsApp*, *Screenshot*, and *PDF* items to move them to the Recycle Bin or encrypt/protect them into the Vault.

### 9. Protected Folders
![Protected Folders](docs/9.%20Protected%20folders.png)

Maintain a list of protected directories to guard against accidental cleanup or deletion operations without removing folders from disk.

### 10. Encrypted Vault (AES)
![Encrypted Vault](docs/10.%20Encrypted%20Vault.png)

Create, select, unlock, and lock named AES project vaults; encrypt individual files, folders, or direct paths (with optional removal of originals); and decrypt specific entries, the latest entry, or all items.

### 11. Vault Explorer
![Vault Explorer](docs/11.%20Vault%20explorer.png)

Master-password-protected vault for sensitive files detected by extension, filename pattern, or text content, or added manually — complete with in-memory preview, file restore, permanent delete, vault reset, and an optional *Auto-Watcher* for the Desktop.

### 12. Key Vault
![Key Vault](docs/12.%20Key%20Vault.png)

Encrypted credential store (`data/key_vault.enc`) for API keys, passwords, and backup/recovery codes with search, category/tag filtering, show/hide secret toggling, password generation, and automatic clipboard clearing.

### 13. Bulk Mover
![Bulk Mover](docs/13.%20Bulk%20Mover.png)

Queue multiple source folders or files, verify target destination free space, preview the move plan, and execute batch moves with optional overwrite and `.lnk` shortcut updates plus a detailed execution log.

### 14. Security Center
![Security Center](docs/14.%20Security%20Center.png)

Displays a local security score and status indicator alongside Key Vault status, actionable findings and recommendations, important security tag coverage, and quick navigation buttons.

### 15. AI Hub
![AI Hub](docs/15.%20AL%20Hub.png)

Interactive assistant supporting Gemini, OpenAI (GPT), Claude, GitHub Models, and local Ollama, with quick prompts for security posture analysis and library cleanup workflows while keeping secrets inside Key Vault.

### 16. Settings
![Settings 1](docs/16.%20Settings%201-2.png)
![Settings 2](docs/16.%20Settings%202-2.png)

Configure appearance mode (`dark` / `light`), UI language (`en` / `fi`) with immediate view rebuilds, default scan folder, project password requirements, background/idle scan and `vault.db` backup settings, AES vault passwords, user profile, password vault actions, and AI provider settings.

---

## License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for full details.

**Author:** Tommi Jalkanen — Portfolio: [dev.yhet80s.fi](https://dev.yhet80s.fi)