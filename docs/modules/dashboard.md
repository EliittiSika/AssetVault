# Dashboard Module

Status:
Active

────────────────────────────────────

FEATURES

- Statistics Cards (Images, Documents, Scripts, Projects, Protected, Duplicates, Indexed)
- Security Score (0–100) & Dynamic Security Status
- Shared Vault Integration (`self.shared_vault`)
- Idle Badge (`Idle` / `Working` / `Scanning` / `Backing up`)
- Duplicate History
- Cached Thumbnails
- Background Tasks & Maintenance Bar
- Automatic `on_show()` refresh on page navigation

────────────────────────────────────

SECURITY STATUS & SCORE

States:

- Protected (80–100, Green `#3FB950`)
- Review (50–79, Yellow `#E0A800`)
- Attention (0–49, Red `#F85149`)

Active Sources:

- Key Vault (existence, lock state, entries, missing secrets, `backup`/`recovery` tags)
- Database (protected folders count, duplicate files count)

Future Sources:

- Discovery Engine

────────────────────────────────────

NEXT

- Discovery Engine Integration
- Clickable Security Card -> direct jump to Security Center
```[cite: 9]