from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from churn_retention.exceptions import ConfigError
from churn_retention.settings import PROJECT_ROOT, EnvSettings, get_settings, load_settings

BASE = "base.yaml"
FEATURES = "features.yaml"
BUSINESS = "business.yaml"


def load_and_expect_error(config_dir: Path) -> ConfigError:
    """Load the settings and return the ConfigError that must happen."""
    with pytest.raises(ConfigError) as exc_info:
        load_settings(config_dir)
    return exc_info.value


def locations(error: ConfigError) -> list[str]:
    """The 'where' of every probem, like 'business.offer.save_rate'."""
    return [problem["location"] for problem in error.details["errors"]]


# ---------------------
# The real config files
# ---------------------


def test_real_configs_load_and_every_column_has_exactly_one_role(repo_config_dir):
    settings = load_settings(repo_config_dir)

    placed = [name for names in settings.features.role_groups().values() for name in names]

    assert sorted(placed) == sorted(settings.base.column_names.values())


def test_lists_in_settings_are_tuples(repo_config_dir):
    settings = load_settings(repo_config_dir)

    assert isinstance(settings.features.numerical_features, tuple)
    assert isinstance(settings.features.dropped_columns, tuple)
    assert isinstance(settings.business.offer.save_rate_scenarios, tuple)


def test_settings_cannot_be_changed_after_loading(repo_config_dir):
    settings = load_settings(repo_config_dir)

    with pytest.raises(ValidationError):
        settings.business.offer.save_rate = 0.9


# ----------------------------------
# Problems with the files themselves
# ----------------------------------


def test_missing_file_error_names_the_file(tmp_config_dir):
    (tmp_config_dir / BASE).unlink()

    error = load_and_expect_error(tmp_config_dir)

    assert "base.yaml" in str(error)
    assert error.details["missing"] == ["base.yaml"]


def test_broken_yaml_error_names_the_file(tmp_config_dir):
    (tmp_config_dir / FEATURES).write_text("target: [1, 2\n", encoding="utf-8")

    error = load_and_expect_error(tmp_config_dir)

    assert "features.yaml" in str(error)


def test_yaml_that_is_not_a_mapping_is_rejected(tmp_config_dir):
    (tmp_config_dir / BUSINESS).write_text("- a\n- b\n", encoding="utf-8")

    error = load_and_expect_error(tmp_config_dir)

    assert "must contain a mapping" in str(error)


def test_empty_yaml_file_reports_the_missing_fields(tmp_config_dir):
    (tmp_config_dir / BUSINESS).write_text("", encoding="utf-8")

    error = load_and_expect_error(tmp_config_dir)

    assert "business.customer_value" in locations(error)


def test_unknown_key_is_rejected(tmp_config_dir, edit_yaml):
    edit_yaml(tmp_config_dir / BASE, lambda data: data.update(unknown_typo_key=True))

    error = load_and_expect_error(tmp_config_dir)

    assert "base.unknown_typo_key" in locations(error)


def test_typo_in_key_gives_two_errors(tmp_config_dir, edit_yaml):
    def make_typo(data: dict[str, Any]) -> None:
        data["offer"]["discout_pct"] = data["offer"].pop("discount_pct")

    edit_yaml(tmp_config_dir / BUSINESS, make_typo)

    error = load_and_expect_error(tmp_config_dir)

    assert "business.offer.discout_pct" in locations(error)
    assert "business.offer.discount_pct" in locations(error)


def test_two_bad_fields_in_one_model_are_both_reported(tmp_config_dir, edit_yaml):
    def break_two_fields(data: dict[str, Any]) -> None:
        data["offer"]["discount_pct"] = -0.1
        data["offer"]["save_rate"] = 2

    edit_yaml(tmp_config_dir / BUSINESS, break_two_fields)

    error = load_and_expect_error(tmp_config_dir)

    assert "business.offer.discount_pct" in locations(error)
    assert "business.offer.save_rate" in locations(error)
    problems_lines = [line for line in str(error).splitlines() if line.startswith("  ")]
    assert len(problems_lines) == 2


# ---------
# base.yaml
# ---------


def test_duplicate_canonical_names_are_rejected(tmp_config_dir, edit_yaml):
    def reuse_a_name(data: dict[str, Any]) -> None:
        data["column_names"]["Count"] = "customer_id"

    edit_yaml(tmp_config_dir / BASE, reuse_a_name)

    error = load_and_expect_error(tmp_config_dir)

    assert "more than once" in str(error)
    assert "customer_id" in str(error)


def test_canonical_name_must_be_snake_case(tmp_config_dir, edit_yaml):
    def use_a_bad_name(data: dict[str, Any]) -> None:
        data["column_names"]["Count"] = "Count Value"

    edit_yaml(tmp_config_dir / BASE, use_a_bad_name)

    error = load_and_expect_error(tmp_config_dir)

    assert "base.column_names.Count" in locations(error)


