# Key Vault

Version:
1.3

────────────────────────────────────

FEATURES

- AES-256-GCM
- Master Password
- Categories
- Search
- Add Entry
- Edit Entry
- Delete Entry
- Tags
- Tag Search
- Password Generator
- Scrollable Entry Form
- Auto Clipboard Clear
- Shared Vault Architecture (`self.shared_vault`)
- Auto-Lock on Application Shutdown

────────────────────────────────────

CONNECTED MODULES

- Key Vault Page (`ui/key_vault.py`)
- Dashboard (`ui/dashboard.py` — Security Status & Security Score)
- Security Center (`ui/security_center.py` — Findings & Important Tags Coverage)
- Settings (`ui/settings.py` — Encrypted AI Hub API Key Management)
- AI Hub (`core/ai_hub.py` — Isolated `ai_hub`-tagged API Key Lookup)

────────────────────────────────────

ENTRY TYPES

Passwords
API Keys
Backup Codes
Encryption Keys
Licenses
Secure Notes

────────────────────────────────────

ENTRY FIELDS

Category
Title
Username
URL
Secret
Notes
Tags

────────────────────────────────────

IMPLEMENTED TAGS

backup
recovery
critical
license
apikey
certificate
ssh
private_key
ai_hub

────────────────────────────────────

NEXT

- Auto-Lock Idle Timer
- Discovery Engine Integration (flagging exposed local secrets/keys)
- Encrypted Vault Backup & Export
```[cite: 9]