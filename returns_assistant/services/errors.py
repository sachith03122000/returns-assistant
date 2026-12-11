"""Typed errors raised by the mock back-end services.

The dialogue manager catches these and turns them into honest messages: it never
reports success unless a service call actually returned a record.
"""


class ServiceError(Exception):
    """Base class for all mock service failures."""

    code = "service_error"


class NotFound(ServiceError):
    code = "not_found"


class ServiceUnavailable(ServiceError):
    code = "service_unavailable"


class ValidationFailed(ServiceError):
    code = "validation_failed"


class Conflict(ServiceError):
    code = "conflict"
