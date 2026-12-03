"""Domain error carrying an HTTP status and a stable, machine-readable code."""


class DomainError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


class DependencyError(Exception):
    """A tool or model dependency failed. `code` is a DEPENDENCY_* or UNKNOWN_REMOTE_OUTCOME code."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message
