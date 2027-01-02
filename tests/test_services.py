"""Account, star, follow, and status services against the fake API."""

from __future__ import annotations

import pytest

from github_manager.errors import AccountNotFoundError, DuplicateAccountError
from github_manager.github.client import AuthError, NotFoundError
from tests.conftest import TOKENS


def add(ctx, who: str):
    return ctx.accounts.add_account(TOKENS[who])


# ----- accounts -----------------------------------------------------------
def test_add_account_detects_username_and_stores_only_ciphertext(ctx):
    view = add(ctx, "alice")
    assert view.username == "alice"
    assert view.status == "Connected"
    assert view.avatar_url.endswith("/alice")
    assert view.scopes == ("public_repo", "user:follow")
    assert TOKENS["alice"] not in view.masked_token

    raw = ctx.database.get_account("alice")
    assert TOKENS["alice"] not in raw.token_encrypted
    assert ctx.accounts.get_token("alice") == TOKENS["alice"]


def test_duplicate_account_is_prevented(ctx):
    add(ctx, "alice")
    with pytest.raises(DuplicateAccountError):
        add(ctx, "alice")
    assert len(ctx.accounts.list_accounts()) == 1


def test_add_with_invalid_token_raises_and_stores_nothing(ctx, fake_github):
    fake_github.add_identity("ghost", "tok_ghost_000000000000")
    fake_github.revoked.add("tok_ghost_000000000000")
    with pytest.raises(AuthError):
        ctx.accounts.add_account("tok_ghost_000000000000")
    assert ctx.accounts.list_accounts() == []


def test_update_token_rejects_token_for_a_different_user(ctx):
    add(ctx, "alice")
    with pytest.raises(DuplicateAccountError):
        ctx.accounts.update_token("alice", TOKENS["bob"])
    assert ctx.accounts.get_token("alice") == TOKENS["alice"]


def test_update_token_accepts_new_token_for_same_user(ctx, fake_github):
    add(ctx, "alice")
    fake_github.add_identity("alice", "tok_alice_new_00000000")
    view = ctx.accounts.update_token("alice", "tok_alice_new_00000000")
    assert view.username == "alice"
    assert ctx.accounts.get_token("alice") == "tok_alice_new_00000000"


def test_validate_account_marks_revoked_token_invalid(ctx, fake_github):
    add(ctx, "alice")
    fake_github.revoked.add(TOKENS["alice"])
    result = ctx.accounts.validate_account("alice")
    assert result.valid is False and result.status == "Invalid"
    assert ctx.accounts.get_account("alice").status == "Invalid"
    assert ctx.accounts.get_account("alice").record.last_error

    fake_github.revoked.clear()
    assert ctx.accounts.validate_account("alice").valid is True
    assert ctx.accounts.get_account("alice").status == "Connected"


def test_validate_all_and_remove(ctx):
    add(ctx, "alice")
    add(ctx, "bob")
    results = ctx.accounts.validate_all()
    assert {r.username: r.valid for r in results} == {"alice": True, "bob": True}
    ctx.accounts.remove_account("alice")
    assert [v.username for v in ctx.accounts.list_accounts()] == ["bob"]
    with pytest.raises(AccountNotFoundError):
        ctx.accounts.get_account("alice")


def test_activity_is_recorded_for_account_lifecycle(ctx):
    add(ctx, "alice")
    ctx.accounts.validate_account("alice")
    ctx.accounts.remove_account("alice")
    actions = [e.action for e in ctx.activity.list()]
    assert actions[:3] == ["account_removed", "validate", "account_added"]


def test_profiles_are_checked_without_a_token_and_persisted(ctx, fake_github):
    add(ctx, "alice")
    add(ctx, "bob")
    fake_github.hidden_profiles.add("bob")
    results = {r.account: r for r in ctx.accounts.check_profiles()}
    assert results["alice"].label == "Public" and results["bob"].label == "Spammy"
    web = [c for c in fake_github.calls if c.path in ("/alice", "/bob")]
    assert {c.path for c in web} == {"/alice", "/bob"} and all(c.token is None for c in web)
    # Stored in the database, so a fresh service (next app open) still shows them.
    stored = {v.username: v.profile_label for v in ctx.accounts.list_accounts()}
    assert stored == {"alice": "Public", "bob": "Spammy"}


