from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from os import environ
from os import name as os_name
from pathlib import Path
from types import MappingProxyType
from typing import cast
from unittest.mock import patch

import pytest

from personal_finance.commodities.feature import (
    AcceptedGoldSilverRatio,
    GoldSilverRatioFeature,
    RejectedGoldSilverRatio,
)
from personal_finance.commodities.freshness import (
    QuoteFreshnessIssue,
    QuoteFreshnessPolicy,
)
from personal_finance.commodities.models import CommodityPrice, CommoditySymbol
from personal_finance.commodities.service import GoldSilverRatioService
from personal_finance.settings import (
    GoldSilverRatioSettings,
    PersonalFinanceConfigurationError,
    load_personal_finance_settings,
)

ENABLED = "FINANCE_GOLD_SILVER_RATIO_ENABLED"
TIMEOUT = "FINANCE_GOLD_API_TIMEOUT_SECONDS"
AGE = "FINANCE_GOLD_SILVER_MAX_QUOTE_AGE_SECONDS"
SKEW = "FINANCE_GOLD_SILVER_MAX_TIMESTAMP_SKEW_SECONDS"
FUTURE = "FINANCE_GOLD_SILVER_MAX_FUTURE_TOLERANCE_SECONDS"


@pytest.fixture
def finance_env() -> dict[str, str]:
    return {
        "BOT_TOKEN": "synthetic-finance-token",
        "PERSONAL_FINANCE_CHAT_ID": "-100000001",
        AGE: "60",
        SKEW: "0",
        FUTURE: "0",
    }


def test_default_feature_and_timeout_need_no_ai_news_settings(
    finance_env: dict[str, str],
) -> None:
    settings = load_personal_finance_settings(finance_env)

    assert settings.bot_token == finance_env["BOT_TOKEN"]
    assert settings.chat_id == finance_env["PERSONAL_FINANCE_CHAT_ID"]
    assert settings.gold_silver_ratio == GoldSilverRatioSettings(
        True,
        10.0,
        QuoteFreshnessPolicy(timedelta(seconds=60), timedelta(), timedelta()),
    )


def test_explicit_mapping_takes_precedence_and_is_not_mutated(
    finance_env: dict[str, str],
) -> None:
    original_process = dict(environ)
    finance_env.update(
        {ENABLED: " TrUe ", TIMEOUT: " 2.5 ", SKEW: " 07 ", FUTURE: "+3"}
    )
    original_mapping = finance_env.copy()
    with patch(
        "personal_finance.settings.process_environ",
        {
            "BOT_TOKEN": "different-synthetic-token",
            "PERSONAL_FINANCE_CHAT_ID": "unused",
        },
    ):
        settings = load_personal_finance_settings(MappingProxyType(finance_env))

    assert finance_env == original_mapping
    if dict(environ) != original_process:
        pytest.fail("Explicit settings loading changed the process environment.")
    assert settings.bot_token == original_mapping["BOT_TOKEN"]
    assert settings.chat_id == original_mapping["PERSONAL_FINANCE_CHAT_ID"]
    assert settings.gold_silver_ratio == GoldSilverRatioSettings(
        True,
        2.5,
        QuoteFreshnessPolicy(
            timedelta(seconds=60), timedelta(seconds=7), timedelta(seconds=3)
        ),
    )


def test_default_reads_process_mapping_but_empty_mapping_does_not(
    finance_env: dict[str, str],
) -> None:
    before = finance_env.copy()
    with patch("personal_finance.settings.process_environ", finance_env):
        first = load_personal_finance_settings()
        second = load_personal_finance_settings()
        with pytest.raises(PersonalFinanceConfigurationError, match="BOT_TOKEN"):
            load_personal_finance_settings({})

    assert finance_env == before
    assert first == second
    assert first is not second
    assert first.gold_silver_ratio is not second.gold_silver_ratio
    assert first.gold_silver_ratio.freshness_policy is not (
        second.gold_silver_ratio.freshness_policy
    )


def test_settings_are_immutable_and_sensitive_fields_are_hidden(
    finance_env: dict[str, str],
) -> None:
    settings = load_personal_finance_settings(finance_env)

    assert settings.bot_token not in repr(settings)
    assert settings.chat_id not in repr(settings)
    with pytest.raises(FrozenInstanceError):
        settings.chat_id = "different-chat"  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        settings.gold_silver_ratio.enabled = False  # type: ignore[misc]


def test_history_path_defaults_outside_the_git_checkout(
    finance_env: dict[str, str],
) -> None:
    settings = load_personal_finance_settings(finance_env)
    repository_root = Path(__file__).resolve().parents[2]

    assert settings.market_history_database_path.is_absolute()
    assert repository_root not in settings.market_history_database_path.parents
    assert settings.market_history_database_path.name == "market_history.db"
    assert str(settings.market_history_database_path) not in repr(settings)


