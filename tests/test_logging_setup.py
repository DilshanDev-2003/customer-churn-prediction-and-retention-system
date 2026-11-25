import json
import logging
from pathlib import Path
from typing import Any

import pytest

from churn_retention.exceptions import ConfigError
from churn_retention.logging_setup import configure_logging


def read_last_json_line(capsys: pytest.CaptureFixture[str]) -> dict[str, Any]:
    """Obtain the last written line to stdout, parsed as JSON."""
    lines = [line for line in capsys.readouterr().out.splitlines() if line.strip()]
    assert lines, "nothing was logged to stdout"
    return json.loads(lines[-1])


def test_calling_configure_logging_twice_adds_only_one_handler():
    root = logging.getLogger()
    handlers_before = len(root.handlers)

    configure_logging(level="INFO")
    handlers_after_first_call = len(root.handlers)

    configure_logging(level="INFO")
    handlers_after_second_call = len(root.handlers)

    assert handlers_after_first_call == handlers_before + 1
    assert handlers_after_second_call == handlers_after_first_call


def test_handlers_added_by_other_code_are_kept():
    root = logging.getLogger()
    other_handler = logging.NullHandler()

    root.addHandler(other_handler)

    try:
        configure_logging(level="INFO")
        assert other_handler in root.handlers
    finally:
        root.removeHandler(other_handler)


def test_json_output_is_parseable(capsys):
    configure_logging(level="INFO", json_format=True)

    logging.getLogger("json_test").info("Test JSON message")

    log_data = read_last_json_line(capsys)

    assert log_data["message"] == "Test JSON message"
    assert log_data["level"] == "INFO"
    assert log_data["logger"] == "json_test"
    assert log_data["timestamp"].endswith("+00:00")


def test_info_level_hides_debug_messages(capsys):
    configure_logging(level="INFO", json_format=True)

    logger = logging.getLogger("level_test")

    logger.debug("hidden message")
    logger.info("visible message")

    output = capsys.readouterr().out

    assert "hidden message" not in output
    assert "visible message" in output


def test_level_name_is_not_case_sensitive():
    configure_logging(level="debug")
    assert logging.getLogger().level == logging.DEBUG


def test_extra_fields_are_included(capsys):
    configure_logging(level="INFO", json_format=True)

    logging.getLogger("extra_test").info(
        "User action", extra={"customer_id": "c-123", "action": "login"}
    )

    log_data = read_last_json_line(capsys)
    assert log_data["customer_id"] == "c-123"
    assert log_data["action"] == "login"


def test_extra_fields_cannot_replace_core_fields(capsys):
    configure_logging(level="INFO", json_format=True)

    logging.getLogger("core_test").info("hello", extra={"level": "FAKE", "logger": "fake"})

    log_data = read_last_json_line(capsys)
    assert log_data["level"] == "INFO"
    assert log_data["logger"] == "core_test"


def test_values_that_json_cannot_write_do_not_crash_the_logger(capsys):
    configure_logging(level="INFO", json_format=True)

    logging.getLogger("path_test").info("saved", extra={"folder": Path("data")})

    log_data = read_last_json_line(capsys)

    assert log_data["folder"] == "data"


def test_task_name_is_not_in_the_output(capsys):
    configure_logging(level="INFO", json_format=True)

    logging.getLogger("task_test").info("hello")

    assert "taskName" not in read_last_json_line(capsys)


def test_exception_is_included_as_text(capsys):
    configure_logging(level="INFO", json_format=True)

    logger = logging.getLogger("exception_test")

    try:
        raise ValueError("Simulated failure")
    except ValueError:
        logger.exception("Something failed")

    log_data = read_last_json_line(capsys)

    assert "ValueError: Simulated failure" in log_data["exception"]


def test_plain_format_is_readable_text(capsys):
    configure_logging(level="INFO", json_format=False)

    logging.getLogger("plain_test").info("plain message")

    output = capsys.readouterr().out

    assert "[INFO]" in output
    assert "[plain_test]" in output
    assert "plain message" in output


def test_invalid_level_raises_config_error():
    with pytest.raises(ConfigError, match="Invalid log level"):
        configure_logging(level="INVALID_LEVEL")


def test_invalid_level_error_lists_the_allowed_levels():
    with pytest.raises(ConfigError) as exc_info:
        configure_logging(level="LOUD")

    assert "INFO" in exc_info.value.details["allowed"]
