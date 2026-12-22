"""Star Manager page: same repository star/unstar tools as the Repository page."""

from __future__ import annotations

from github_manager.ui.pages.repositories import RepositoriesPage


class StarPage(RepositoriesPage):
    title = "Star Manager"
    subtitle = "Check star status and star or unstar a repository for one or all accounts."
