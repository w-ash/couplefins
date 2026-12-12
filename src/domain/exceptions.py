class DomainError(Exception):
    pass


class NotFoundError(DomainError):
    pass


class ValidationError(DomainError):
    pass


class DuplicateError(DomainError):
    pass


class PeriodFinalizedError(DomainError):
    pass


class AuthenticationError(DomainError):
    pass


class ForbiddenError(DomainError):
    pass


class IncorrectPasswordError(DomainError):
    """A signed-in person's own password did not match. Not a 401: the session stays."""


class InvariantViolationError(DomainError):
    pass


class ChatUnavailableError(DomainError):
    pass


class ToolExecutionError(DomainError):
    pass


class MaxRoundsExceededError(DomainError):
    pass


class ResponseTruncatedError(DomainError):
    pass


class ActionExpiredError(DomainError):
    pass


class RateLimitExceededError(DomainError):
    pass


class TrackerClosedError(DomainError):
    pass


class TrackerOpenError(DomainError):
    pass


class LoopError(DomainError):
    pass
