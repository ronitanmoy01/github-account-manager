"""Configuration directory handling and persisted settings."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from github_manager.version import default_client_id

APP_DIR_NAME = "github-account-manager"
CONFIG_DIR_ENV = "GAM_CONFIG_DIR"

THEMES = ("system", "dark", "light")


def default_config_dir() -> Path:
    """Return the configuration root, honouring ``GAM_CONFIG_DIR``."""
    override = os.environ.get(CONFIG_DIR_ENV)
    if override:
        return Path(override).expanduser()
    return Path.home() / ".config" / APP_DIR_NAME


@dataclass
class Config:
    theme: str = "system"
    request_timeout: float = 15.0
    max_workers: int = 4
    github_client_id: str = field(default_factory=default_client_id)

    def validate(self) -> Config:
        if self.theme not in THEMES:
            raise ValueError(f"theme must be one of {', '.join(THEMES)}")
        if not (1.0 <= float(self.request_timeout) <= 120.0):
            raise ValueError("request_timeout must be between 1 and 120 seconds")
        if not (1 <= int(self.max_workers) <= 16):
            raise ValueError("max_workers must be between 1 and 16")
        self.request_timeout = float(self.request_timeout)
        self.max_workers = int(self.max_workers)
        # The shipped Client ID is the default; the env var lets the app owner override it.
        self.github_client_id = (
            os.environ.get("GAM_GITHUB_CLIENT_ID", "").strip()
            or str(self.github_client_id or "").strip()
            or default_client_id()
        )
        return self


class ConfigurationService:
    """Owns the config directory layout and the ``config.json`` file."""

    def __init__(self, config_dir: Path | str | None = None) -> None:
        self.config_dir = Path(config_dir).expanduser() if config_dir else default_config_dir()
        self.database_dir = self.config_dir / "database"
        self.logs_dir = self.config_dir / "logs"
        self.cache_dir = self.config_dir / "cache"
        self.backups_dir = self.config_dir / "backups"
        self.config_file = self.config_dir / "config.json"
        self.database_file = self.database_dir / "accounts.sqlite3"
        self.log_file = self.logs_dir / "application.log"

    def ensure_dirs(self) -> None:
        for path in (
            self.config_dir,
            self.database_dir,
            self.logs_dir,
            self.cache_dir,
            self.backups_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)

    def load(self) -> Config:
        self.ensure_dirs()
        if not self.config_file.exists():
            cfg = Config()
            self.save(cfg)
            return cfg
        try:
            raw = json.loads(self.config_file.read_text(encoding="utf-8"))
            known = {f.name for f in fields(Config)}
            cfg = Config(**{k: v for k, v in raw.items() if k in known})
            return cfg.validate()
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            # A corrupt config must never lock the user out of the app.
            return Config()

    def save(self, cfg: Config) -> None:
        cfg.validate()
        self.ensure_dirs()
        tmp = self.config_file.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(asdict(cfg), indent=2) + "\n", encoding="utf-8")
        tmp.replace(self.config_file)

    def update(self, **changes: object) -> Config:
        cfg = self.load()
        for key, value in changes.items():
            if hasattr(cfg, key):
                setattr(cfg, key, value)
        cfg.validate()
        self.save(cfg)
        return cfg

    def paths(self) -> dict[str, str]:
        return {
            "config_dir": str(self.config_dir),
            "config_file": str(self.config_file),
            "database": str(self.database_file),
            "logs": str(self.log_file),
            "cache": str(self.cache_dir),
            "backups": str(self.backups_dir),
        }
