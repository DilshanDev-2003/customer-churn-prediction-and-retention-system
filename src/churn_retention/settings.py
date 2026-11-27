"""Settings: read the environment and the YAML files, check them, return one object.

Two sources, two jobs:
- Environment variables (and an optional .env file) say WHERE the program runs.
- YAML files in configs/ say WHAT the system does.

Everything is checked once, at startup. If something is wrong, ConfigError lists
every problem, so you can fix them all in one go.

Note: `settings.env` is now called `settings.runtime`.
"""

from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any, Literal, Self

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict

from churn_retention.exceptions import ConfigError

# settings.py -> churn_retention/ -> src/ -> project root.
# In Docker or after a normal install this path is wrong. There, set CHURN_CONFIG_DIR.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_DIR = PROJECT_ROOT / "configs"
CONFIG_FILES = ("base.yaml", "features.yaml", "business.yaml")

# Small reusable types. Each rule is written once.
SemVer = Annotated[str, StringConstraints(pattern=r"^\d+\.\d+\.\d+$")]
ColumnName = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$")]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


# ---------------------------------------------------------------------------
# Environment settings: WHERE the program runs
# ---------------------------------------------------------------------------


class EnvSettings(BaseSettings):
    """Values from CHURN_* environment variables and the optional .env file."""

    model_config = SettingsConfigDict(
        env_prefix="CHURN_",
        env_file=PROJECT_ROOT / ".env",  # full path: works from any folder
        env_file_encoding="utf-8",
        # "ignore", not "forbid". The environment is shared with other tools,
        # so it often holds variables that are not ours.
        # A typo like CHURN_LOG_LEVL is ignored too, so log the final values at startup.
        extra="ignore",
        frozen=True,
    )

    env: Literal["dev", "test", "prod"] = "dev"
    log_level: LogLevel = "INFO"
    log_json: bool = False
    config_dir: Path = DEFAULT_CONFIG_DIR

    @field_validator("log_level", mode="before")
    @classmethod
    def uppercase_log_level(cls, value: object) -> object:
        """Accept 'debug' as well as 'DEBUG'."""
        return value.upper() if isinstance(value, str) else value

    @field_validator("config_dir")
    @classmethod
    def anchor_config_dir(cls, value: Path) -> Path:
        """A relative path is read from the project root, not from the current folder."""
        return value if value.is_absolute() else PROJECT_ROOT / value


# ---------------------------------------------------------------------------
# YAML models: WHAT the system does
# ---------------------------------------------------------------------------


class StrictModel(BaseModel):
    """Base for the YAML models. Unknown keys are errors. Nothing can change after loading."""

    model_config = ConfigDict(extra="forbid", frozen=True)


# --- configs/base.yaml ------------------------------------------------------


class DataConfig(StrictModel):
    raw_file: Path

    @field_validator("raw_file")
    @classmethod
    def anchor_raw_file(cls, value: Path) -> Path:
        """A relative path is read from the project root."""
        return value if value.is_absolute() else PROJECT_ROOT / value


class IngestionConfig(StrictModel):
    min_rows: int = Field(gt=0)
    churn_rate_min: float = Field(gt=0, lt=1)
    churn_rate_max: float = Field(gt=0, lt=1)

    @model_validator(mode="after")
    def min_must_be_below_max(self) -> Self:
        if self.churn_rate_min >= self.churn_rate_max:
            raise ValueError("churn_rate_min must be below churn_rate_max")
        return self


class BaseConfig(StrictModel):
    """configs/base.yaml"""

    # name in the raw file -> canonical name used everywhere else
    column_names: dict[str, ColumnName]
    data: DataConfig
    ingestion: IngestionConfig

    @field_validator("column_names")
    @classmethod
    def canonical_names_must_be_unique(cls, value: dict[str, str]) -> dict[str, str]:
        counts = Counter(value.values())
        repeated = sorted(name for name, count in counts.items() if count > 1)
        if repeated:
            raise ValueError(f"canonical names used more than once: {repeated}")
        return value


