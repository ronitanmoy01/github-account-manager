"""Typer + Rich command-line interface for GitHub Account Manager."""

from __future__ import annotations

import os
import sys
from collections.abc import Callable

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from github_manager.app import AppContext
from github_manager.clipboard import copy_to_clipboard
from github_manager.errors import GAMError
from github_manager.github.client import GitHubAPIError
from github_manager.version import APP_NAME, __version__

app = typer.Typer(
    name="gam",
    help=f"{APP_NAME} — manage multiple GitHub accounts from the CLI or desktop GUI.",
    no_args_is_help=False,
    add_completion=False,
    pretty_exceptions_enable=False,
)
account_app = typer.Typer(help="Add, list, validate and remove connected accounts.")
repo_app = typer.Typer(help="Look up repositories and star/unstar from one or all accounts.")
star_app = typer.Typer(
    help="Star Manager: status, star and unstar one repository for one or all accounts."
)
follow_app = typer.Typer(help="Look up users and follow/unfollow from one or all accounts.")
config_app = typer.Typer(help="Show and change configuration.")
auth_app = typer.Typer(help="Sign in with GitHub (OAuth device flow or a PAT) and manage sessions.")
db_app = typer.Typer(help="Database maintenance.")
app.add_typer(account_app, name="account")
app.add_typer(repo_app, name="repo")
app.add_typer(star_app, name="star")
app.add_typer(follow_app, name="follow")
app.add_typer(config_app, name="config")
app.add_typer(auth_app, name="auth")
app.add_typer(db_app, name="db")

console = Console()
err_console = Console(stderr=True)

_ctx: AppContext | None = None


def build_context() -> AppContext:
    """Factory kept separate so tests can inject a fake client/keyring."""
    return AppContext()


def get_ctx() -> AppContext:
    global _ctx
    if _ctx is None:
        _ctx = build_context()
    return _ctx


def reset_context() -> None:
    """Drop the cached context (used by tests)."""
    global _ctx
    if _ctx is not None:
        try:
            _ctx.close()
        except Exception:
            pass
    _ctx = None


def _fail(exc: Exception) -> None:
    err_console.print(f"[bold red]Error:[/bold red] {exc}")
    raise typer.Exit(code=1)


def _handle(func: Callable[[], None]) -> None:
    """Run a command body, turning expected failures into a clean exit code 1."""
    try:
        func()
    except typer.Exit:
        raise
    except (GitHubAPIError, GAMError, ValueError) as exc:
        _fail(exc)


def _print_account_panel(view, title: str = "Account added") -> None:
    summary = (
        f"[bold green]Connected[/bold green] [bold]{view.username}[/bold]\n"
        f"Method: {view.auth_label}\n"
        f"Avatar: {view.avatar_url or '—'}\n"
        f"Token:  {view.masked_token}\n"
        f"Scopes: {', '.join(view.scopes) or '(none reported)'}"
    )
    if view.refresh_label != "—":
        summary += f"\nRefresh token: {view.refresh_label}"
    console.print(Panel(summary, title=title, border_style="green"))


def _version_callback(value: bool) -> None:
    if value:
        console.print(f"gam {__version__}")
        raise typer.Exit()


@app.callback(invoke_without_command=True)
def root(
    ctx: typer.Context,
    version: bool = typer.Option(
        False,
        "--version",
        "-V",
        callback=_version_callback,
        is_eager=True,
        help="Show the version and exit.",
    ),
) -> None:
    """GitHub Account Manager. Running ``gam`` with no command opens the GUI."""
    if ctx.invoked_subcommand is None:
        from github_manager.gui import launch

        launch()


# --------------------------------------------------------------------------
# General
# --------------------------------------------------------------------------
@app.command()
def gui() -> None:
    """Launch the desktop GUI."""
    from github_manager.gui import launch

    launch()


