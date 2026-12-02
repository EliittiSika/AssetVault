# Asset Vault Changelog

## 2026-11-28

### Added

- Key Vault Tags
- Tag Search
- Dashboard Security Status (connected to real Key Vault data)
- Security Status Colors & Dynamic Status Indicators
- Scrollable Add Entry Form
- Shared Vault Architecture (`self.shared_vault` shared across Dashboard, Key Vault, Security Center, Settings, and AI Hub)
- Dashboard Idle Badge (`Idle` / `Working` / `Scanning` / `Backing up`)
- Security Score (0–100) with automated evaluation rules
- Security Center Page (`ui/security_center.py`) with Findings & Recommendations, Important Tags Coverage, and Quick Actions
- AI Hub (`core/ai_hub.py`, `ui/ai_hub.py`) supporting Gemini, OpenAI, Claude, GitHub Models, and local Ollama
- Settings -> AI Hub & Connected Providers section with encrypted API key storage in Key Vault
- AI Hub Quick Prompts (`Analyze Security Status`, `Cleanup Suggestions`)

### Improved

- Key Vault User Interface
- Dashboard Layout & automatic `on_show()` refresh on page navigation
- Entry Management Workflow
- Application shutdown now locks the shared vault instance directly
- Gemini API requests send key via `x-goog-api-key` header with 120s timeout and `gemini-flash-lite-latest` default

### Fixed

- Entry Rendering Issues
- Tag Saving Issues
- Search Logic Issues
- Add Entry Layout Problems
- Scroll Form Layout Problems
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
```[cite: 6]