# --- configs/features.yaml --------------------------------------------------


class TargetConfig(StrictModel):
    name: ColumnName
    type: Literal["binary"]
    # Keep the quotes around Yes and No in YAML. Without quotes they become
    # True and False, and `dict[str, int]` rejects that.
    mapping: dict[str, int]

    @field_validator("mapping")
    @classmethod
    def mapping_must_be_zero_and_one(cls, value: dict[str, int]) -> dict[str, int]:
        if sorted(value.values()) != [0, 1]:
            raise ValueError(
                f"mapping values must be exactly one 0 and one 1, got {sorted(value.values())}"
            )
        return value


class AuditOnlyColumn(StrictModel):
    """A column that is NOT a model input, but is kept to check fairness."""

    name: ColumnName
    reason: str = Field(min_length=10)


class DroppedColumn(StrictModel):
    """A column we drop on purpose. A reason is required."""

    name: ColumnName
    category: Literal["constant", "location", "leakage", "suspect", "target_copy"]
    reason: str = Field(min_length=10)
    flip_trigger: str | None = None

    @model_validator(mode="after")
    def suspect_needs_flip_trigger(self) -> Self:
        if self.category == "suspect" and not self.flip_trigger:
            raise ValueError(f"column '{self.name}' is 'suspect', so it needs a flip_trigger")
        return self


class FeaturesConfig(StrictModel):
    """configs/features.yaml"""

    schema_version: SemVer  # the only place where the schema version is written
    dataset: str
    target: TargetConfig
    identifier: tuple[ColumnName, ...] = ()
    numerical_features: tuple[ColumnName, ...] = ()
    categorical_features: tuple[ColumnName, ...] = ()
    audit_only: tuple[AuditOnlyColumn, ...] = ()
    dropped_columns: tuple[DroppedColumn, ...] = ()
    # Not a role. Evaluation metrics are split by these columns.
    # They may be model inputs (for example partner).
    audit_slices: tuple[ColumnName, ...] = ()

    def role_groups(self) -> dict[str, tuple[str, ...]]:
        """Column names grouped by role. Every column must be in exactly one group."""
        return {
            "target": (self.target.name,),
            "identifier": self.identifier,
            "numerical_features": self.numerical_features,
            "categorical_features": self.categorical_features,
            "audit_only": tuple(column.name for column in self.audit_only),
            "dropped_columns": tuple(column.name for column in self.dropped_columns),
        }


# --- configs/business.yaml --------------------------------------------------


class CustomerValueConfig(StrictModel):
    gross_margin: float = Field(gt=0, le=1)
    horizon_months: int = Field(gt=0)


class OfferConfig(StrictModel):
    discount_pct: float = Field(ge=0, lt=1)
    discount_months: int = Field(gt=0)
    contact_cost: float = Field(ge=0)
    save_rate: float = Field(gt=0, le=1)
    save_rate_scenarios: tuple[Annotated[float, Field(gt=0, le=1)], ...] = ()


class CapacityConfig(StrictModel):
    max_contact_fraction: float = Field(gt=0, le=1)


class RiskTiersConfig(StrictModel):
    high: float = Field(gt=0, lt=1)
    medium: float = Field(gt=0, lt=1)

    @model_validator(mode="after")
    def medium_must_be_below_high(self) -> Self:
        if self.medium >= self.high:
            raise ValueError(
                "risk tiers must satisfy 0 < medium < high < 1, "
                f"got medium={self.medium}, high={self.high}"
            )
        return self


class BusinessConfig(StrictModel):
    """configs/business.yaml"""

    customer_value: CustomerValueConfig
    offer: OfferConfig
    capacity: CapacityConfig
    risk_tiers: RiskTiersConfig


# ---------------------------------------------------------------------------
# All settings together
# ---------------------------------------------------------------------------