@app.command()
def info() -> None:
    """Show application, storage and account summary."""
    ctx = get_ctx()
    stats = ctx.database.stats()
    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_column(style="bold")
    table.add_column()
    table.add_row("Application", f"{APP_NAME} {__version__}")
    table.add_row("Config dir", str(ctx.configuration.config_dir))
    table.add_row("Database", str(ctx.configuration.database_file))
    table.add_row("Logs", str(ctx.configuration.log_file))
    table.add_row("Backups", str(ctx.configuration.backups_dir))
    table.add_row("Accounts", f"{stats['accounts']} ({stats['connected']} connected)")
    table.add_row("Activity entries", str(stats["activity_entries"]))
    table.add_row("Theme", ctx.settings.theme)
    console.print(Panel(table, title="GitHub Account Manager", border_style="green"))


# --------------------------------------------------------------------------
# Accounts
# --------------------------------------------------------------------------
@account_app.command("add")
def account_add(
    token_env: str = typer.Option(
        "GAM_TOKEN", "--token-env", help="Environment variable holding the PAT.", show_default=True
    ),
) -> None:
    """Connect a GitHub account by pasting a Personal Access Token."""
    _handle(lambda: _account_add(token_env))


def _account_add(token_env: str) -> None:
    ctx = get_ctx()
    token = os.environ.get(token_env, "").strip()
    if not token:
        token = typer.prompt("Personal Access Token", hide_input=True).strip()
    if not token:
        _fail(ValueError("No token provided."))
    _print_account_panel(ctx.accounts.add_account(token))


@account_app.command("list")
def account_list() -> None:
    """List all connected accounts."""
    _handle(lambda: _account_list())


def _account_list() -> None:
    views = get_ctx().accounts.list_accounts()
    if not views:
        console.print("[yellow]No accounts connected.[/yellow] Run `gam account add`.")
        return
    table = Table(
        title=f"GitHub Account Manager — Accounts: {len(views)}", header_style="bold cyan"
    )
    table.add_column("Username", style="bold")
    table.add_column("Status")
    table.add_column("Auth")
    table.add_column("Token")
    table.add_column("Refresh exp.")
    table.add_column("Scopes")
    table.add_column("Last checked")
    for view in views:
        color = "green" if view.record.is_valid else "red"
        table.add_row(
            view.username,
            f"[{color}]{view.status}[/{color}]",
            view.auth_label,
            view.masked_token,
            view.refresh_label,
            ", ".join(view.scopes) or "—",
            (view.record.last_checked_at or "never").replace("T", " ")[:19],
        )
    console.print(table)


@account_app.command("show")
def account_show(username: str = typer.Argument(..., help="GitHub username.")) -> None:
    """Show details for one account."""
    _handle(lambda: _account_show(username))


def _account_show(username: str) -> None:
    view = get_ctx().accounts.get_account(username)
    rec = view.record
    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_column(style="bold", width=16)
    table.add_column()
    table.add_row("Username", view.username)
    table.add_row("Status", view.status)
    table.add_row("Auth method", view.auth_label)
    table.add_row("Token", view.masked_token)
    table.add_row("Refresh exp.", view.refresh_label)
    table.add_row("Scopes", ", ".join(view.scopes) or "—")
    table.add_row("Profile", view.html_url or "—")
    table.add_row("Avatar", view.avatar_url or "—")
    table.add_row("Added", rec.created_at.replace("T", " ")[:19])
    table.add_row("Last checked", (rec.last_checked_at or "never").replace("T", " ")[:19])
    if rec.last_error:
        table.add_row("Last error", f"[red]{rec.last_error}[/red]")
    console.print(Panel(table, title=view.username, border_style="cyan"))


@account_app.command("validate")
def account_validate(username: str = typer.Argument(..., help="GitHub username.")) -> None:
    """Re-check one account's token against GitHub."""
    _handle(lambda: _account_validate(username))


def _account_validate(username: str) -> None:
    result = get_ctx().accounts.validate_account(username)
    color = "green" if result.valid else "red"
    console.print(
        f"[bold]{result.username}[/bold]: [{color}]{result.status}[/{color}] — {result.message}"
    )
    if not result.valid:
        raise typer.Exit(code=1)


