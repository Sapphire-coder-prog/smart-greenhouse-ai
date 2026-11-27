"""A tiny wrapper that keeps secret values out of logs and error messages."""

from __future__ import annotations


class Secret:
    """Holds a secret string (for example an API key).

    Printing it, logging it or putting it inside another object's repr shows
    only a placeholder. The real value is available only by calling reveal(),
    so any code that uses the secret has to do so on purpose.
    """

    def __init__(self, value: str) -> None:
        self._value = value

    def reveal(self) -> str:
        """Return the real value. Call this only where it is truly needed."""
        return self._value

    def __repr__(self) -> str:
        return "Secret('***hidden***')"

    __str__ = __repr__