class Settings(StrictModel):
    """Everything the program needs. Build it with load_settings() or get_settings()."""

    runtime: EnvSettings  # was called `env` before
    base: BaseConfig
    features: FeaturesConfig
    business: BusinessConfig

    @model_validator(mode="after")
    def features_must_match_base_columns(self) -> Self:
        """Every column in base.yaml has exactly one role in features.yaml.

        This check lives here because Settings is the only object that sees both files.
        All problems are reported together.
        """
        canonical = set(self.base.column_names.values())

        # How many times each column name appears across all role groups.
        placed = Counter(name for names in self.features.role_groups().values() for name in names)

        unassigned = sorted(canonical - set(placed))
        unknown = sorted(set(placed) - canonical)
        repeated = sorted(name for name, count in placed.items() if count > 1)

        allowed_slices = {column.name for column in self.features.audit_only}
        allowed_slices |= set(self.features.categorical_features)
        bad_slices = sorted(set(self.features.audit_slices) - allowed_slices)

        problems: list[str] = []
        if unassigned:
            problems.append(f"columns with no role: {unassigned}")
        if unknown:
            problems.append(f"columns in features.yaml that are not in base.yaml: {unknown}")
        if repeated:
            problems.append(f"columns listed more than once, or in more than one role: {repeated}")
        if bad_slices:
            problems.append(
                f"audit_slices must be audit_only or categorical columns, got: {bad_slices}"
            )
        if problems:
            raise ValueError("; ".join(problems))
        return self


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------


def _describe_errors(error: ValidationError) -> list[dict[str, str]]:
    """Turn a Pydantic error into a simple list: where, what, and which kind."""
    return [
        {
            "location": ".".join(str(part) for part in item["loc"]) or "(top level)",
            "message": item["msg"],
            "type": item["type"],
        }
        for item in error.errors(include_url=False, include_context=False, include_input=False)
    ]


def _config_error(title: str, error: ValidationError) -> ConfigError:
    """Build a ConfigError that shows one line per problem."""
    problems = _describe_errors(error)
    lines = "\n".join(f"  {problem['location']}: {problem['message']}" for problem in problems)
    return ConfigError(f"{title}:\n{lines}", details={"errors": problems})


def _read_yaml(path: Path) -> dict[str, Any]:
    """Read one YAML file. The top level must be a mapping (key: value)."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as error:
        raise ConfigError(
            f"Cannot read {path.name}: {error}", details={"file": str(path)}
        ) from error
    except yaml.YAMLError as error:
        raise ConfigError(
            f"Cannot parse {path.name}: {error}", details={"file": str(path)}
        ) from error

    if data is None:  # an empty file: validation will then report the missing fields
        return {}
    if not isinstance(data, dict):
        raise ConfigError(
            f"{path.name} must contain a mapping (key: value) at the top level",
            details={"file": str(path)},
        )
    return data


def load_settings(config_dir: Path | None = None) -> Settings:
    """Read the environment and the YAML files, check everything, return Settings.

    This function has no cache. In normal code, use `get_settings()`.
    `config_dir` is mainly for tests. If it is None, the folder from the environment is used.
    """
    try:
        runtime = EnvSettings()
    except ValidationError as error:
        raise _config_error("Invalid environment settings", error) from error

    directory = config_dir if config_dir is not None else runtime.config_dir

    missing = [name for name in CONFIG_FILES if not (directory / name).is_file()]
    if missing:
        raise ConfigError(
            f"Missing config files in {directory}: {missing}",
            details={"directory": str(directory), "missing": missing},
        )

    raw = {name.removesuffix(".yaml"): _read_yaml(directory / name) for name in CONFIG_FILES}

    try:
        # model_validate, not Settings(**raw): mypy cannot check `**dict` against typed fields.
        return Settings.model_validate({"runtime": runtime, **raw})
    except ValidationError as error:
        raise _config_error("Invalid configuration", error) from error


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Settings for the whole program. Loaded once, then cached."""
    return load_settings()
