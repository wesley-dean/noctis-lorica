"""Define application-owned failure categories independent of CLI presentation.

These exceptions communicate failure categories across the application boundary.
Their messages and chained causes may contain sensitive external information;
callers must not treat them as safe operator-facing diagnostics.  No exit
status, presentation policy, or integration dependency belongs in this module.
"""


class ApplicationError(Exception):
    """Indicate that required application execution could not complete."""


class ConfigurationError(ApplicationError):
    """Indicate that required configuration is missing or invalid."""
