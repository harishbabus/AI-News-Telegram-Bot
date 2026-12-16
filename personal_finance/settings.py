"""Explicit configuration loading for Personal Finance."""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import timedelta
from math import isfinite
from os import environ as process_environ
from pathlib import Path

from personal_finance.commodities.freshness import QuoteFreshnessPolicy

_BOT_TOKEN = "BOT_TOKEN"
_FINANCE_CHAT = "PERSONAL_FINANCE_CHAT_ID"
_ENABLED = "FINANCE_GOLD_SILVER_RATIO_ENABLED"
_TIMEOUT = "FINANCE_GOLD_API_TIMEOUT_SECONDS"
_AGE = "FINANCE_GOLD_SILVER_MAX_QUOTE_AGE_SECONDS"
_SKEW = "FINANCE_GOLD_SILVER_MAX_TIMESTAMP_SKEW_SECONDS"
_FUTURE = "FINANCE_GOLD_SILVER_MAX_FUTURE_TOLERANCE_SECONDS"
_HISTORY_PATH = "FINANCE_MARKET_HISTORY_PATH"
_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
_DEFAULT_HISTORY_PATH = (
    _REPOSITORY_ROOT.parent / ".personal-finance-data" / "market_history.db"
)
_FRESHNESS_VARIABLES = {
    "max_quote_age": _AGE,
    "max_timestamp_skew": _SKEW,
    "max_future_tolerance": _FUTURE,
}
_INTEGER = re.compile(r"[+-]?[0-9]+")


class PersonalFinanceConfigurationError(ValueError):
    """A Personal Finance setting is missing, invalid, or incompatible."""


@dataclass(frozen=True, slots=True)
class GoldSilverRatioSettings:
    enabled: bool
    api_timeout_seconds: float
    freshness_policy: QuoteFreshnessPolicy | None

    def __post_init__(self) -> None:
        if not isinstance(self.enabled, bool):
            raise PersonalFinanceConfigurationError(
                f"{_ENABLED} must be true or false."
            )
        timeout = self.api_timeout_seconds
        try:
            valid_timeout = (
                not isinstance(timeout, bool) and isfinite(timeout) and timeout > 0
            )
        except (TypeError, OverflowError):
            valid_timeout = False
        if not valid_timeout:
            raise PersonalFinanceConfigurationError(
                f"{_TIMEOUT} must be finite and strictly positive."
            )
        if self.enabled and not isinstance(self.freshness_policy, QuoteFreshnessPolicy):
            raise PersonalFinanceConfigurationError(
                f"{_ENABLED}=true requires a policy configured with {_AGE}, {_SKEW}, "
                f"and {_FUTURE}."
            )
        if not self.enabled and self.freshness_policy is not None:
            raise PersonalFinanceConfigurationError(
                f"{_ENABLED}=false requires no freshness policy."
            )


@dataclass(frozen=True, slots=True)
class PersonalFinanceSettings:
    bot_token: str = field(repr=False)
    chat_id: str = field(repr=False)
    gold_silver_ratio: GoldSilverRatioSettings
    market_history_database_path: Path = field(repr=False)


def _required(environ: Mapping[str, str], name: str) -> str:
    value = environ.get(name, "").strip()
    if not value:
        raise PersonalFinanceConfigurationError(
            f"{name} must be supplied and nonblank."
        )
    return value


def _destination_key(value: str) -> tuple[str, str]:
    if _INTEGER.fullmatch(value):
        digits = value.lstrip("+-").lstrip("0") or "0"
        sign = "-" if value.startswith("-") and digits != "0" else ""
        return ("numeric", sign + digits)
    return ("text", value.removeprefix("@").casefold())


def _parse_enabled(environ: Mapping[str, str]) -> bool:
    value = environ.get(_ENABLED, "true").strip().casefold()
    if value not in {"true", "false"}:
        raise PersonalFinanceConfigurationError(f"{_ENABLED} must be true or false.")
    return value == "true"


def _parse_timeout(environ: Mapping[str, str]) -> float:
    try:
        return float(environ.get(_TIMEOUT, "10").strip())
    except ValueError:
        raise PersonalFinanceConfigurationError(
            f"{_TIMEOUT} must be a finite positive number."
        ) from None


def _parse_duration(environ: Mapping[str, str], name: str) -> timedelta:
    value = _required(environ, name)
    if not _INTEGER.fullmatch(value):
        raise PersonalFinanceConfigurationError(f"{name} must be whole seconds.")
    try:
        return timedelta(seconds=int(value))
    except (OverflowError, ValueError):
        raise PersonalFinanceConfigurationError(
            f"{name} must be within the supported duration range."
        ) from None


def _load_freshness_policy(environ: Mapping[str, str]) -> QuoteFreshnessPolicy:
    limits = {
        field: _parse_duration(environ, name)
        for field, name in _FRESHNESS_VARIABLES.items()
    }
    try:
        return QuoteFreshnessPolicy(**limits)
    except ValueError as exc:
        field, _, constraint = str(exc).partition(" ")
        raise PersonalFinanceConfigurationError(
            f"{_FRESHNESS_VARIABLES[field]} {constraint}"
        ) from exc


def _history_database_path(environ: Mapping[str, str]) -> Path:
    configured = environ.get(_HISTORY_PATH, "").strip()
    path = Path(configured).expanduser() if configured else _DEFAULT_HISTORY_PATH
    if not path.is_absolute():
        raise PersonalFinanceConfigurationError(
            f"{_HISTORY_PATH} must be an absolute path outside the repository."
        )
    if path.is_symlink():
        raise PersonalFinanceConfigurationError(
            f"{_HISTORY_PATH} must not be a symlink."
        )
    resolved = path.resolve(strict=False)
    if resolved == _REPOSITORY_ROOT or _REPOSITORY_ROOT in resolved.parents:
        raise PersonalFinanceConfigurationError(
            f"{_HISTORY_PATH} must be outside the repository."
        )
    return path


def load_personal_finance_settings(
    environ: Mapping[str, str] | None = None,
) -> PersonalFinanceSettings:
    """Read one mapping, or the current process environment if none is supplied."""
    source = process_environ if environ is None else environ
    bot_token = _required(source, _BOT_TOKEN)
    chat_id = _required(source, _FINANCE_CHAT)
    news_chat = source.get("CHAT_ID", "").strip()
    if news_chat and _destination_key(chat_id) == _destination_key(news_chat):
        raise PersonalFinanceConfigurationError(
            f"{_FINANCE_CHAT} must identify a destination different from CHAT_ID."
        )

    enabled = _parse_enabled(source)
    timeout = _parse_timeout(source)
    policy = _load_freshness_policy(source) if enabled else None
    return PersonalFinanceSettings(
        bot_token=bot_token,
        chat_id=chat_id,
        gold_silver_ratio=GoldSilverRatioSettings(enabled, timeout, policy),
        market_history_database_path=_history_database_path(source),
    )
