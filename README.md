# GitHub Account Manager (GAM)

[![Repository](https://img.shields.io/badge/GitHub-ronitanmoy01%2Fgithub--account--manager-181717?logo=github&logoColor=white)](https://github.com/ronitanmoy01/github-account-manager) [![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/) [![Version](https://img.shields.io/badge/version-0.0.1-2da44e)](src/github_manager/version.py) [![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-0078D4?logo=windows&logoColor=white)](#requirements) [![GUI](https://img.shields.io/badge/GUI-CustomTkinter-1f6feb)](https://github.com/TomSchimansky/CustomTkinter) [![CLI](https://img.shields.io/badge/CLI-Typer%20%2B%20Rich-009688)](https://typer.tiangolo.com/) [![Tests](https://img.shields.io/badge/tests-131%20passed-2da44e)](tests/) [![Ruff](https://img.shields.io/badge/lint-ruff-d7ff64?logo=ruff&logoColor=black)](https://docs.astral.sh/ruff/) [![Security](https://img.shields.io/badge/tokens-Fernet%20%2B%20keyring-8957e5)](#security-model) [![Auth](https://img.shields.io/badge/auth-OAuth%20App%20%2B%20PAT-181717?logo=github&logoColor=white)](#authentication) [![Storage](https://img.shields.io/badge/storage-SQLite-003B57?logo=sqlite&logoColor=white)](#configuration-directory) [![License](https://img.shields.io/badge/license-not%20specified-6e7781)](#license)

A desktop GUI (CustomTkinter) and CLI (Typer + Rich) for managing multiple GitHub
accounts. Sign in with the GAM OAuth App (device flow) or an optional Personal Access
Token. Both frontends share one backend, one SQLite database, one configuration
directory and one GitHub API client, so changes made in the GUI show up in the CLI
immediately and vice versa.

> **Table of contents** — [Features](#features) · [Requirements](#requirements) ·
  [Installation](#installation) · [Usage](#usage) · [GUI overview](#gui-overview) ·
  [Configuration directory](#configuration-directory) · [Security model](#security-model) ·
  [Project structure](#project-structure) · [Development and testing](#development-and-testing) ·
  [Limitations / notes](#limitations--notes)

## Features

- **Accounts** — add accounts (validated via `GET /user`), auto-detect the GitHub username
  and avatar, show scopes, masked tokens, validation status; update or remove tokens;
  revalidate all accounts. Duplicate usernames are rejected.
- **Two login methods** — sign in with the **GAM GitHub OAuth App** (Device Flow: open a
  page, type a short code — no token to create or paste) or a Personal Access Token. OAuth
  App tokens work with GitHub's optional "Token expiration" feature (8 h expiry,
  automatic refresh with the encrypted refresh token) and with non-expiring tokens
  (no refresh token, no Client Secret). The Client ID ships with the app; users never
  configure it.
- **Encrypted storage** — tokens are encrypted with Fernet before being written to
  SQLite. The encryption key lives in the OS keyring (Windows Credential Manager,
  macOS Keychain, Linux Secret Service). Plaintext tokens are never stored on disk.
- **Repository Star Manager** — accept `owner/repo` or any `https://github.com/owner/repo`
  URL, show repository info and per-account star status, and star/unstar using one
  explicitly selected account (with confirmation). No coordinated multi-account actions.
- **Follow Manager** — look up users, show followers/profile, per-account follow status,
  and follow/unfollow using one explicitly selected account (with confirmation).
- **Status checker** — validate every account and optionally check a repository's star
  status and a target user's follow status across all connected accounts in parallel.
- **Activity logs** — every add/remove/validate/star/follow action is recorded with
  timestamp, account, target and status; viewable in the GUI and via `gam logs`.
- **Settings** — dark / light / system theme, request timeout, parallel worker count,
  config paths, database backup, security overview.
- Supports 15+ accounts (no hard-coded limit).

## Requirements

- Python 3.12+ (managed automatically by `uv`)
- `uv` (`pip install uv` or https://docs.astral.sh/uv/)
- Either the GitHub OAuth App login (nothing to prepare — just approve the app in your
  browser; it requests `public_repo` + `user:follow`) or a GitHub Personal Access Token
  for each account you want to manage:
  - Classic PAT with `public_repo` + `user:follow` (or `repo` + `user` for private
    repositories), or
  - Fine-grained PAT with "Stars" write access and "Followers" read/write permission.
- On Linux, a Secret Service provider (e.g. `gnome-keyring`) so keyring can store the
  encryption key. On Windows/macOS the built-in credential store is used automatically.

## Installation

```powershell
git clone https://github.com/ronitanmoy01/github-account-manager.git github-account-manager
cd github-account-manager
uv sync
```

### Running from the checkout

```powershell
# Launch the GUI (no subcommand opens the GUI)
uv run gam

# Explicit GUI
uv run gam gui

# CLI help
uv run gam --help

# Add an account (paste the PAT at the hidden prompt)
uv run gam account add

# List accounts
uv run gam account list
```

### Global installation

```powershell
uv tool install .
gam --help
gam gui
```

## Usage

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

OAuth App login prints a one-time code and the verification URL, waits for you to approve
it, then stores the resulting `gho_` user token encrypted. The app requests only
`public_repo` + `user:follow`; a token granted without both is rejected. If "Token
expiration" is enabled on the OAuth App, GitHub also returns a refresh token and an
8-hour expiry: both are stored encrypted, the access token is refreshed automatically
before it expires (or after a 401), and a rotated refresh token is saved. Without that
feature (or for existing/PAT tokens) nothing expires and no refresh happens; revoking the
app on GitHub invalidates the account on the next validation — use `--relogin` or
Re-login.
`gam account add` keeps working for PATs.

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

`account add` and `account update` prompt for the token with hidden input. For
automation you can pass the token through an environment variable instead:
`$env:GAM_TOKEN = "ghp_…"; gam account add`. The variable is not written anywhere.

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

`star` and `unstar` act on `--account USERNAME` or, with `--all`, on every connected
account in one go. They ask for confirmation; pass `--yes`/`-y` to skip it. Bulk runs
report a per-account summary and continue past individual failures.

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

`add` and `remove` act on `--account USERNAME` or, with `--all`, on every connected
account. They ask for confirmation; pass `--yes`/`-y` to skip it. An account can never
follow itself, so that account is skipped in bulk runs.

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

## GUI overview

- **Sidebar** — Dashboard, Accounts, Repository, Follow, Activity, Settings, plus an
  always-visible “+ Add account” button and the connected-account count.
- **Dashboard** — summary cards (accounts / connected / invalid / activity), the account
  table (avatar, username, status, masked token, star/follow columns), and a status-check
  panel where you can optionally enter a repository and a username to check across all
  accounts. The resulting status table shows `USERNAME / AUTH / STAR / FOLLOW`.
- **Accounts** — search, status filter, sorting; per-account Validate, Update token (PAT)
  or Re-login (OAuth App), Remove (with confirmation), plus multi-select “Validate selected”.
  Each card shows its auth method (OAuth App / PAT); the username and token/scope line are
  inline selectable fields (click or Ctrl+A, then Ctrl+C) — no Copy button needed.
- **Add account** — first asks which login method to use. “Sign in with GitHub (OAuth,
  recommended)” opens a dialog with the verification URL, the user code, Copy code, Open
  GitHub, a progress bar and Cancel; polling runs on a background thread and the dialog
  closes on success. “Personal Access Token” prompts for a PAT instead.
- **Repository** — look up a repo by slug or URL, view info and per-account star status,
  then Star or Unstar. Pick one account, tick several, or choose “All accounts” for a
  bulk change; one confirmation covers the whole batch. The reference field has a Paste
  button.
- **Follow Manager** — look up a user, view profile/followers, per-account follow status,
  then Follow or Unfollow with the same single/multi/“All accounts” selection. The
  username field has a Paste button.
- **Activity** — filterable, colour-coded table of recorded actions in a selectable text
  area: drag to select any text and press Ctrl+C (or right-click → Copy), or Ctrl+A to
  select everything. There are no Copy buttons; copy what you need. Clear with
  confirmation.
- **Copyable text everywhere** — every label, username, URL, path, toast and button caption
  in the GUI can be copied with right-click → Copy or Ctrl+C (text fields additionally
  support Ctrl+A and Cut / Copy / Paste); the Paste buttons read from the system clipboard.
- **Settings** — theme (system/dark/light), timeout, workers, storage paths, backup button,
  security notes and “Validate all accounts”.

All network calls run on background threads and marshal results back to the Tk main loop,
so the window never freezes. Success and error notifications appear as toasts.

## Configuration directory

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

Set `GAM_CONFIG_DIR` to use a different root directory (useful for testing or portable
setups). On Windows the default path is `%USERPROFILE%\.config\github-account-manager\`.

## Security model

- PATs and OAuth App tokens are validated with `GET https://api.github.com/user` before
  being stored.
- PATs are encrypted client-side with Fernet (AES-128-CBC + HMAC-SHA256) using a key
  generated once and stored in the OS keyring under service `github-account-manager`,
  username `token-encryption-key`. Only ciphertext is written to SQLite.
- If the keyring is unavailable the app refuses to save tokens rather than falling back
  to plaintext.
- The GitHub client always uses HTTPS to `api.github.com` with TLS verification enabled,
  a 15s default timeout (configurable 1–120s), GitHub API version `2022-11-28`, and
  handles 401/403/404/422, primary/secondary rate limits (respecting `Retry-After` and
  `X-RateLimit-*`) and network errors with clear messages.
- The database, logs and activity records never contain a plaintext token; the GUI only
  displays the masked form (`abcd…wxyz`).
- OAuth App tokens use the same Fernet/keyring path, so they are ciphertext at rest.
  Device-flow polling happens over HTTPS to `github.com`; no client secret, private key or
  redirect URL is involved (public OAuth client), and tokens are never printed by
  `config show`, `auth status` or the logs.
- Schema upgrades are additive (`ALTER TABLE … ADD COLUMN` guarded by `PRAGMA table_info`),
  so databases created by earlier versions keep working and existing PAT accounts are
  untouched (`auth_method = 'existing'`).

## Project structure

```text
github-account-manager/
├── src/github_manager/
│   ├── version.py  ← single source of truth for version + OAuth App Client ID
│   ├── __init__.py, __main__.py, main.py, cli.py, gui.py, app.py, errors.py
│   ├── core/       config.py, database.py, security.py, logging.py
│   ├── github/     client.py, accounts.py, repositories.py, stars.py, follows.py,
│   │               device_flow.py  (OAuth App Device Flow)
│   ├── services/   account_service.py, repository_service.py, star_service.py,
│   │               follow_service.py, activity_service.py
│   └── ui/         app.py, theme.py, worker.py, components/, pages/
├── tests/
├── pyproject.toml
├── README.md
├── .gitignore
└── .python-version
```

## Development and testing

```powershell
uv sync                 # install runtime + dev dependencies
uv run pytest           # run the test suite (no network, no real PAT needed)
uv run ruff check .
uv run ruff format --check .
```

Tests mock all GitHub API calls with `httpx.MockTransport`, use a temporary
`GAM_CONFIG_DIR` and an in-memory fake keyring, so they never touch the network, the real
keyring or your real data. Useful test helpers live in `tests/conftest.py`.

The version and OAuth App Client ID (`GITHUB_CLIENT_ID`, overridable with the
`GAM_GITHUB_CLIENT_ID` environment variable or `gam config set github-client-id`) are
declared once, in `src/github_manager/version.py`. `pyproject.toml` reads the version
dynamically (`[tool.hatch.version]`), and the CLI, GUI footer and HTTP user agent all
import the same constant — bump that one line to release.

## Limitations / notes

- Follow status endpoints require a classic PAT with `user:follow` (or fine-grained
  "Followers" read/write); star requires `public_repo`/`repo` (or fine-grained "Stars"
  write). Missing scopes produce a clear 403/404 error.
- OAuth App login needs you to authorise the GAM OAuth App for your account; it requests
  `public_repo` + `user:follow` only. Revoking the app on GitHub invalidates its tokens
  (accounts are then marked invalid on the next validation — use Re-login / `--relogin`).
- Accounts created by the retired GitHub App login keep their row, show as
  “GitHub App (retired)” and are rejected until you re-authorise them with OAuth.
- The GUI requires a display; on a headless machine use the CLI.
- Deleting the keyring entry (`github-account-manager` / `token-encryption-key`) makes
  existing encrypted tokens undecryptable; remove and re-add those accounts.

## License

No license file ships with this project yet. Add a `LICENSE` file before distributing or
publishing it.
