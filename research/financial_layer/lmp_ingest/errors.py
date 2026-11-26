"""Structured errors. Messages never contain the API key (see auth.redact)."""


class PJMError(Exception):
    """Base class. `details` is a small, JSON-serialisable dict for manifests and logs."""

    def __init__(self, message: str, **details):
        super().__init__(message)
        self.details = details

    def to_dict(self) -> dict:
        return {"error": type(self).__name__, "message": str(self), **self.details}


class MissingAPIKeyError(PJMError):
    pass


class AuthError(PJMError):
    """401/403: key missing, wrong, expired or not subscribed to the product."""


class RequestError(PJMError):
    """Non-retryable 4xx (bad filter, unsupported parameter, ...)."""


class RetryExhaustedError(PJMError):
    """429/5xx/network errors persisted after all retries."""


class MalformedResponseError(PJMError):
    """Body is not JSON or lacks the expected structure."""


class PaginationError(PJMError):
    """Base for pagination integrity failures."""


class InconsistentTotalError(PaginationError):
    pass


class RepeatedPageError(PaginationError):
    pass


class IncompleteRetrievalError(PaginationError):
    pass


class ArchiveLimitationError(PJMError):
    """The archive rejected the query pattern (e.g. a filter is not supported on archived data)."""


class StorageConflictError(PJMError):
    """Refused to overwrite a validated file whose content would change."""