def test_profile_check_failure_is_unknown_not_spammy(ctx, fake_github):
    add(ctx, "alice")
    fake_github.fail_next.append((500, {}, {"message": "boom"}))
    result = ctx.accounts.check_profile("alice")
    assert result.public is None and result.label == "Unknown"


def test_bulk_star_flags_spammy_and_checks_profile_once_per_account(ctx, fake_github):
    add(ctx, "alice")
    add(ctx, "bob")
    fake_github.hidden_profiles.add("bob")
    results = ctx.stars.set_starred_many(["alice", "bob"], "octo/demo", True)
    by_name = {r.account: r for r in results}
    assert by_name["alice"].starred is True and by_name["alice"].spammy is False
    assert by_name["bob"].starred is True and by_name["bob"].spammy is True
    assert "Spammy" in by_name["bob"].message
    # One token-less web lookup per account, no Authorization header sent to github.com.
    web = [c for c in fake_github.calls if c.path in ("/alice", "/bob")]
    assert len(web) == 2 and all(c.token is None for c in web)
    assert ctx.accounts.get_account("bob").profile_label == "Spammy"


def test_bulk_follow_flags_spammy_and_skips_profile_check_for_failures(ctx, fake_github):
    add(ctx, "alice")
    add(ctx, "bob")
    fake_github.hidden_profiles.add("alice")
    fake_github.revoked.add(TOKENS["bob"])
    results = ctx.follows.set_following_many(["alice", "bob"], "target", True)
    by_name = {r.account: r for r in results}
    assert by_name["alice"].spammy is True
    assert by_name["bob"].following is None
    web = [c for c in fake_github.calls if c.path in ("/alice", "/bob")]
    assert [c.path for c in web] == ["/alice"]


# ----- repository + stars -------------------------------------------------
def test_repository_lookup_by_slug_and_url(ctx):
    info = ctx.repositories.get_info("octo/demo")
    assert info.full_name == "octo/demo" and info.stargazers_count == 42
    assert ctx.repositories.get_info("https://github.com/octo/demo").full_name == "octo/demo"
    with pytest.raises(NotFoundError):
        ctx.repositories.get_info("octo/missing")


def test_star_status_for_all_and_single_account(ctx):
    add(ctx, "alice")
    add(ctx, "bob")
    statuses = {s.account: s.starred for s in ctx.stars.status_for_all("octo/demo")}
    assert statuses == {"alice": False, "bob": False}
    assert ctx.stars.status_for_account("alice", "octo/demo").label == "Not starred"


def test_star_then_unstar_uses_only_the_selected_account(ctx, fake_github):
    add(ctx, "alice")
    add(ctx, "bob")

    ctx.stars.star("alice", "octo/demo")
    assert fake_github.starred["alice"] == {"octo/demo"}
    assert fake_github.starred["bob"] == set()
    assert fake_github.repo["octo/demo"]["stargazers_count"] == 43
    assert ctx.stars.status_for_account("alice", "octo/demo").label == "Starred"

    # Only alice issued the PUT; bob never did.
    puts = fake_github.calls_for("PUT", "/user/starred/octo/demo")
    assert [c.token for c in puts] == [TOKENS["alice"]]

    ctx.stars.unstar("alice", "octo/demo")
    assert fake_github.starred["alice"] == set()
    assert fake_github.repo["octo/demo"]["stargazers_count"] == 42


def test_star_error_is_logged_and_reraised(ctx, fake_github):
    add(ctx, "alice")
    fake_github.revoked.add(TOKENS["alice"])
    with pytest.raises(AuthError):
        ctx.stars.star("alice", "octo/demo")
    assert ctx.activity.list()[0].status == "error"


def test_bulk_star_and_unstar_apply_to_every_selected_account(ctx, fake_github):
    add(ctx, "alice")
    add(ctx, "bob")
    add(ctx, "carol")

    results = ctx.stars.set_starred_many(["alice", "bob"], "octo/demo", True)
    assert [(r.account, r.starred) for r in results] == [("alice", True), ("bob", True)]
    assert fake_github.starred["alice"] == {"octo/demo"}
    assert fake_github.starred["bob"] == {"octo/demo"}
    assert fake_github.starred["carol"] == set()
    assert fake_github.repo["octo/demo"]["stargazers_count"] == 44

    results = ctx.stars.set_starred_many(["alice", "bob"], "octo/demo", False)
    assert all(r.starred is False for r in results)
    assert fake_github.repo["octo/demo"]["stargazers_count"] == 42


