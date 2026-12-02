# Asset Vault - Project State

Last Updated:
2026-11-28

Current Version:
0.4 Alpha

────────────────────────────────────

CURRENT FOCUS

Discovery Engine & AI Hub Workspace Integrations

────────────────────────────────────

COMPLETED

Core Modules
- Dashboard
- Projects
- Workspace
- Photo Album
- Script Library
- Assets
- Duplicates
- Protected Folders
- Encrypted Vault
- Bulk Mover
- Security Center
- AI Hub
- Settings

Shared Vault Architecture
- Single `KeyVaultManager` instance (`self.shared_vault`) shared across Dashboard, Key Vault, Security Center, Settings, and AI Hub
- Automatic `on_show()` page refresh on navigation
- Direct shared vault lock on application shutdown

Key Vault
- AES-256-GCM
- Master Password
- Categories
- Search
- Add Entry
- Edit Entry
- Delete Entry
- Password Generator
- Clipboard Auto Clear
- Tags
- Tag Search
- Scrollable Entry Form

Dashboard
- Statistics Cards
- Security Status Card (driven by real Key Vault & DB data)
- Dynamic Status Colors & Indicators
- Idle Badge (`Idle` / `Working` / `Scanning` / `Backing up`)
- Security Score (0–100)
- Cached Thumbnails
- Duplicate History

Security Center
- Security Score & Progress Bar
- Key Vault Status Card
- Findings & Recommendations
- Important Tags Coverage (`critical`, `backup`, `recovery`, `license`, `apikey`, `certificate`, `ssh`, `private_key`)
- Quick Actions Navigation

AI Hub
- Providers: Gemini (`gemini-flash-lite-latest`), OpenAI, Claude, GitHub Models (`https://models.github.ai/inference`), Ollama (local)
- Settings -> AI Hub & Connected Providers
- Encrypted API key storage in Key Vault (`apikey`, `ai_hub`, `<provider>`)
- Header-based Gemini auth (`x-goog-api-key`) & threaded requests
- Quick Prompts (`Analyze Security Status`, `Cleanup Suggestions`)

────────────────────────────────────

IN PROGRESS

Discovery Engine & AI Hub Integrations

Goal:
Scan indexed files/projects for security risks (e.g. exposed `.env`, `.key`, `.pem`) and connect Workspace/Script Library context directly to AI Hub.

────────────────────────────────────

NEXT TASKS

1. Discovery Engine (feed findings into Security Center)
2. AI Hub Deep Integrations (Script Library & Project review)
3. Provider & Model Switcher directly in AI Hub header
4. Exportable Security Report (Markdown / JSON)

────────────────────────────────────

KNOWN ISSUES

None critical

────────────────────────────────────

TARGET RELEASE

Alpha:
Q1 2027
```[cite: 7]