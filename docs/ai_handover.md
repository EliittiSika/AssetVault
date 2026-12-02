# Asset Vault - AI Handover

Purpose:
Quick context for Copilot, Gemini, GPT or Claude.

────────────────────────────────────

PROJECT

Asset Vault

Python + CustomTkinter

Desktop application focused on:

- Asset Management
- Security
- Project Management
- Productivity
- AI Workspace

────────────────────────────────────

CURRENT STATE

Shared Vault Architecture implemented.
- `main.py` owns `self.shared_vault = KeyVaultManager()` and passes it to Dashboard, Key Vault, Security Center, Settings, and AI Hub.
- Application shutdown locks `self.shared_vault` directly.
- `change_page()` calls `on_show()` on pages for automatic state refresh.

Key Vault implemented.
- AES-256-GCM, Master Password, Tags, Search, Tag Search, Password Generator, Scrollable Add Entry Form, Clipboard Auto Clear.

Dashboard implemented.
- Statistics, Cached Thumbnails, Duplicate History.
- Idle Badge (`Idle` / `Working` / `Scanning` / `Backing up`).
- Security Score (0–100) + Security Status (`Protected` / `Review` / `Attention`) connected to real Key Vault & DB data.

Security Center implemented (`ui/security_center.py`).
- Security Score & Progress Bar
- Key Vault Status Card
- Findings & Recommendations
- Important Tags Coverage (`critical`, `backup`, `recovery`, `license`, `apikey`, `certificate`, `ssh`, `private_key`)
- Quick Actions navigation

AI Hub implemented (`core/ai_hub.py`, `ui/ai_hub.py`, `ui/settings.py`).
- Providers: Gemini (`gemini-flash-lite-latest`), OpenAI, Claude, GitHub Models (`https://models.github.ai/inference`), Ollama (local).
- API keys stored encrypted in Key Vault under `API Keys` with tags `["apikey", "ai_hub", "<provider>"]`.
- Gemini API key sent via `x-goog-api-key` header (never in URL).
- Quick Prompts: Analyze Security Status, Cleanup Suggestions.
- Standard library only (`urllib.request`, threaded calls, 120s timeout).

────────────────────────────────────

NEXT TASKS

1. Discovery Engine (scan projects/files for security risks & feed Security Center)
2. AI Hub Deep Integrations (send selected Script Library / Project context to AI Hub)
3. Model Selector & Provider Switcher directly inside AI Hub header
4. Exportable Security Report (Markdown/JSON)

────────────────────────────────────

IMPORTANT TAGS

critical
backup
recovery
license
apikey
certificate
ssh
private_key

────────────────────────────────────

DO NOT REFACTOR

- AES-256-GCM layer
- Existing encrypted vault format
- Master password workflow

unless explicitly requested.
```[cite: 1]

---

### 2. `docs/changelog.md`

```markdown
# Asset Vault Changelog

## 2026-11-28

### Added

- Key Vault Tags & Tag Search
- Scrollable Add Entry Form
- Shared Vault Architecture (`self.shared_vault` shared across Dashboard, Key Vault, Security Center, Settings, and AI Hub)
- Dashboard Security Status connected to real Key Vault & DB data
- Dashboard Idle Badge (`Idle` / `Working` / `Scanning` / `Backing up`)
- Security Score (0–100) with automated evaluation rules
- Security Center (`ui/security_center.py`) with Findings & Recommendations, Important Tags Coverage, and Quick Actions
- AI Hub (`core/ai_hub.py`, `ui/ai_hub.py`) supporting Gemini, OpenAI, Claude, GitHub Models, and local Ollama
- Settings -> AI Hub & Connected Providers section with encrypted API key storage in Key Vault

### Improved

- Key Vault User Interface & Entry Management Workflow
- Dashboard Layout & automatic `on_show()` refresh on page navigation
- Application shutdown now locks `self.shared_vault` directly
- Gemini API requests send key via `x-goog-api-key` header with 120s timeout and `gemini-flash-lite-latest` default

### Fixed

- Entry Rendering, Tag Saving, Search Logic, and Scroll Form Layout issues
- `DashboardPage.__init__` argument handling for shared `vault` parameter
- GitHub Models default endpoint updated to `https://models.github.ai/inference`

### Security

- AES-256-GCM Verified
- Clipboard Auto Clear Verified
- Master Password Workflow Verified
- Shared Vault auto-lock on application close
- AI Hub strictly isolates `ai_hub`-tagged API keys and never sends other vault secrets to AI providers

### Current Focus

Discovery Engine & AI Hub Workspace Integrations

--------------------------------------------------
```[cite: 1, 2]

---

**Pieni suunnitteluajatus tauon ajalle:**
Kun palaat koneelle, seuraava luonteva ja nopea parannus olisi **Discovery Engine** (joka etsii skannatuista kansioista esim. suojaamattomat `.env`-, `.pem`- tai `.key`-tiedostot ja listaa ne Security Centeriin) tai **Script Library → AI Hub** -nappi ("Ask AI to review this script"). 

Ota rauhassa kahvi- tai kessutauko, jatketaan siitä kumpi tuntuu mukavammalta!