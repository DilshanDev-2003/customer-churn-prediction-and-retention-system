"""Logging setup.

Call `configure_logging` once, at the start of each entry point (API, pipelines, scripts).
It does not read the settings itself. The caller passes the values in.
That keeps this module simple to test.
"""

import json
import logging
import sys
from datetime import UTC, datetime
from typing import Any

from churn_retention.exceptions import ConfigError

PLAIN_FORMAT = "[%(asctime)s] [%(levelname)s] [%(name)s]: %(message)s"

# A mark we put on our own handler. With it we can remove only our handler
# and never touch handlers that other code added.
_OWN_HANDLER_MARK = "_churn_retention_handler"

# Names of the normal LogRecord fields. Any other name on a record came from `extra=...`.
# We read the names from a real record, because new Python versions add fields
# (Python 3.12 added "taskName"). Formatters add "message" and "asctime" later.
_SAMPLE_RECORD = logging.LogRecord("", 0, "", 0, "", (), None)
_STANDARD_RECORD_FIELDS = frozenset(vars(_SAMPLE_RECORD)) | {"message", "asctime", "taskName"}


class JSONFormatter(logging.Formatter):
    """Write every log record as one line of JSON."""

    def format(self, record: logging.LogRecord) -> str:
        data: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        # Fields added with `extra={...}`. They cannot replace the four fields above.
        for key, value in vars(record).items():
            if key in _STANDARD_RECORD_FIELDS or key.startswith("_") or key in data:
                continue
            data[key] = value

        if record.exc_info:
            data["exception"] = self.formatException(record.exc_info)
        elif record.exc_text:
            data["exception"] = record.exc_text

        # default=str: a log line must never crash on a value that JSON cannot write
        # (a Path, a datetime, an exception, ...).
        return json.dumps(data, default=str)


def reset_logging() -> None:
    """Remove the handler that `configure_logging` added. Handlers from other code stay."""
    root = logging.getLogger()
    for handler in list(root.handlers):
        if getattr(handler, _OWN_HANDLER_MARK, False):
            root.removeHandler(handler)
            handler.close()


def configure_logging(level: str = "INFO", json_format: bool = False) -> None:
    """Send all logs to stdout. It is safe to call this many times."""
    levels = logging.getLevelNamesMapping()  # a fixed list of allowed names (Python 3.11+)
    numeric_level = levels.get(level.upper())
    if numeric_level is None:
        raise ConfigError(
            f"Invalid log level: {level!r}",
            details={"allowed": sorted(levels)},
        )

    reset_logging()  # remove our old handler first, so we never have two

    root = logging.getLogger()
    root.setLevel(numeric_level)

    handler = logging.StreamHandler(sys.stdout)
    setattr(handler, _OWN_HANDLER_MARK, True)
    handler.setFormatter(JSONFormatter() if json_format else logging.Formatter(PLAIN_FORMAT))
    root.addHandler(handler)