def test_history_path_can_be_explicitly_externalized(
    finance_env: dict[str, str], tmp_path: Path
) -> None:
    configured = tmp_path / "finance-data" / "market_history.db"
    finance_env["FINANCE_MARKET_HISTORY_PATH"] = str(configured)

    settings = load_personal_finance_settings(finance_env)

    assert settings.market_history_database_path == configured.resolve()


@pytest.mark.skipif(os_name != "posix", reason="POSIX symlink creation is required")
def test_history_path_cannot_hide_a_database_symlink(
    finance_env: dict[str, str], tmp_path: Path
) -> None:
    configured = tmp_path / "history.db"
    configured.symlink_to(tmp_path / "missing-target.db")
    finance_env["FINANCE_MARKET_HISTORY_PATH"] = str(configured)
    with pytest.raises(
        PersonalFinanceConfigurationError, match="must not be a symlink"
    ):
        load_personal_finance_settings(finance_env)


@pytest.mark.parametrize(
    "configured_path",
    ["relative/history.db", str(Path(__file__).resolve().parents[2] / "history.db")],
)
def test_history_path_must_be_absolute_and_outside_checkout(
    finance_env: dict[str, str], configured_path: str
) -> None:
    finance_env["FINANCE_MARKET_HISTORY_PATH"] = configured_path
    with pytest.raises(
        PersonalFinanceConfigurationError, match="FINANCE_MARKET_HISTORY_PATH"
    ):
        load_personal_finance_settings(finance_env)


@pytest.mark.parametrize("name", ["BOT_TOKEN", "PERSONAL_FINANCE_CHAT_ID"])
@pytest.mark.parametrize("value", [None, "", " \t"])
def test_rejects_missing_or_blank_telegram_setting(
    finance_env: dict[str, str], name: str, value: str | None
) -> None:
    if value is None:
        del finance_env[name]
    else:
        finance_env[name] = value
    with pytest.raises(PersonalFinanceConfigurationError, match=name):
        load_personal_finance_settings(finance_env)


def test_never_falls_back_to_ai_news_chat(finance_env: dict[str, str]) -> None:
    finance_env["CHAT_ID"] = finance_env.pop("PERSONAL_FINANCE_CHAT_ID")
    with pytest.raises(
        PersonalFinanceConfigurationError, match="PERSONAL_FINANCE_CHAT_ID"
    ):
        load_personal_finance_settings(finance_env)


def test_trims_finance_values_and_leaves_ai_news_configuration_unvalidated(
    finance_env: dict[str, str],
) -> None:
    finance_env.update(
        BOT_TOKEN="  synthetic-finance-token ",
        PERSONAL_FINANCE_CHAT_ID="  -00100000001  ",
        CHAT_ID=" -100000002 ",
        AI_PROVIDER="invalid-ignored-provider",
        EMAIL_ENABLED="true",
        EMAIL_SMTP_PORT="invalid-ignored-port",
    )

    settings = load_personal_finance_settings(finance_env)

    assert settings.chat_id == "-00100000001"
    assert settings.bot_token == "synthetic-finance-token"


@pytest.mark.parametrize(
    ("finance_chat", "news_chat"),
    [
        ("-100000001", "-100000001"),
        (" -00100000001 ", "-100000001"),
        ("+00012", "12"),
        ("-000", "+0"),
        ("@SyntheticGroup", "syntheticgroup"),
        (" @SyntheticGroup ", "@SYNTHETICGROUP"),
    ],
    ids=[
        "identical",
        "negative-padding",
        "positive-sign",
        "signed-zero",
        "username",
        "case",
    ],
)
def test_detects_equivalent_destinations_without_exposing_values(
    finance_env: dict[str, str], finance_chat: str, news_chat: str
) -> None:
    finance_env.update(PERSONAL_FINANCE_CHAT_ID=finance_chat, CHAT_ID=news_chat)
    with pytest.raises(PersonalFinanceConfigurationError) as caught:
        load_personal_finance_settings(finance_env)

    message = str(caught.value)
    assert (
        message
        == "PERSONAL_FINANCE_CHAT_ID must identify a destination different from CHAT_ID."
    )
    assert finance_env["BOT_TOKEN"] not in message


@pytest.mark.parametrize("value", ["false", " FaLsE "])
def test_disabled_feature_ignores_unused_freshness_values(
    finance_env: dict[str, str], value: str
) -> None:
    del finance_env[AGE]
    finance_env.update({ENABLED: value, SKEW: "malformed", FUTURE: "-1"})

    settings = load_personal_finance_settings(finance_env)

    assert settings.gold_silver_ratio == GoldSilverRatioSettings(False, 10.0, None)


@pytest.mark.parametrize("value", ["", " \t", "yes", "0", "unexpected-private-value"])
def test_invalid_enablement_reports_only_the_variable_and_constraint(
    finance_env: dict[str, str], value: str
) -> None:
    finance_env[ENABLED] = value
    with pytest.raises(PersonalFinanceConfigurationError) as caught:
        load_personal_finance_settings(finance_env)

    assert str(caught.value) == f"{ENABLED} must be true or false."


