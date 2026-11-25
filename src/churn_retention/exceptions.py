"""Project errors.

Rules:
- This file imports nothing from the project. It is the lowest layer.
- An error carries a meaning (`code`) and extra facts (`details`).
  It never carries an HTTP status. The API layer maps each code to a status.
"""

from typing import Any, ClassVar


class ChurnError(Exception):
    """Base class for all project errors."""

    code: ClassVar[str] = "churn_error"

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        # A new dict for every error. A default of `{}` in the signature would be shared.
        self.details: dict[str, Any] = details if details is not None else {}


class ConfigError(ChurnError):
    """The configuration is missing or wrong."""

    code = "config_error"


class DataValidationError(ChurnError):
    """The input data breaks the data contract."""

    code = "data_validation_error"


class ModelNotFoundError(ChurnError):
    """No model artifact was found."""

    code = "model_not_found"


class SchemaMismatchError(ChurnError):
    """The model schema version does not match the feature schema version."""

    code = "schema_mismatch"
