"""Load and validate all project configuration.

Sources, in plain words:
  * config/settings.toml          general settings (no secrets)
  * config/thingspeak_mapping.toml  hardware details (all "pending" for now)
  * environment variables / .env   the ThingSpeak channel ID and optional key

Everything is checked together and ALL problems are reported at once.
Secret values are never put into messages or logs.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping, TypeVar
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import dotenv_values

from greenhouse.common.errors import ConfigError
from greenhouse.common.mapping import SensorMapping, load_mapping
from greenhouse.common.secret import Secret
from greenhouse.common.toml_files import read_toml

logger = logging.getLogger(__name__)

SETTINGS_FILE = Path("config") / "settings.toml"
MAPPING_FILE = Path("config") / "thingspeak_mapping.toml"
ENV_FILE = ".env"

ENV_CHANNEL_ID = "THINGSPEAK_CHANNEL_ID"
ENV_READ_KEY = "THINGSPEAK_READ_API_KEY"

VALID_LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")
_PLACEHOLDER_PREFIX = "your_"  # the example text used in .env.example

T = TypeVar("T")


@dataclass(frozen=True)
class AppSettings:
    name: str
    timezone: str
    log_level: str


@dataclass(frozen=True)
class PathSettings:
    project_root: Path
    data_dir: Path
    database_file: Path  # full path; the file is NOT created yet (Step 4)


@dataclass(frozen=True)
class ThingSpeakSettings:
    channel_id: str
    read_api_key: Secret | None  # None means "no key set"


@dataclass(frozen=True)
class Settings:
    app: AppSettings
    paths: PathSettings
    thingspeak: ThingSpeakSettings
    mapping: SensorMapping


def find_project_root() -> Path:
    """The project root is three folders above this file:
    <root>/src/greenhouse/common/settings.py
    """
    return Path(__file__).resolve().parents[3]


# ---------------------------------------------------------------- helpers


def _collect(problems: list[str], function: Callable[..., T], *args: Any) -> T | None:
    """Run `function`; if it raises ConfigError, save its problems and return None.

    This lets us keep going after a failure so we can report everything at once.
    """
    try:
        return function(*args)
    except ConfigError as error:
        problems.extend(error.problems)
        return None


def _section(data: dict[str, Any], name: str, problems: list[str]) -> dict[str, Any] | None:
    table = data.get(name)
    if not isinstance(table, dict):
        problems.append(f"{SETTINGS_FILE.as_posix()} needs a [{name}] section.")
        return None
    return table


def _text(table: dict[str, Any], section: str, key: str, problems: list[str]) -> str | None:
    value = table.get(key)
    where = f"{SETTINGS_FILE.as_posix()}, section [{section}]"
    if value is None:
        problems.append(f"{where} is missing '{key}'.")
        return None
    if not isinstance(value, str) or not value.strip():
        problems.append(f"{where}: '{key}' must be text in \"double quotes\" and not empty.")
        return None
    return value.strip()


# ------------------------------------------------------- settings.toml parts


def _read_app(data: dict[str, Any], problems: list[str]) -> AppSettings | None:
    table = _section(data, "app", problems)
    if table is None:
        return None
    name = _text(table, "app", "name", problems)
    timezone = _text(table, "app", "timezone", problems)
    log_level = _text(table, "app", "log_level", problems)

    if timezone is not None:
        try:
            ZoneInfo(timezone)
        except (ZoneInfoNotFoundError, ValueError):
            problems.append(
                f"{SETTINGS_FILE.as_posix()}: timezone '{timezone}' is not recognised. "
                "Use a name like \"UTC\" or \"Europe/London\". On Windows, also make sure "
                "the 'tzdata' package is installed (pip install -r requirements.txt)."
            )
    if log_level is not None:
        log_level = log_level.upper()
        if log_level not in VALID_LOG_LEVELS:
            problems.append(
                f"{SETTINGS_FILE.as_posix()}: log_level must be one of "
                f"{', '.join(VALID_LOG_LEVELS)}."
            )

    if None in (name, timezone, log_level):
        return None
    return AppSettings(name=name, timezone=timezone, log_level=log_level)


def _read_paths(
    data: dict[str, Any], project_root: Path, problems: list[str]
) -> PathSettings | None:
    table = _section(data, "paths", problems)
    if table is None:
        return None
    data_dir = _text(table, "paths", "data_dir", problems)
    database_file = _text(table, "paths", "database_file", problems)
    if data_dir is None or database_file is None:
        return None
    # Path / "relative" joins them; if data_dir is absolute, Python keeps it as is.
    data_path = project_root / data_dir
    return PathSettings(
        project_root=project_root,
        data_dir=data_path,
        database_file=data_path / database_file,
    )


# ------------------------------------------------------- environment parts


def _read_environment(project_root: Path, environ: Mapping[str, str] | None) -> dict[str, str]:
    """Combine .env file values with real environment variables.

    A real environment variable wins over the .env file. We read the .env file
    into a dictionary on purpose, instead of letting python-dotenv change
    os.environ, so loading settings has no hidden side effects.
    """
    if environ is not None:  # used by the tests
        return dict(environ)
    file_values: dict[str, str] = {}
    env_path = project_root / ENV_FILE
    if env_path.is_file():
        file_values = {k: v for k, v in dotenv_values(env_path).items() if v is not None}
    return {**file_values, **os.environ}


def _read_thingspeak(
    env: dict[str, str], project_root: Path, problems: list[str]
) -> ThingSpeakSettings | None:
    # The messages below NEVER print the values, because a mistyped value
    # might be a secret that landed in the wrong variable.
    how_to_fix = (
        f"Create the file {ENV_FILE} (Windows: copy .env.example .env) and set it there."
        if not (project_root / ENV_FILE).is_file()
        else f"Set it in your {ENV_FILE} file."
    )

    channel_id = env.get(ENV_CHANNEL_ID, "").strip()
    channel_ok = True
    if not channel_id:
        problems.append(f"The environment variable {ENV_CHANNEL_ID} is missing or empty. {how_to_fix}")
        channel_ok = False
    elif channel_id.lower().startswith(_PLACEHOLDER_PREFIX):
        problems.append(
            f"{ENV_CHANNEL_ID} still contains the placeholder text from .env.example. "
            "Replace it with the real channel ID from the hardware team."
        )
        channel_ok = False
    elif not channel_id.isdigit():
        problems.append(
            f"{ENV_CHANNEL_ID} must contain digits only (a ThingSpeak channel ID is a "
            "number). It currently contains other characters."
        )
        channel_ok = False

    raw_key = env.get(ENV_READ_KEY, "").strip()
    read_key: Secret | None = None
    if raw_key.lower().startswith(_PLACEHOLDER_PREFIX):
        problems.append(
            f"{ENV_READ_KEY} still contains placeholder text. Put the real READ key "
            "there, or leave it empty if the channel is public."
        )
    elif raw_key:
        read_key = Secret(raw_key)

    if not channel_ok:
        return None
    return ThingSpeakSettings(channel_id=channel_id, read_api_key=read_key)


# ---------------------------------------------------------------- public API


def load_settings(
    project_root: Path | None = None,
    environ: Mapping[str, str] | None = None,
) -> Settings:
    """Load, validate and return all settings.

    Raises ConfigError listing every problem found. `project_root` and
    `environ` exist so tests can use temporary folders and fake variables.
    """
    root = Path(project_root) if project_root is not None else find_project_root()
    problems: list[str] = []

    settings_data = _collect(problems, read_toml, root / SETTINGS_FILE, "the settings file")
    mapping = _collect(problems, load_mapping, root / MAPPING_FILE)

    app = _read_app(settings_data, problems) if settings_data is not None else None
    paths = _read_paths(settings_data, root, problems) if settings_data is not None else None
    thingspeak = _read_thingspeak(_read_environment(root, environ), root, problems)

    if problems:
        raise ConfigError(problems)

    # If we reach here, nothing is None (every failure added a problem).
    assert app is not None and paths is not None
    assert thingspeak is not None and mapping is not None
    logger.debug("Configuration loaded successfully.")
    return Settings(app=app, paths=paths, thingspeak=thingspeak, mapping=mapping)