@account_app.command("validate-all")
def account_validate_all() -> None:
    """Re-check every connected account's token."""
    _handle(lambda: _account_validate_all())


def _account_validate_all() -> None:
    ctx = get_ctx()
    if not ctx.accounts.list_accounts():
        console.print("[yellow]No accounts connected.[/yellow]")
        return
    _print_status_table(ctx.check_status())


@account_app.command("update")
def account_update(
    username: str = typer.Argument(..., help="GitHub username."),
    token_env: str = typer.Option(
        "GAM_TOKEN", "--token-env", help="Environment variable holding the new PAT."
    ),
) -> None:
    """Replace the stored token for an account."""
    _handle(lambda: _account_update(username, token_env))


def _account_update(username: str, token_env: str) -> None:
    ctx = get_ctx()
    token = os.environ.get(token_env, "").strip()
    if not token:
        token = typer.prompt("New Personal Access Token", hide_input=True).strip()
    if not token:
        _fail(ValueError("No token provided."))
    view = ctx.accounts.update_token(username, token)
    console.print(
        f"[green]Token updated for[/green] [bold]{view.username}[/bold] ({view.masked_token})."
    )


@account_app.command("remove")
def account_remove(
    username: str = typer.Argument(..., help="GitHub username."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt."),
) -> None:
    """Disconnect an account and delete its stored token."""
    _handle(lambda: _account_remove(username, yes))


def _account_remove(username: str, yes: bool) -> None:
    ctx = get_ctx()
    view = ctx.accounts.get_account(username)
    if not yes and not typer.confirm(f"Remove account {view.username} and its stored token?"):
        console.print("[yellow]Cancelled.[/yellow]")
        raise typer.Exit()
    ctx.accounts.remove_account(view.username)
    console.print(f"[green]Removed[/green] [bold]{view.username}[/bold].")


# --------------------------------------------------------------------------
# Repository
# --------------------------------------------------------------------------
@repo_app.command("info")
def repo_info(reference: str = typer.Argument(..., help="owner/repository or GitHub URL.")) -> None:
    """Show repository details from GitHub."""
    _handle(lambda: _repo_info(reference))


def _repo_info(reference: str) -> None:
    info = get_ctx().repositories.get_info(reference)
    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_column(style="bold", width=14)
    table.add_column()
    table.add_row("Repository", info.full_name)
    table.add_row("Owner", info.owner)
    table.add_row("Description", info.description or "—")
    table.add_row("URL", info.html_url)
    table.add_row("Stars", f"{info.stargazers_count:,}")
    table.add_row("Visibility", info.visibility)
    table.add_row("Language", info.language or "—")
    table.add_row("Default branch", info.default_branch or "—")
    table.add_row("Archived", "yes" if info.archived else "no")
    console.print(Panel(table, title=info.full_name, border_style="yellow"))


@repo_app.command("status")
def repo_status(
    reference: str = typer.Argument(..., help="owner/repository or GitHub URL."),
    account: str | None = typer.Option(None, "--account", "-a", help="Check only this account."),
) -> None:
    """Show star status per connected account."""
    _handle(lambda: _repo_status(reference, account))


def _repo_status(reference: str, account: str | None) -> None:
    ctx = get_ctx()
    info = ctx.repositories.get_info(reference)
    if account:
        statuses = [ctx.stars.status_for_account(account, info.full_name)]
    else:
        statuses = ctx.stars.status_for_all(info.full_name)
    if not statuses:
        console.print("[yellow]No accounts connected.[/yellow]")
        return
    table = Table(title=f"Star status — {info.full_name}", header_style="bold cyan")
    table.add_column("Account", style="bold")
    table.add_column("Star status")
    table.add_column("Detail")
    for status in statuses:
        color = "yellow" if status.starred else ("green" if status.starred is False else "red")
        table.add_row(status.account, f"[{color}]{status.label}[/{color}]", status.message or "")
    console.print(table)


def _require_account(ctx: AppContext, account: str) -> str:
    return ctx.accounts.get_account(account).username


@repo_app.command("star")
def repo_star(
    reference: str = typer.Argument(..., help="owner/repository or GitHub URL."),
    account: str | None = typer.Option(
        None, "--account", "-a", help="Account that will star the repository."
    ),
    all_accounts: bool = typer.Option(
        False, "--all", help="Star using every connected account (bulk)."
    ),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt."),
) -> None:
    """Star a repository with one account, or with --all for every account."""
    _handle(lambda: _bulk_star(reference, account, all_accounts, yes, starred=True))


@repo_app.command("unstar")
def repo_unstar(
    reference: str = typer.Argument(..., help="owner/repository or GitHub URL."),
    account: str | None = typer.Option(
        None, "--account", "-a", help="Account that will unstar the repository."
    ),
    all_accounts: bool = typer.Option(
        False, "--all", help="Unstar using every connected account (bulk)."
    ),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt."),
) -> None:
    """Unstar a repository with one account, or with --all for every account."""
    _handle(lambda: _bulk_star(reference, account, all_accounts, yes, starred=False))


def _bulk_star(
    reference: str, account: str | None, all_accounts: bool, yes: bool, *, starred: bool
) -> None:
    ctx = get_ctx()
    owner, repo = ctx.repositories.parse(reference)
    targets = _resolve_targets(ctx, account, all_accounts)
    verb = "Star" if starred else "Unstar"
    past = "Starred" if starred else "Unstarred"
    who = "all accounts" if all_accounts else f"the account {targets[0]}"
    if not yes and not typer.confirm(f"{verb} {owner}/{repo} using {who} ({len(targets)})?"):
        console.print("[yellow]Cancelled.[/yellow]")
        raise typer.Exit()
    if len(targets) == 1:
        status = ctx.stars.set_starred(targets[0], f"{owner}/{repo}", starred)
        console.print(
            f"[green]{past}[/green] [bold]{owner}/{repo}[/bold] as [bold]{status.account}[/bold]."
        )
        return
    results = ctx.stars.set_starred_many(targets, f"{owner}/{repo}", starred)
    ok = [r for r in results if r.starred is not None]
    console.print(
        f"[green]{past}[/green] [bold]{owner}/{repo}[/bold] for {len(ok)}/{len(results)} accounts."
    )
    for r in results:
        if r.starred is None:
            console.print(f"  [red]{r.account}: {r.message}[/red]")


def _resolve_targets(ctx: AppContext, account: str | None, all_accounts: bool) -> list[str]:
    if all_accounts:
        names = [v.username for v in ctx.accounts.list_accounts()]
        if not names:
            _fail(ValueError("No accounts connected."))
        return names
    if not account:
        _fail(ValueError("Pass --account USERNAME or --all."))
    return [_require_account(ctx, account)]


# --------------------------------------------------------------------------
# Follow
# --------------------------------------------------------------------------
@follow_app.command("info")
def follow_info(username: str = typer.Argument(..., help="GitHub username.")) -> None:
    """Show a GitHub user's public profile."""
    _handle(lambda: _follow_info(username))


def _follow_info(username: str) -> None:
    user = get_ctx().follows.get_user(username)
    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_column(style="bold", width=12)
    table.add_column()
    table.add_row("Username", user.username)
    table.add_row("Name", user.name or "—")
    table.add_row("Profile", user.html_url)
    table.add_row("Avatar", user.avatar_url or "—")
    table.add_row("Followers", f"{user.followers:,}")
    table.add_row("Following", f"{user.following:,}")
    if user.bio:
        table.add_row("Bio", user.bio)
    console.print(Panel(table, title=user.username, border_style="blue"))


@follow_app.command("status")
def follow_status(
    username: str = typer.Argument(..., help="Target GitHub username."),
    account: str | None = typer.Option(None, "--account", "-a", help="Check only this account."),
) -> None:
    """Show whether each connected account follows the user."""
    _handle(lambda: _follow_status(username, account))


def _follow_status(username: str, account: str | None) -> None:
    ctx = get_ctx()
    user = ctx.follows.get_user(username)
    if account:
        statuses = [ctx.follows.status_for_account(account, user.username)]
    else:
        statuses = ctx.follows.status_for_all(user.username)
    if not statuses:
        console.print("[yellow]No accounts connected.[/yellow]")
        return
    table = Table(title=f"Follow status — {user.username}", header_style="bold cyan")
    table.add_column("Account", style="bold")
    table.add_column("Follow status")
    table.add_column("Detail")
    for status in statuses:
        color = "green" if status.following else ("yellow" if status.following is False else "red")
        table.add_row(status.account, f"[{color}]{status.label}[/{color}]", status.message or "")
    console.print(table)


# --------------------------------------------------------------------------
# Star Manager (standalone commands, same behaviour as `gam repo`)
# --------------------------------------------------------------------------
@star_app.command("info")
def star_info(reference: str = typer.Argument(..., help="owner/repository or GitHub URL.")) -> None:
    """Show repository details from GitHub."""
    _handle(lambda: _repo_info(reference))


@star_app.command("status")
def star_status(
    reference: str = typer.Argument(..., help="owner/repository or GitHub URL."),
    account: str | None = typer.Option(None, "--account", "-a", help="Check only this account."),
) -> None:
    """Show star status per connected account."""
    _handle(lambda: _repo_status(reference, account))


@star_app.command("add")
def star_add(
    reference: str = typer.Argument(..., help="owner/repository or GitHub URL."),
    account: str | None = typer.Option(
        None, "--account", "-a", help="Account that will star the repository."
    ),
    all_accounts: bool = typer.Option(
        False, "--all", help="Star using every connected account (bulk)."
    ),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt."),
) -> None:
    """Star a repository with one account, or with --all for every account."""
    _handle(lambda: _bulk_star(reference, account, all_accounts, yes, starred=True))


@star_app.command("remove")
def star_remove(
    reference: str = typer.Argument(..., help="owner/repository or GitHub URL."),
    account: str | None = typer.Option(
        None, "--account", "-a", help="Account that will unstar the repository."
    ),
    all_accounts: bool = typer.Option(
        False, "--all", help="Unstar using every connected account (bulk)."
    ),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt."),
) -> None:
    """Unstar a repository with one account, or with --all for every account."""
    _handle(lambda: _bulk_star(reference, account, all_accounts, yes, starred=False))


# --------------------------------------------------------------------------
# Follow mutations (single account or --all)
# --------------------------------------------------------------------------
@follow_app.command("add")
def follow_add(
    username: str = typer.Argument(..., help="Target GitHub username."),
    account: str | None = typer.Option(
        None, "--account", "-a", help="Account that will follow the user."
    ),
    all_accounts: bool = typer.Option(
        False, "--all", help="Follow using every connected account (bulk)."
    ),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt."),
) -> None:
    """Follow a GitHub user with one account, or with --all for every account."""
    _handle(lambda: _bulk_follow(username, account, all_accounts, yes, following=True))


@follow_app.command("remove")
def follow_remove(
    username: str = typer.Argument(..., help="Target GitHub username."),
    account: str | None = typer.Option(
        None, "--account", "-a", help="Account that will unfollow the user."
    ),
    all_accounts: bool = typer.Option(
        False, "--all", help="Unfollow using every connected account (bulk)."
    ),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt."),
) -> None:
    """Unfollow a GitHub user with one account, or with --all for every account."""
    _handle(lambda: _bulk_follow(username, account, all_accounts, yes, following=False))


def _bulk_follow(
    username: str, account: str | None, all_accounts: bool, yes: bool, *, following: bool
) -> None:
    ctx = get_ctx()
    target = ctx.follows.get_user(username).username
    targets = _resolve_targets(ctx, account, all_accounts)
    verb = "Follow" if following else "Unfollow"
    past = "Following" if following else "Unfollowed"
    who = "all accounts" if all_accounts else f"the account {targets[0]}"
    if not yes and not typer.confirm(f"{verb} {target} using {who} ({len(targets)})?"):
        console.print("[yellow]Cancelled.[/yellow]")
        raise typer.Exit()
    if len(targets) == 1:
        status = ctx.follows.set_following(targets[0], target, following)
        console.print(
            f"[green]{past}[/green] [bold]{target}[/bold] as [bold]{status.account}[/bold]."
        )
        return
    results = ctx.follows.set_following_many(targets, target, following)
    ok = [r for r in results if r.following is not None]
    console.print(
        f"[green]{past}[/green] [bold]{target}[/bold] for {len(ok)}/{len(results)} accounts."
    )
    for r in results:
        if r.following is None:
            console.print(f"  [red]{r.account}: {r.message}[/red]")


# --------------------------------------------------------------------------
# Authentication (GitHub OAuth App device flow by default, or an optional PAT)
# --------------------------------------------------------------------------
@auth_app.command("login")
def auth_login(
    method: str = typer.Option(
        "oauth",
        "--method",
        "-m",
        help="oauth (GitHub OAuth device flow, default) or pat (Personal Access Token).",
    ),
    token_env: str = typer.Option(
        "GAM_TOKEN", "--token-env", help="Environment variable holding the PAT."
    ),
    no_browser: bool = typer.Option(False, "--no-browser", help="Do not open the browser."),
    relogin: str | None = typer.Option(
        None,
        "--relogin",
        help="Re-authorise this already-connected account via OAuth (e.g. a retired GitHub App login).",
    ),
) -> None:
    """Sign in with GitHub: OAuth device flow (default: open the page, enter the code) or a PAT."""
    chosen = method.strip().lower()
    if chosen in ("pat", "existing", "token"):
        _handle(lambda: _account_add(token_env))
        return
    if chosen not in ("oauth", "oauth-app", "oauth_app", "device"):
        _fail(ValueError("--method must be oauth (default) or pat."))
    _handle(lambda: _auth_login_device(no_browser, relogin))


def _auth_login_device(no_browser: bool, relogin: str | None) -> None:
    ctx = get_ctx()
    if relogin:
        ctx.accounts.get_account(relogin)  # fail early if unknown
    code = ctx.accounts.start_device_login()
    copied = copy_to_clipboard(code.user_code)
    copied_note = " (copied to the clipboard)" if copied else ""
    console.print(
        Panel(
            f"Open [bold]{code.verification_uri}[/bold] and enter the code:\n\n"
            f"    [bold cyan]{code.user_code}[/bold cyan]{copied_note}\n\n"
            f"Authorise [bold]{APP_NAME}[/bold] (OAuth App). The code expires in "
            f"{max(1, code.expires_in // 60)} minutes. Waiting for approval…",
            title="GitHub login",
            border_style="cyan",
        )
    )
    if not no_browser:
        try:
            import webbrowser

            webbrowser.open(code.verification_uri)
        except Exception:
            pass  # printing the URL is enough when no browser is available
    if relogin:
        view = ctx.accounts.complete_device_relogin(relogin, code)
    else:
        view = ctx.accounts.complete_device_login(code)
    _print_account_panel(view, title="Signed in with GitHub")


@auth_app.command("logout")
def auth_logout(
    username: str = typer.Argument(..., help="GitHub username."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt."),
) -> None:
    """Sign out of one account and delete its stored credentials."""
    _handle(lambda: _account_remove(username, yes))


@auth_app.command("status")
def auth_status() -> None:
    """Show the authentication method and status of every account."""
    _handle(lambda: _auth_status())


def _auth_status() -> None:
    views = get_ctx().accounts.list_accounts()
    if not views:
        console.print("[yellow]No accounts connected.[/yellow]")
        return
    table = Table(title="Authentication", header_style="bold cyan")
    table.add_column("Account", style="bold")
    table.add_column("Method")
    table.add_column("Status")
    table.add_column("Refresh exp.")
    for view in views:
        color = "green" if view.record.is_valid else "red"
        table.add_row(
            view.username,
            view.auth_label,
            f"[{color}]{view.status}[/{color}]",
            view.refresh_label,
        )
    console.print(table)


# --------------------------------------------------------------------------
# Configuration / database / logs
# --------------------------------------------------------------------------
@config_app.command("show")
def config_show() -> None:
    """Show current settings. Tokens are never printed."""
    cfg = get_ctx().configuration.load()
    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_column(style="bold", width=22)
    table.add_column()
    table.add_row("theme", cfg.theme)
    table.add_row("request_timeout", str(cfg.request_timeout))
    table.add_row("max_workers", str(cfg.max_workers))
    table.add_row("github-client-id", cfg.github_client_id or "(not set)")
    console.print(Panel(table, title="Configuration", border_style="cyan"))


@config_app.command("set")
def config_set(
    key: str = typer.Argument(..., help="Setting name, e.g. github-client-id."),
    value: str = typer.Argument(..., help="New value."),
) -> None:
    """Change one setting (theme, request-timeout, max-workers, github-client-id)."""
    _handle(lambda: _config_set(key, value))


def _config_set(key: str, value: str) -> None:
    ctx = get_ctx()
    normalised = key.strip().lower().replace("-", "_")
    if normalised not in {
        "theme",
        "request_timeout",
        "max_workers",
        "github_client_id",
    }:
        _fail(ValueError(f"Unknown setting {key!r}."))
    if normalised == "request_timeout":
        value = float(value)
    elif normalised == "max_workers":
        value = int(value)
    ctx.save_settings(**{normalised: value})
    shown = "***" if "token" in normalised else value
    console.print(f"[green]Saved[/green] {key} = {shown}")


@config_app.command("path")
def config_path() -> None:
    """Print the configuration directory."""
    console.print(str(get_ctx().configuration.config_dir))


@db_app.command("backup")
def db_backup() -> None:
    """Write a consistent backup copy of the SQLite database."""
    _handle(lambda: _db_backup())


def _db_backup() -> None:
    ctx = get_ctx()
    target = ctx.database.backup(ctx.configuration.backups_dir)
    console.print(f"[green]Backup written:[/green] {target}")


def _print_status_table(rows) -> None:
    table = Table(title=f"GitHub Account Manager — Accounts: {len(rows)}", header_style="bold cyan")
    table.add_column("Username", style="bold")
    table.add_column("Auth")
    table.add_column("Profile")
    table.add_column("Star")
    table.add_column("Follow")
    if not rows:
        console.print("[yellow]No accounts connected.[/yellow]")
        return
    for row in rows:
        auth_color = "green" if row.auth == "Valid" else "red"
        profile_color = {"Public": "green", "Spammy": "red"}.get(row.profile, "dim")
        table.add_row(
            row.username,
            f"[{auth_color}]{row.auth}[/{auth_color}]",
            f"[{profile_color}]{row.profile}[/{profile_color}]",
            row.star,
            row.follow,
        )
    console.print(table)


@app.command()
def logs(
    limit: int = typer.Option(50, "--limit", "-n", min=1, max=1000, help="Number of entries."),
    account: str | None = typer.Option(None, "--account", "-a", help="Filter by account."),
) -> None:
    """Show recent activity entries recorded by the GUI and CLI."""
    ctx = get_ctx()
    entries = ctx.activity.list(limit=limit, account=account)
    if not entries:
        console.print("[yellow]No activity recorded yet.[/yellow]")
        return
    table = Table(title="Activity", header_style="bold cyan")
    table.add_column("Time (UTC)")
    table.add_column("Account", style="bold")
    table.add_column("Action")
    table.add_column("Target")
    table.add_column("Status")
    table.add_column("Message")
    for entry in entries:
        color = "green" if entry.status == "success" else "red"
        table.add_row(
            entry.timestamp.replace("T", " ")[:19],
            entry.account or "—",
            entry.action,
            entry.target or "—",
            f"[{color}]{entry.status}[/{color}]",
            entry.message,
        )
    console.print(table)


def main() -> None:  # pragma: no cover - thin wrapper for `python -m`
    app()


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
