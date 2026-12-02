# Shared Vault Architecture

Status:
In Progress

────────────────────────────────────

PURPOSE

Use one KeyVaultManager instance across Asset Vault.

Avoid:

Dashboard -> new vault
Key Vault -> another vault

────────────────────────────────────

OBJECTIVE

main.py

self.shared_vault = KeyVaultManager()

Shared Between:

- Dashboard
- Key Vault
- Security Center

────────────────────────────────────

BENEFITS

Single Source Of Truth

Shared Lock State

Shared Entries

Shared Security Status

────────────────────────────────────

NEXT

Pass shared_vault into:

- DashboardPage
- KeyVaultPage
- SecurityCenterPage