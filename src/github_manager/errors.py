"""Domain-level errors shared by the CLI and GUI."""


class GAMError(Exception):
    """Base error for application-level failures."""


class AccountError(GAMError):
    """Account operation failed."""


class AccountNotFoundError(AccountError):
    """Requested account is not connected."""


class DuplicateAccountError(AccountError):
    """Account with this username already exists."""


class InvalidReferenceError(GAMError, ValueError):
    """Repository or username reference is malformed."""