# -------------
# features.yaml
# -------------


def test_column_without_a_role_is_rejected(tmp_config_dir, edit_yaml):
    edit_yaml(
        tmp_config_dir / FEATURES,
        lambda data: data["categorical_features"].remove("tech_support"),
    )

    error = load_and_expect_error(tmp_config_dir)

    assert "columns with no role" in str(error)
    assert "tech_support" in str(error)


def test_column_that_is_not_in_base_yaml_is_rejected(tmp_config_dir, edit_yaml):
    edit_yaml(
        tmp_config_dir / FEATURES,
        lambda data: data["numerical_features"].append("not_a_column"),
    )

    error = load_and_expect_error(tmp_config_dir)

    assert "not in base.yaml" in str(error)
    assert "not_a_column" in str(error)


def test_column_with_two_roles_is_rejected(tmp_config_dir, edit_yaml):
    edit_yaml(
        tmp_config_dir / FEATURES,
        lambda data: data["identifier"].append("tenure_months"),
    )

    error = load_and_expect_error(tmp_config_dir)

    assert "more than once" in str(error)
    assert "tenure_months" in str(error)


def test_audit_slice_must_be_audit_only_or_categorical(tmp_config_dir, edit_yaml):
    edit_yaml(
        tmp_config_dir / FEATURES,
        lambda data: data["audit_slices"].append("tenure_months"),
    )

    error = load_and_expect_error(tmp_config_dir)

    assert "audit_slices" in str(error)
    assert "tenure_months" in str(error)


def test_dropped_column_without_reason_is_rejected(tmp_config_dir, edit_yaml):
    def remove_reason(data: dict[str, Any]) -> None:
        del data["dropped_columns"][0]["reason"]

    edit_yaml(tmp_config_dir / FEATURES, remove_reason)

    error = load_and_expect_error(tmp_config_dir)

    assert "features.dropped_columns.0.reason" in locations(error)


def test_dropped_column_with_unknown_category_is_rejected(tmp_config_dir, edit_yaml):
    def use_a_bad_category(data: dict[str, Any]) -> None:
        data["dropped_columns"][0]["category"] = "boring"

    edit_yaml(tmp_config_dir / FEATURES, use_a_bad_category)

    error = load_and_expect_error(tmp_config_dir)

    assert "features.dropped_columns.0.category" in locations(error)


def test_suspect_column_without_flip_trigger_is_rejected(tmp_config_dir, edit_yaml):
    def remove_flip_trigger(data: dict[str, Any]) -> None:
        for column in data["dropped_columns"]:
            if column["category"] == "suspect":
                column.pop("flip_trigger", None)

    edit_yaml(tmp_config_dir / FEATURES, remove_flip_trigger)

    error = load_and_expect_error(tmp_config_dir)

    assert "flip_trigger" in str(error)


def test_target_mapping_with_unquoted_yes_no_is_rejected(tmp_config_dir, edit_yaml):
    def use_boolean_keys(data: dict[str, Any]) -> None:
        data["target"]["mapping"] = {True: 1, False: 0}

    edit_yaml(tmp_config_dir / FEATURES, use_boolean_keys)

    error = load_and_expect_error(tmp_config_dir)

    assert any(location.startswith("features.target.mapping") for location in locations(error))


def test_target_mapping_must_be_zero_and_one(tmp_config_dir, edit_yaml):
    def use_two_and_zero(data: dict[str, Any]) -> None:
        data["target"]["mapping"] = {"Yes": 2, "No": 0}

    edit_yaml(tmp_config_dir / FEATURES, use_two_and_zero)

    error = load_and_expect_error(tmp_config_dir)

    assert "mapping values" in str(error)


# -------------
# business.yaml
# -------------


def test_gross_margin_above_one_is_rejected(tmp_config_dir, edit_yaml):
    def set_margin_too_high(data: dict[str, Any]) -> None:
        data["customer_value"]["gross_margin"] = 1.5

    edit_yaml(tmp_config_dir / BUSINESS, set_margin_too_high)

    error = load_and_expect_error(tmp_config_dir)

    assert "business.customer_value.gross_margin" in locations(error)


def test_risk_tiers_must_be_ordered(tmp_config_dir, edit_yaml):
    def set_medium_above_high(data: dict[str, Any]) -> None:
        data["risk_tiers"]["medium"] = 0.8

    edit_yaml(tmp_config_dir / BUSINESS, set_medium_above_high)

    error = load_and_expect_error(tmp_config_dir)

    assert "business.risk_tiers" in locations(error)


# ------------------------------
# Environment variables and .env
# ------------------------------