def test_bulk_star_collects_per_account_errors_and_continues(ctx, fake_github):
    add(ctx, "alice")
    add(ctx, "bob")
    add(ctx, "carol")
    fake_github.revoked.add(TOKENS["bob"])

    results = ctx.stars.set_starred_many(["alice", "bob", "carol"], "octo/demo", True)
    by_name = {r.account: r for r in results}
    assert by_name["alice"].starred is True
    assert by_name["bob"].starred is None and by_name["bob"].message
    assert by_name["carol"].starred is True
    assert fake_github.repo["octo/demo"]["stargazers_count"] == 44


# ----- follow -------------------------------------------------------------
def test_user_lookup(ctx):
    user = ctx.follows.get_user("target")
    assert user.username == "target" and user.followers == 7
    with pytest.raises(NotFoundError):
        ctx.follows.get_user("nobody-here")


def test_follow_status_and_single_account_follow(ctx, fake_github):
    add(ctx, "alice")
    add(ctx, "bob")
    assert {s.account: s.following for s in ctx.follows.status_for_all("target")} == {
        "alice": False,
        "bob": False,
    }
    ctx.follows.follow("alice", "target")
    assert fake_github.followed["alice"] == {"target"}
    assert fake_github.followed["bob"] == set()
    puts = fake_github.calls_for("PUT", "/user/following/target")
    assert [c.token for c in puts] == [TOKENS["alice"]]
    assert ctx.follows.status_for_account("alice", "target").label == "Following"

    ctx.follows.unfollow("alice", "target")
    assert fake_github.followed["alice"] == set()


def test_account_cannot_follow_itself(ctx):
    add(ctx, "alice")
    with pytest.raises(ValueError):
        ctx.follows.follow("alice", "alice")


def test_bulk_follow_and_unfollow_skip_self_and_collect_errors(ctx, fake_github):
    add(ctx, "alice")
    add(ctx, "bob")
    add(ctx, "carol")
    fake_github.revoked.add(TOKENS["carol"])
    fake_github.add_identity("target", "tok_target_0000000000")

    results = ctx.follows.set_following_many(["alice", "bob", "carol"], "target", True)
    by_name = {r.account: r for r in results}
    assert by_name["alice"].following is True and by_name["bob"].following is True
    assert by_name["carol"].following is None and by_name["carol"].message
    assert fake_github.followed["alice"] == {"target"}
    assert fake_github.followed["bob"] == {"target"}
    assert fake_github.followed["target"] == set()

    results = ctx.follows.set_following_many(["target", "alice"], "target", False)
    by_name = {r.account: r for r in results}
    assert by_name["target"].following is None and "itself" in by_name["target"].message
    assert by_name["alice"].following is False
    assert fake_github.followed["alice"] == set()


# ----- status checker -----------------------------------------------------
def test_check_status_combines_auth_star_follow(ctx):
    add(ctx, "alice")
    add(ctx, "bob")
    ctx.stars.star("bob", "octo/demo")
    ctx.follows.follow("alice", "target")
    rows = {r.username: r for r in ctx.check_status(repository="octo/demo", follow_user="target")}
    assert rows["alice"].auth == "Valid" and rows["alice"].star == "Not starred"
    assert rows["alice"].follow == "Following"
    assert rows["bob"].star == "Starred" and rows["bob"].follow == "Not following"


def test_check_status_reports_invalid_accounts_as_unknown(ctx, fake_github):
    add(ctx, "alice")
    fake_github.revoked.add(TOKENS["alice"])
    row = ctx.check_status(repository="octo/demo", follow_user="target")[0]
    assert (row.auth, row.star, row.follow) == ("Invalid", "Unknown", "Unknown")


def test_check_status_validates_references_before_calling_api(ctx):
    add(ctx, "alice")
    with pytest.raises(ValueError):
        ctx.check_status(repository="not a repo")


def test_check_status_sets_profile_and_persists_latest_labels(ctx, fake_github):
    add(ctx, "alice")
    add(ctx, "bob")
    fake_github.hidden_profiles.add("bob")
    rows = {r.username: r for r in ctx.check_status(repository="octo/demo", follow_user="target")}
    assert rows["alice"].profile == "Public" and rows["bob"].profile == "Spammy"
    assert ctx.database.state_prefix("star:") == {
        "alice": "Not starred",
        "bob": "Not starred",
    }
    assert ctx.database.state_prefix("follow:") == {
        "alice": "Not following",
        "bob": "Not following",
    }
