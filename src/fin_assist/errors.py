"""Exceptions the application raises on purpose, so callers can show a clear message."""


class FinAssistError(Exception):
    """Base class for the application's own errors."""


class ConfigError(FinAssistError):
    """A setting is missing or inconsistent; the message names the variable to set."""