def test_environment_variables_overrides_log_level(monkeypatch, repo_config_dir):
    monkeypatch.setenv("CHURN_LOG_LEVEL", "debug")

    settings = load_settings(repo_config_dir)

    assert settings.runtime.log_level == "DEBUG"


def test_invalid_environment_value_is_rejected(monkeypatch, repo_config_dir):
    monkeypatch.setenv("CHURN_ENV", "staging")

    with pytest.raises(ConfigError, match="Invalid environment settings"):
        load_settings(repo_config_dir)


def test_env_file_with_unrelated_variables_is_accepted(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("SOME_OTHER_TOOL_KEY=abc\nCHURN_LOG_LEVEL=warning\n", encoding="utf-8")

    env = EnvSettings(_env_file=env_file)

    assert env.log_level == "WARNING"


def test_default_config_dir_does_not_depend_on_the_current_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    settings = load_settings()

    assert settings.runtime.config_dir == PROJECT_ROOT / "configs"


def test_relative_config_dir_in_environment_is_read_from_the_project_root(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CHURN_CONFIG_DIR", "configs")

    settings = load_settings()

    assert settings.runtime.config_dir == PROJECT_ROOT / "configs"


# -----
# Cache
# -----


def test_get_settings_is_cached(monkeypatch, repo_config_dir):
    monkeypatch.setenv("CHURN_CONFIG_DIR", str(repo_config_dir))

    assert get_settings() is get_settings()


# -------------------------------------
# base.yaml: data and ingestion section
# -------------------------------------


def test_realtive_raw_file_is_read_from_the_project_root(tmp_config_dir, edit_yaml):
    def set_realtive_path(data: dict[str, Any]) -> None:
        data["data"]["raw_file"] = "data/raw/example.xlsx"

        edit_yaml(tmp_config_dir / BASE, set_realtive_path)

        settings = load_settings(tmp_config_dir)

        assert settings.base.data.raw_file == PROJECT_ROOT / "data" / "raw" / "example.xlsx"


def test_absolute_raw_file_is_kept(tmp_config_dir, edit_yaml, tmp_path):
    absolute_path = tmp_path / "my_data.xlsx"

    def set_absolute_path(data: dict[str, Any]) -> None:
        data["data"]["raw_file"] = str(absolute_path)

    edit_yaml(tmp_config_dir / BASE, set_absolute_path)

    settings = load_settings(tmp_config_dir)

    assert settings.base.data.raw_file == absolute_path


@pytest.mark.parametrize("section", ["data", "ingestion"])
def test_missing_section_is_rejected(section, tmp_config_dir, edit_yaml):
    def remove_section(data: dict[str, Any]) -> None:
        del data[section]

    edit_yaml(tmp_config_dir / BASE, remove_section)

    error = load_and_expect_error(tmp_config_dir)

    assert f"base.{section}" in locations(error)


@pytest.mark.parametrize("value", [0, -5])
def test_min_rows_must_be_positive(value, tmp_config_dir, edit_yaml):
    def set_min_rows(data: dict[str, Any]) -> None:
        data["ingestion"]["min_rows"] = value

    edit_yaml(tmp_config_dir / BASE, set_min_rows)

    error = load_and_expect_error(tmp_config_dir)

    assert "base.ingestion.min_rows" in locations(error)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("churn_rate_min", 0),
        ("churn_rate_min", -0.1),
        ("churn_rate_max", 1),
        ("churn_rate_max", 1.5),
    ],
)
def test_churn_rate_limit_must_be_between_zero_and_one(field, value, tmp_config_dir, edit_yaml):
    def set_limit(data: dict[str, Any]) -> None:
        data["ingestion"][field] = value

    edit_yaml(tmp_config_dir / BASE, set_limit)

    error = load_and_expect_error(tmp_config_dir)

    assert f"base.ingestion.{field}" in locations(error)


@pytest.mark.parametrize(("low", "high"), [(0.6, 0.4), (0.5, 0.5)])
def test_churn_rate_min_must_be_below_max(low, high, tmp_config_dir, edit_yaml):
    def set_limits(data: dict[str, Any]) -> None:
        data["ingestion"]["churn_rate_min"] = low
        data["ingestion"]["churn_rate_max"] = high

    edit_yaml(tmp_config_dir / BASE, set_limits)

    error = load_and_expect_error(tmp_config_dir)

    assert "base.ingestion" in locations(error)
    assert "churn_rate_min must be below churn_rate_max" in str(error)


def test_min_rows_1_is_accepted(tmp_config_dir, edit_yaml):
    def set_min_rows(data: dict[str, Any]) -> None:
        data["ingestion"]["min_rows"] = 1

    edit_yaml(tmp_config_dir / BASE, set_min_rows)

    settings = load_settings(tmp_config_dir)

    assert settings.base.ingestion.min_rows == 1
