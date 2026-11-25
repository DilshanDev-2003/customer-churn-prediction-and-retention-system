import pytest

from churn_retention.exceptions import (
    ChurnError,
    ConfigError,
    DataValidationError,
    ModelNotFoundError,
    SchemaMismatchError,
)

SUBCLASSES = [ConfigError, DataValidationError, ModelNotFoundError, SchemaMismatchError]
ALL_ERRORS = [ChurnError, *SUBCLASSES]


@pytest.mark.parametrize("error_class", SUBCLASSES)
def test_error_inherits_from_churn_error(error_class):
    assert issubclass(error_class, ChurnError)


def test_details_default_is_not_shared_between_instances():
    first = ChurnError("first")
    second = ChurnError("second")

    first.details["key"] = "value"

    assert first.details is not second.details
    assert "key" not in second.details


def test_details_passed_in_are_kept():
    error = DataValidationError("bad row", details={"row": 7})

    assert error.details == {"row": 7}


def test_codes_are_unique_including_the_base_class():
    codes = [error_class.code for error_class in ALL_ERRORS]
    assert len(codes) == len(set(codes))


def test_str_returns_message():
    error = ConfigError("Something went wrong")

    assert str(error) == "Something went wrong"
    assert error.message == "Something went wrong"


def test_subclass_can_be_caught_as_churn_error():
    with pytest.raises(ChurnError):
        raise ModelNotFoundError("no model")
