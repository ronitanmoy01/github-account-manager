# GitHub Account Manager (GAM) 🐙

A local desktop GUI (CustomTkinter) and CLI (Typer + Rich) for managing multiple GitHub accounts: account metadata, encrypted credential storage, an optional OAuth App device-flow login (with automatic token refresh when GitHub's "Token expiration" is enabled), repository star manager, follow manager, bulk validation, backups and an activity log. Both frontends share one backend, one SQLite database, one configuration directory and one GitHub API client, so changes made in the GUI show up in the CLI immediately and vice versa.

<p align="center">
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.12%2B-blue.svg" alt="Python Version"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green.svg" alt="License"></a>
  <a href="https://badge.fury.io/py/github-account-manager"><img src="https://badge.fury.io/py/github-account-manager.svg?nocache=1" alt="PyPI version"></a>
  <a href="https://pepy.tech/projects/github-account-manager"><img src="https://static.pepy.tech/badge/github-account-manager" alt="PyPI Downloads"></a>
</p>

GAM is **not** affiliated with, maintained, authorized, sponsored, or officially associated with GitHub. It talks only to the official GitHub API over HTTPS and never bypasses GitHub's authentication, rate limits or account restrictions.

## ✨ Features

- 🔐 Encrypted local storage — tokens are encrypted with Fernet (AES-128-CBC + HMAC-SHA256) before being written to SQLite; the key lives in the OS keyring (Windows Credential Manager, macOS Keychain, Linux Secret Service). Plaintext tokens are never stored on disk and only the masked form (`abcd…wxyz`) is shown.
- 🧩 Two login methods — sign in with the **GAM OAuth App** (Device Flow: open a page, type a short code — no token to create or paste) or a **Personal Access Token**. The Client ID ships with the app; users never configure it.
- ⚡ Automatic token refresh — OAuth App tokens work with GitHub's optional "Token expiration" feature (8 h expiry, automatic refresh with the encrypted refresh token) and with non-expiring tokens (no refresh token, no Client Secret).
- ⭐ Repository Star Manager — accept `owner/repo` or any `https://github.com/owner/repo` URL, show repository info and per-account star status, and star/unstar using one explicitly selected account or `--all` (with confirmation).
- 👥 Follow Manager — look up users, show followers/profile, per-account follow status, and follow/unfollow using one explicitly selected account or `--all` (with confirmation).
- ✅ Status checker — validate every account and optionally check a repository's star status and a target user's follow status across all connected accounts in parallel.
- 🗂️ Activity logs — every add/remove/validate/star/follow action is recorded with timestamp, account, target and status; viewable in the GUI and via `gam logs`.
- ⚙️ Settings — dark / light / system theme, request timeout, parallel worker count, config paths, database backup, security overview.
- 💻 Cross-platform (Windows, macOS, Linux), local-only (SQLite + keyring), supports 15+ accounts (no hard-coded limit).

## 📋 Prerequisites

1. 🐍 **[Python 3.12+](https://www.python.org/downloads/)** (managed automatically by `uv`)
2. 📦 **[uv](https://docs.astral.sh/uv/)** (recommended) or `pip`
3. 🔑 Either the GitHub OAuth App login (nothing to prepare — just approve the app in your browser; it requests `public_repo` + `user:follow`) or a GitHub Personal Access Token for each account you want to manage:
   - Classic PAT with `public_repo` + `user:follow` (or `repo` + `user` for private repositories), or
   - Fine-grained PAT with "Stars" write access and "Followers" read/write permission.
4. 🐧 On Linux, a Secret Service provider (e.g. `gnome-keyring`) so keyring can store the encryption key. On Windows/macOS the built-in credential store is used automatically.

## 📥 Installation

```bash
pip install github-account-manager
```

Or with `uv` as an isolated CLI tool (installs the package in its own isolated environment and exposes the `gam` command globally, so it stays usable from anywhere):

```bash
uv tool install github-account-manager
```

Or run from source:

```powershell
git clone https://github.com/ronitanmoy01/github-account-manager.git github-account-manager
cd github-account-manager
uv sync                     # run from the checkout
# or: uv tool install .    # install this checkout as a global isolated tool
```

## 🚀 Usage

Run from the checkout:

```powershell
uv run gam                 # launch the GUI (no subcommand opens the GUI)
uv run gam gui             # explicit GUI
uv run gam --help
uv run gam --version
```

Or use the globally installed `gam` command directly (`pip install` / `uv tool install`):

```powershell
gam --help
gam gui
```

### General

```powershell
gam --help
gam --version
gam info          # app version, storage paths, account/activity counts
gam gui
```

### Authentication

```powershell
gam auth login                              # OAuth App device flow (default; opens the browser)
gam auth login --no-browser                 # print the URL and code instead of opening a browser
gam auth login --relogin USERNAME           # re-authorise an existing account (e.g. a retired login)
gam auth login --method pat                 # Personal Access Token instead
gam auth status                             # method + status per account
gam auth logout USERNAME                    # disconnect (deletes stored credentials)
```

### Accounts

```powershell
gam account add
gam account list
gam account show USERNAME
gam account validate USERNAME
gam account validate-all
gam account update USERNAME
gam account remove USERNAME
```

`account add` and `account update` prompt for the token with hidden input. For automation you can pass the token through an environment variable instead: `$env:GAM_TOKEN = "ghp_…"; gam account add`. The variable is not written anywhere.

### Repositories

```powershell
gam repo info owner/repository
gam repo info https://github.com/owner/repository
gam repo status owner/repository
gam repo status owner/repository --account USERNAME
gam repo star owner/repository --account USERNAME
gam repo unstar owner/repository --account USERNAME
gam repo star owner/repository --all          # every connected account (bulk)
gam repo unstar owner/repository --all
```

`star` and `unstar` act on `--account USERNAME` or, with `--all`, on every connected account in one go. They ask for confirmation; pass `--yes`/`-y` to skip it. Bulk runs report a per-account summary and continue past individual failures.

### Follow Manager

```powershell
gam follow info USERNAME
gam follow status USERNAME
gam follow status USERNAME --account USERNAME
gam follow add USERNAME --account USERNAME
gam follow remove USERNAME --account USERNAME
gam follow add USERNAME --all                 # every connected account (bulk)
gam follow remove USERNAME --all
```

`add` and `remove` act on `--account USERNAME` or, with `--all`, on every connected account. They ask for confirmation; pass `--yes`/`-y` to skip it. An account can never follow itself, so that account is skipped in bulk runs.

### Configuration, database and logs

```powershell
gam config show                             # never prints tokens
gam config set theme dark
gam config set request-timeout 30
gam config set max-workers 8
gam config set github-client-id Ov23li…     # override the bundled OAuth App Client ID
gam config path
gam db backup
gam logs
gam logs --limit 50 --account USERNAME
```

## 🔑 How login works

1. **OAuth App (recommended)** — `gam auth login` starts GitHub's Device Flow: GAM prints a one-time code and the verification URL, waits for you to approve it in the browser, then stores the resulting `gho_` user token encrypted. The app requests only `public_repo` + `user:follow`; a token granted without both is rejected. No Client Secret, private key or redirect URL is involved (public OAuth client).
2. **Token expiration** — if "Token expiration" is enabled on the GitHub OAuth App, GitHub also returns a refresh token and an 8-hour expiry. Both are stored encrypted; the access token is refreshed automatically before it expires (or after a 401), and a rotated refresh token is saved. Without that feature (or for existing/PAT tokens) nothing expires and no refresh happens. Refresh tokens last 6 months; revoking the app on GitHub invalidates the account on the next validation — use `--relogin` or Re-login in the GUI.
3. **Personal Access Token** — `gam account add` (or `gam auth login --method pat`) prompts for a token with hidden input, validates it with `GET https://api.github.com/user` before storing, and encrypts it with the same Fernet/keyring path.
4. **Re-login / retire** — accounts created by the retired GitHub App login keep their row, show as "GitHub App (retired)" and are rejected until you re-authorise them with OAuth.

## 🖥️ GUI overview

- **Sidebar** — Dashboard, Accounts, Repository, Follow, Activity, Settings, plus an always-visible "+ Add account" button and the connected-account count.
- **Dashboard** — summary cards (accounts / connected / invalid / activity), the account table (avatar, username, status, masked token, star/follow columns), and a status-check panel where you can optionally enter a repository and a username to check across all accounts. The resulting status table shows `USERNAME / AUTH / STAR / FOLLOW`.
- **Accounts** — search, status filter, sorting; per-account Validate, Update token (PAT) or Re-login (OAuth App), Remove (with confirmation), plus multi-select "Validate selected". Each card shows its auth method (OAuth App / PAT); the username and token/scope line are inline selectable fields (click or Ctrl+A, then Ctrl+C) — no Copy button needed. Accounts with a stored refresh token also show their refresh-token expiry on the card.
- **Add account** — first asks which login method to use. "Sign in with GitHub (OAuth, recommended)" opens a dialog with the verification URL, the user code, Copy code, Open GitHub, a progress bar and Cancel; polling runs on a background thread and the dialog closes on success. "Personal Access Token" prompts for a PAT instead.
- **Repository** — look up a repo by slug or URL, view info and per-account star status, then Star or Unstar. Pick one account, tick several, or choose "All accounts" for a bulk change; one confirmation covers the whole batch. The reference field has a Paste button.
- **Follow Manager** — look up a user, view profile/followers, per-account follow status, then Follow or Unfollow with the same single/multi/"All accounts" selection. The username field has a Paste button.
- **Activity** — filterable, colour-coded table of recorded actions in a selectable text area: drag to select any text and press Ctrl+C (or right-click → Copy), or Ctrl+A to select everything. Clear with confirmation.
- **Copyable text everywhere** — every label, username, URL, path, toast and button caption in the GUI can be copied with right-click → Copy or Ctrl+C (text fields additionally support Ctrl+A and Cut / Copy / Paste); the Paste buttons read from the system clipboard.
- **Settings** — theme (system/dark/light), timeout, workers, storage paths, backup button, security notes and "Validate all accounts".

All network calls run on background threads and marshal results back to the Tk main loop, so the window never freezes. Success and error notifications appear as toasts.

## ⚙️ Configuration directory

```text
~/.config/github-account-manager/
├── database/
│   └── accounts.sqlite3      # accounts (encrypted tokens) + activity_log
├── logs/
│   └── application.log       # rotating log (1 MB × 3)
├── cache/
├── backups/                  # database backups (accounts-YYYYMMDD-HHMMSS.sqlite3)
└── config.json               # theme, request_timeout, max_workers, github_client_id
```

Runtime data lives outside the source tree. On Windows the default path is `%USERPROFILE%\.config\github-account-manager\`. Set `GAM_CONFIG_DIR` to use a different root directory (useful for testing or portable setups). Never commit these directories.

## 🔒 Security

- PATs and OAuth App tokens are validated with `GET https://api.github.com/user` before being stored.
- Tokens are encrypted client-side with Fernet (AES-128-CBC + HMAC-SHA256) using a key generated once and stored in the OS keyring under service `github-account-manager`, username `token-encryption-key`. Only ciphertext is written to SQLite.
- If the keyring is unavailable the app refuses to save tokens rather than falling back to plaintext.
- The GitHub client always uses HTTPS to `api.github.com` with TLS verification enabled, a 15s default timeout (configurable 1–120s), GitHub API version `2022-11-28`, and handles 401/403/404/422, primary/secondary rate limits (respecting `Retry-After` and `X-RateLimit-*`) and network errors with clear messages.
- The database, logs and activity records never contain a plaintext token; the GUI only displays the masked form (`abcd…wxyz`).
- OAuth App tokens use the same Fernet/keyring path, so they are ciphertext at rest. Device-flow polling happens over HTTPS to `github.com`; no client secret, private key or redirect URL is involved (public OAuth client), and tokens are never printed by `config show`, `auth status` or the logs.
- Schema upgrades are additive (`ALTER TABLE … ADD COLUMN` guarded by `PRAGMA table_info`), so databases created by earlier versions keep working and existing PAT accounts are untouched (`auth_method = 'existing'`).

## 🧪 Tests

```powershell
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
```

Tests mock all GitHub API calls with `httpx.MockTransport`, use a temporary `GAM_CONFIG_DIR` and an in-memory fake keyring, so they never touch the network, the real keyring or your real data. Useful test helpers live in `tests/conftest.py`.

## ❓ Troubleshooting

- 🔐 If `uv run gam gui` fails with `ImportError: DLL load failed while importing _tkinter` on Windows, your machine's version APIs may report a non-NT platform (platform id 1), which makes Tcl abort. `gam gui` relaunches itself once with `__COMPAT_LAYER=WIN8RTM` to work around it; if you run the GUI module directly, set that variable yourself.
- 🔍 Check **Settings** / `gam config path` for the storage paths; back up the database with `gam db backup`.
- 👤 Revoking the GAM OAuth App on GitHub invalidates its tokens — accounts are marked invalid on the next validation; use Re-login / `gam auth login --relogin USERNAME`.
- 🗝️ Deleting the keyring entry (`github-account-manager` / `token-encryption-key`) makes existing encrypted tokens undecryptable; remove and re-add those accounts.
- 🔢 Follow status endpoints require a classic PAT with `user:follow` (or fine-grained "Followers" read/write); star requires `public_repo`/`repo` (or fine-grained "Stars" write). Missing scopes produce a clear 403/404 error.

## ⚠️ Disclaimer

> This project is for educational and personal account-management purposes only. Please respect [GitHub](https://github.com/)'s terms of service and applicable laws. This tool is not affiliated with, maintained, authorized, sponsored, or officially associated with GitHub. You are solely responsible for your use of this software and for keeping your account credentials safe.

## 👥 Contributors

<a href="https://github.com/ronitanmoy01"><img src="https://github.com/ronitanmoy01.png" width="50" height="50" style="border-radius:50%" alt="ronitanmoy01"/></a>

## 📄 License

This project is licensed under the [MIT License](LICENSE).

---

© TanmoyTheBoT 2026
