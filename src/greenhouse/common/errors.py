"""Errors raised while loading configuration."""

from __future__ import annotations


class ConfigError(Exception):
    """The configuration is missing or wrong.

    It carries a LIST of problems rather than one message, so a beginner can
    fix everything in one go instead of discovering problems one at a time.
    """

    def __init__(self, problems: list[str]) -> None:
        self.problems = list(problems)
        lines = [f"Found {len(self.problems)} configuration problem(s):"]
        for number, problem in enumerate(self.problems, start=1):
            lines.append(f"  {number}. {problem}")
        super().__init__("\n".join(lines))
