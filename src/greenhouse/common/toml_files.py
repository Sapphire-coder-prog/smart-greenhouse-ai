"""Read a TOML file and turn every failure into a friendly ConfigError."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

from greenhouse.common.errors import ConfigError


def read_toml(path: Path, description: str) -> dict[str, Any]:
    """Read one TOML file and return its contents as a dictionary.

    `description` is a human phrase such as "the settings file", used so the
    error message says which file has the problem.
    """
    if not path.is_file():
        raise ConfigError(
            [
                f"{description} was not found. Expected it at: {path}. "
                "Check that the file exists and that you are running the "
                "command from the project's root folder."
            ]
        )
    try:
        with path.open("rb") as file:  # tomllib needs the file opened in binary mode
            return tomllib.load(file)
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(
            [
                f"{description} ({path.name}) is not valid TOML: {error}. "
                "Open the file and look near the place mentioned. Common "
                "causes: a missing quote, a missing '=' sign, or text that "
                "is not wrapped in \"double quotes\"."
            ]
        ) from error
    except OSError as error:
        raise ConfigError(
            [f"{description} could not be read ({error.strerror}). Path: {path}."]
        ) from error