@pytest.mark.parametrize("enabled", [True, False])
def test_rejects_contradictory_feature_settings(enabled: bool) -> None:
    policy = QuoteFreshnessPolicy(timedelta(seconds=1), timedelta(), timedelta())
    with pytest.raises(PersonalFinanceConfigurationError, match=ENABLED):
        GoldSilverRatioSettings(enabled, 10.0, None if enabled else policy)


def test_rejects_non_boolean_enablement_in_model() -> None:
    with pytest.raises(PersonalFinanceConfigurationError, match=ENABLED):
        GoldSilverRatioSettings(cast(bool, "true"), 10.0, None)


@pytest.mark.parametrize(("value", "expected"), [("12", 12.0), ("0.25", 0.25)])
def test_loads_explicit_timeout(
    finance_env: dict[str, str], value: str, expected: float
) -> None:
    finance_env[TIMEOUT] = value
    assert (
        load_personal_finance_settings(
            finance_env
        ).gold_silver_ratio.api_timeout_seconds
        == expected
    )


@pytest.mark.parametrize(
    "value", ["0", "-1", "", " \t", "malformed-private-value", "NaN", "inf", "-inf"]
)
def test_invalid_timeout_rejected_even_if_feature_disabled(
    finance_env: dict[str, str], value: str
) -> None:
    finance_env.update({TIMEOUT: value, ENABLED: "false"})
    with pytest.raises(PersonalFinanceConfigurationError, match=TIMEOUT) as caught:
        load_personal_finance_settings(finance_env)

    assert "malformed-private-value" not in str(caught.value)
    assert caught.value.__cause__ is None


@pytest.mark.parametrize(
    "value", [True, "bad", 10**400], ids=["bool", "string", "overflow"]
)
def test_rejects_invalid_timeout_in_model(value: object) -> None:
    with pytest.raises(PersonalFinanceConfigurationError, match=TIMEOUT):
        GoldSilverRatioSettings(False, cast(float, value), None)


@pytest.mark.parametrize("name", [AGE, SKEW, FUTURE])
def test_enabled_feature_requires_each_threshold(
    finance_env: dict[str, str], name: str
) -> None:
    del finance_env[name]
    with pytest.raises(PersonalFinanceConfigurationError, match=name):
        load_personal_finance_settings(finance_env)


@pytest.mark.parametrize(
    ("name", "value", "reason"),
    [
        (AGE, "0", "strictly positive"),
        (AGE, "-1", "strictly positive"),
        (SKEW, "-1", "non-negative"),
        (FUTURE, "-1", "non-negative"),
        (AGE, "1.5", "whole seconds"),
        (SKEW, "1e2", "whole seconds"),
        (FUTURE, "malformed-private-value", "whole seconds"),
        (AGE, "", "nonblank"),
        (SKEW, " \t", "nonblank"),
        (AGE, "NaN", "whole seconds"),
        (SKEW, "Infinity", "whole seconds"),
        (FUTURE, "-inf", "whole seconds"),
        (FUTURE, "86400000000000", "supported duration range"),
        (AGE, "9" * 4500, "supported duration range"),
    ],
    ids=[
        "zero-age",
        "negative-age",
        "negative-skew",
        "negative-future",
        "fractional",
        "exponent",
        "malformed",
        "empty",
        "blank",
        "nan",
        "infinity",
        "negative-infinity",
        "duration-overflow",
        "overlong-integer",
    ],
)
def test_rejects_invalid_thresholds_without_exposing_raw_values(
    finance_env: dict[str, str], name: str, value: str, reason: str
) -> None:
    finance_env[name] = value
    with pytest.raises(
        PersonalFinanceConfigurationError, match=f"{name}.*{reason}"
    ) as caught:
        load_personal_finance_settings(finance_env)

    assert "malformed-private-value" not in str(caught.value)


class InMemoryProvider:
    def __init__(self, quote_time: datetime) -> None:
        self._quote_time = quote_time

    def get_price(self, symbol: CommoditySymbol) -> CommodityPrice:
        return CommodityPrice(
            symbol, Decimal("1"), "USD", "troy ounce", self._quote_time, "Test provider"
        )


@pytest.mark.parametrize(("limit", "accepted"), [("60", True), ("59", False)])
def test_loaded_policy_drives_offline_feature_outcome(
    finance_env: dict[str, str], limit: str, accepted: bool
) -> None:
    finance_env[AGE] = limit
    policy = load_personal_finance_settings(
        finance_env
    ).gold_silver_ratio.freshness_policy
    assert policy is not None
    now = datetime(2026, 12, 4, tzinfo=UTC)
    provider = InMemoryProvider(now - timedelta(seconds=60))
    feature = GoldSilverRatioFeature(
        GoldSilverRatioService(provider, clock=lambda: now), policy
    )

    result = feature.evaluate()

    if accepted:
        assert isinstance(result, AcceptedGoldSilverRatio)
    else:
        assert isinstance(result, RejectedGoldSilverRatio)
        assert result.assessment.issues == (
            QuoteFreshnessIssue.GOLD_QUOTE_STALE,
            QuoteFreshnessIssue.SILVER_QUOTE_STALE,
        )
