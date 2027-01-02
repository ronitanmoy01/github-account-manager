# GitHub Account Manager (GAM) 🐙

A local desktop GUI (PyQt5 / Qt Widgets) and CLI (Typer + Rich) for managing multiple GitHub accounts: account metadata, encrypted credential storage, an optional OAuth App device-flow login (with automatic token refresh when GitHub's "Token expiration" is enabled), repository star manager, follow manager, bulk validation, backups and an activity log. Both frontends share one backend, one SQLite database, one configuration directory and one GitHub API client, so changes made in the GUI show up in the CLI immediately and vice versa.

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
- 🚩 Profile check (Public / Spammy) — each account's public `github.com/<username>` profile is looked up **without any token** (404 = hidden/flagged by GitHub → "Spammy"). The latest result per account is stored in the database (`accounts.profile_label`) and shown in the Accounts, Dashboard, Repositories and Following tables, and as a `PROFILE` column in `gam account validate-all`. Bulk star/follow check every account too, and failed accounts are never dropped from the results table.
- ⏱️ Human-like pacing — every request (token or not) waits a random 0.4–1.4 s (`REQUEST_DELAY`) first; mutating calls (star/unstar/follow/unfollow) wait 1.0–2.0 s (`MUTATION_DELAY`) per GitHub's best practices. Parallel status/validate workers take turns so one IP never fires a burst; a transient 5xx is retried once. Bulk star/follow are sequential and paced per account.
- 💾 Latest results are remembered — the last Star/Follow status per account is stored in the `ui_state` table and restored on the Dashboard the next time the app opens.
- 🗂️ Activity logs — every add/remove/validate/star/follow action is recorded with timestamp, account, target and status; viewable in the GUI and via `gam logs`.
- 🖥️ Modern desktop GUI — PyQt5 (Qt Widgets) with a GitHub-inspired dark/light theme, sidebar navigation, model/view tables, background workers, toasts and the same backend services as the CLI.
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
uv run gam-gui             # the dedicated GUI entry point
uv run gam --help
uv run gam --version
```

Or use the globally installed `gam` / `gam-gui` commands directly (`pip install` / `uv tool install`). PyQt5 is a regular dependency, so both the CLI and the GUI work out of the box:

```powershell
gam --help
gam gui
gam-gui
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

The interface uses Qt Widgets with a GitHub-inspired dark / light / system theme (background `#0D1117`, sidebar `#161B22`, cards `#21262D`, borders `#30363D`, primary `#238636`, accent `#58A6FF` in dark mode, plus a light palette).

- **Sidebar** — Dashboard, Accounts, Repositories, Following, Activity, Settings, plus an always-visible "+ Add account" button, the connected-account count and the version.
- **Dashboard** — summary cards (accounts / connected / invalid / activity entries), the account table (username, status, profile, auth method, masked token, star/follow columns — the last Star/Follow labels are restored from the database on the next launch), and a status-check panel where you can optionally enter a repository and a username to check across all accounts. The resulting status table shows `USERNAME / AUTH / PROFILE / STAR / FOLLOW`. Actions: Add account, Validate all, Refresh.
- **Accounts** — model/view account table with live search, status filter (All / Connected / Invalid) and sorting (Username / Status / Auth / Last checked). Columns: username, status, profile, auth, masked token, refresh-token expiry, scopes, last checked, last error. The summary line shows totals plus the number of spammy accounts. Actions: Add account, Validate selected, Check profiles (token-less public lookup for every account), Refresh, plus Validate / Re-login (OAuth) / Update token (PAT) / Remove (with confirmation) on selected rows.
- **Add account** — first asks which login method to use. "Sign in with GitHub (OAuth, recommended)" opens a dialog with the verification URL, the user code, Copy code, Open GitHub, a progress bar and Cancel; polling runs on a background thread (`QThreadPool`) and the dialog closes on success. "Personal Access Token" opens a masked field with a Show toggle instead.
- **Repositories** — look up a repo by slug or URL (Paste button included), view the info card (visibility, archived flag, description, stars, owner, branch, language, URL + Copy URL) and a per-account star-status table with checkboxes. Pick one account from the dropdown, tick several accounts, or choose "All accounts" for a bulk change, then Star or Unstar. The table shows `Account / Status / Profile / Detail`; after a bulk run accounts whose public profile is hidden are marked "Spammy" with a note that the star may not count. The stargazer count refreshes afterwards.
- **Following** — look up a user, view the profile card (circular avatar with initials fallback, name, follower/following counts, bio, URL + Copy URL) and a per-account follow-status table with checkboxes, then Follow or Unfollow with the same single/multi/"All accounts" selection. The table also shows the Profile column (Spammy flag after bulk runs). An account can never follow itself.
- **Activity** — filter by account, colour-coded status column, select rows and "Copy selected" to copy them as TSV, Clear log with confirmation.
- **Settings** — theme (system / dark / light), request timeout, parallel workers, storage paths with Copy buttons, "Back up database", security notes and "Validate all accounts".
- **Clipboard** — text fields support the standard cut / copy / paste shortcuts, the Paste buttons read the system clipboard, and URLs/paths/codes are selectable text or have Copy buttons.

All network calls run on a `QThreadPool` worker and deliver results back to the Qt main thread via signals, so the window never freezes. Success, info, warning and error notifications appear as bottom-right toasts plus the status bar.

## ⚙️ Configuration directory

```text
~/.config/github-account-manager/
├── database/
│   └── accounts.sqlite3      # accounts (encrypted tokens, profile_label) + activity_log + ui_state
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
- The GitHub client always uses HTTPS to `api.github.com` with TLS verification enabled, a 15s default timeout (configurable 1–120s), GitHub API version `2026-03-10`, and handles 401/403/404/422, primary/secondary rate limits (respecting `Retry-After` and `X-RateLimit-*`), transient 5xx retries and network errors with clear messages.
- The public profile check talks to `https://github.com/<username>` **without any token** (`Accept: text/html`, no Authorization header). A 404 means GitHub hides the profile (flagged/suspended) → shown as "Spammy"; any other error is shown as "Unknown", never "Spammy".
- The database, logs and activity records never contain a plaintext token; the GUI only displays the masked form (`abcd…wxyz`).
- OAuth App tokens use the same Fernet/keyring path, so they are ciphertext at rest. Device-flow polling happens over HTTPS to `github.com`; no client secret, private key or redirect URL is involved (public OAuth client), and tokens are never printed by `config show`, `auth status` or the logs.
- Schema upgrades are additive (`ALTER TABLE … ADD COLUMN` guarded by `PRAGMA table_info`), so databases created by earlier versions keep working and existing PAT accounts are untouched (`auth_method = 'existing'`).

## 🧪 Tests

```powershell
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
```

Tests mock all GitHub API calls with `httpx.MockTransport`, use a temporary `GAM_CONFIG_DIR` and an in-memory fake keyring, so they never touch the network, the real keyring or your real data. Useful test helpers live in `tests/conftest.py`. GUI tests set `QT_QPA_PLATFORM=offscreen` automatically, so they run headless on CI and on machines without a display.

## ❓ Troubleshooting

- 🖼️ The GUI is built with PyQt5 (Qt 5). If Qt cannot load a platform plugin in a headless environment, set `QT_QPA_PLATFORM=offscreen` for tests/smoke runs. On Linux, a desktop session (X11 or Wayland) is needed for the window to appear.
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
