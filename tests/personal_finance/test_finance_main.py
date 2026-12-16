"""Tests for the independent Personal Finance composition root."""

from __future__ import annotations

import logging
import os
import runpy
import socket
import subprocess
import sys
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import requests

from app import personal_finance_main as finance_main
from personal_finance.application import (
    FinanceFeatureStatus,
    FinanceRunResult,
    FinanceRunStatus,
)
from personal_finance.commodities.service import (
    GoldSilverRatioService as RealGoldSilverRatioService,
)
from personal_finance.currency.models import CurrencyRate
from personal_finance.settings import (
    PersonalFinanceConfigurationError,
    load_personal_finance_settings,
)

_ROOT = Path(__file__).resolve().parents[2]
_TOKEN = "synthetic-token-not-a-real-credential"
_FINANCE_CHAT = "-100123456789"
_NEWS_CHAT = "-100987654321"
_AGE = "FINANCE_GOLD_SILVER_MAX_QUOTE_AGE_SECONDS"
_SKEW = "FINANCE_GOLD_SILVER_MAX_TIMESTAMP_SKEW_SECONDS"
_FUTURE = "FINANCE_GOLD_SILVER_MAX_FUTURE_TOLERANCE_SECONDS"


def _environment(
    *,
    enabled: str = "true",
    age: str = "60",
    skew: str = "10",
    future: str = "5",
) -> dict[str, str]:
    return {
        "BOT_TOKEN": _TOKEN,
        "PERSONAL_FINANCE_CHAT_ID": _FINANCE_CHAT,
        "CHAT_ID": _NEWS_CHAT,
        "FINANCE_GOLD_API_TIMEOUT_SECONDS": "4.5",
        "FINANCE_GOLD_SILVER_RATIO_ENABLED": enabled,
        _AGE: age,
        _SKEW: skew,
        _FUTURE: future,
    }


def test_import_has_no_startup_side_effects() -> None:
    """Importing the module does not configure logging or execute dependencies."""
    assert finance_main._LOGGER.handlers == []
    assert finance_main._initialize_dotenv.__name__ == "_initialize_dotenv"


@pytest.mark.parametrize(
    ("instant", "expected"),
    [
        (datetime(2026, 12, 4, 10, 0, tzinfo=UTC), date(2026, 12, 4)),
        (datetime(2026, 12, 3, 18, 29, tzinfo=UTC), date(2026, 12, 3)),
        (datetime(2026, 12, 3, 18, 30, tzinfo=UTC), date(2026, 12, 4)),
        (
            datetime(2026, 12, 4, 0, 1, tzinfo=UTC) + timedelta(hours=5),
            date(2026, 12, 4),
        ),
    ],
)
def test_report_date_uses_ist_for_aware_instants(
    instant: datetime, expected: date
) -> None:
    assert finance_main._report_date_ist(lambda: instant) == expected


def test_report_date_rejects_naive_clock_value() -> None:
    with pytest.raises(ValueError, match="aware datetime"):
        finance_main._report_date_ist(lambda: datetime(2026, 12, 4))


def test_default_clock_returns_aware_utc() -> None:
    instant = finance_main._now_utc()
    assert instant.tzinfo is UTC


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (FinanceRunStatus.SUCCESS, 0),
        (FinanceRunStatus.SKIPPED, 0),
        (FinanceRunStatus.FAILED, 1),
        (FinanceRunStatus.DEGRADED, 3),
    ],
)
def test_execution_status_exit_codes(status: FinanceRunStatus, expected: int) -> None:
    feature_status = (
        FinanceFeatureStatus.AVAILABLE
        if status in {FinanceRunStatus.SUCCESS, FinanceRunStatus.FAILED}
        else (
            FinanceFeatureStatus.DISABLED
            if status is FinanceRunStatus.SKIPPED
            else FinanceFeatureStatus.UNAVAILABLE
        )
    )
    assert finance_main._exit_code(FinanceRunResult(status, feature_status)) == expected


def test_unknown_execution_status_does_not_map_to_success() -> None:
    result = SimpleNamespace(status="UNKNOWN")
    with pytest.raises(ValueError, match="Unsupported"):
        finance_main._exit_code(result)  # type: ignore[arg-type]


def test_missing_exit_mapping_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    result = FinanceRunResult(
        FinanceRunStatus.DEGRADED, FinanceFeatureStatus.UNAVAILABLE
    )
    monkeypatch.delitem(finance_main._EXIT_CODES, FinanceRunStatus.DEGRADED)
    with pytest.raises(ValueError, match="Unsupported"):
        finance_main._exit_code(result)


def test_settings_failure_returns_configuration_exit_without_composition(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(finance_main, "_initialize_dotenv", lambda: None)
    monkeypatch.setattr(
        finance_main,
        "load_personal_finance_settings",
        lambda: (_ for _ in ()).throw(
            PersonalFinanceConfigurationError("BOT_TOKEN must be supplied.")
        ),
    )
    monkeypatch.setattr(
        finance_main,
        "_compose_application",
        lambda settings: pytest.fail("Composition followed invalid settings"),
    )
    caplog.set_level(logging.INFO)

    assert finance_main.main() == 2
    assert "BOT_TOKEN must be supplied" in caplog.text
    assert _TOKEN not in caplog.text


def test_real_configuration_validation_failure_stops_before_composition(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    for name in (
        "BOT_TOKEN",
        "PERSONAL_FINANCE_CHAT_ID",
        "FINANCE_GOLD_SILVER_MAX_QUOTE_AGE_SECONDS",
        "FINANCE_GOLD_SILVER_MAX_TIMESTAMP_SKEW_SECONDS",
        "FINANCE_GOLD_SILVER_MAX_FUTURE_TOLERANCE_SECONDS",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("BOT_TOKEN", _TOKEN)
    monkeypatch.setenv("PERSONAL_FINANCE_CHAT_ID", _FINANCE_CHAT)
    monkeypatch.setattr(finance_main, "_initialize_dotenv", lambda: None)
    monkeypatch.setattr(
        finance_main,
        "_compose_application",
        lambda settings: pytest.fail("Invalid settings reached composition"),
    )
    caplog.set_level(logging.INFO)

    assert finance_main.main() == 2
    assert _TOKEN not in caplog.text


def test_unexpected_failure_is_sanitized_and_returns_four(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    secret = f"unexpected {_TOKEN} https://api.telegram.org/bot{_TOKEN}/sendMessage"
    monkeypatch.setattr(finance_main, "_initialize_dotenv", lambda: None)
    monkeypatch.setattr(
        finance_main,
        "load_personal_finance_settings",
        lambda: (_ for _ in ()).throw(RuntimeError(secret)),
    )
    caplog.set_level(logging.INFO)

    assert finance_main.main() == 4
    assert _TOKEN not in caplog.text
    assert "RuntimeError" in caplog.text
    assert secret not in caplog.text


@pytest.mark.parametrize("stage", ["composition", "execution"])
def test_unexpected_runtime_errors_return_four_without_sensitive_details(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    stage: str,
) -> None:
    settings = load_personal_finance_settings(_environment())
    secret_message = f"failure with {_TOKEN} and {_FINANCE_CHAT}"

    class FailingApplication:
        def run(self, report_date: date) -> FinanceRunResult:
            raise RuntimeError(secret_message)

    monkeypatch.setattr(finance_main, "_initialize_dotenv", lambda: None)
    monkeypatch.setattr(
        finance_main, "load_personal_finance_settings", lambda: settings
    )
    monkeypatch.setattr(
        finance_main,
        "_compose_application",
        lambda _: (
            (_ for _ in ()).throw(RuntimeError(secret_message))
            if stage == "composition"
            else FailingApplication()
        ),
    )
    monkeypatch.setattr(finance_main, "_report_date_ist", lambda: date(2026, 12, 4))
    caplog.set_level(logging.INFO)

    assert finance_main.main() == 4
    assert secret_message not in caplog.text
    assert _TOKEN not in caplog.text
    assert _FINANCE_CHAT not in caplog.text
    assert "RuntimeError" in caplog.text


def test_keyboard_interrupt_and_system_exit_propagate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(finance_main, "_initialize_dotenv", lambda: None)
    for error in (KeyboardInterrupt(), SystemExit(9)):
        monkeypatch.setattr(
            finance_main,
            "load_personal_finance_settings",
            lambda error=error: (_ for _ in ()).throw(error),
        )
        with pytest.raises(type(error)):
            finance_main.main()


def test_dotenv_targets_only_project_root_and_does_not_override_process(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[Path, bool]] = []
    monkeypatch.setattr(
        finance_main,
        "load_dotenv",
        lambda *, dotenv_path, override: calls.append((dotenv_path, override)),
    )

    finance_main._initialize_dotenv()

    assert calls == [(_ROOT / ".env", False)]


@pytest.mark.parametrize(
    ("status", "feature_status", "expected"),
    [
        (FinanceRunStatus.SUCCESS, FinanceFeatureStatus.AVAILABLE, 0),
        (FinanceRunStatus.SKIPPED, FinanceFeatureStatus.DISABLED, 0),
        (FinanceRunStatus.FAILED, FinanceFeatureStatus.AVAILABLE, 1),
        (FinanceRunStatus.DEGRADED, FinanceFeatureStatus.UNAVAILABLE, 3),
    ],
)
def test_main_maps_application_outcomes(
    monkeypatch: pytest.MonkeyPatch,
    status: FinanceRunStatus,
    feature_status: FinanceFeatureStatus,
    expected: int,
) -> None:
    settings = load_personal_finance_settings(_environment())
    result = FinanceRunResult(status, feature_status)
    captured: dict[str, Any] = {}

    class Application:
        def run(self, report_date: date) -> FinanceRunResult:
            captured["date"] = report_date
            return result

    monkeypatch.setattr(finance_main, "_initialize_dotenv", lambda: None)
    monkeypatch.setattr(
        finance_main, "load_personal_finance_settings", lambda: settings
    )
    monkeypatch.setattr(finance_main, "_compose_application", lambda _: Application())
    monkeypatch.setattr(
        finance_main,
        "_report_date_ist",
        lambda: date(2026, 12, 4),
    )

    assert finance_main.main() == expected
    assert captured["date"] == date(2026, 12, 4)


def test_disabled_configuration_composes_no_commodity_dependencies(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = load_personal_finance_settings(
        {
            "BOT_TOKEN": _TOKEN,
            "PERSONAL_FINANCE_CHAT_ID": _FINANCE_CHAT,
            "FINANCE_GOLD_SILVER_RATIO_ENABLED": "false",
        }
    )

    class NoCommodityConstruction:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pytest.fail("Disabled feature constructed a commodity dependency")

    monkeypatch.setattr(finance_main, "GoldApiProvider", NoCommodityConstruction)
    monkeypatch.setattr(finance_main, "GoldSilverRatioService", NoCommodityConstruction)
    monkeypatch.setattr(finance_main, "GoldSilverRatioFeature", NoCommodityConstruction)
    application = finance_main._compose_application(settings)
    result = application.run(date(2026, 12, 4))
    assert result == FinanceRunResult(
        FinanceRunStatus.SKIPPED, FinanceFeatureStatus.DISABLED
    )


def test_enabled_settings_without_policy_fails_before_network_dependency_creation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    invalid = load_personal_finance_settings(
        {
            "BOT_TOKEN": _TOKEN,
            "PERSONAL_FINANCE_CHAT_ID": _FINANCE_CHAT,
            "FINANCE_GOLD_SILVER_RATIO_ENABLED": "false",
        }
    )
    object.__setattr__(invalid.gold_silver_ratio, "enabled", True)

    class MustNotConstruct:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pytest.fail("Network dependency constructed without a policy")

    monkeypatch.setattr(finance_main, "GoldApiProvider", MustNotConstruct)
    with pytest.raises(RuntimeError, match="no freshness policy"):
        finance_main._compose_application(invalid)


class _Response:
    def __init__(self, status_code: int, payload: object) -> None:
        self.status_code = status_code
        self._payload = payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(response=self)

    def json(self, **kwargs: object) -> object:
        return self._payload


class _Session:
    def __init__(self, response_queue: list[_Response | Exception]) -> None:
        self._responses = response_queue
        self.trust_env = True
        self.requests_seen: list[tuple[str, str, dict[str, Any]]] = []

    def __enter__(self) -> _Session:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def _next_response(self) -> _Response:
        response = self._responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    def get(self, url: str, **kwargs: Any) -> _Response:
        self.requests_seen.append(("GET", url, kwargs))
        return self._next_response()

    def post(self, url: str, **kwargs: Any) -> _Response:
        self.requests_seen.append(("POST", url, kwargs))
        return self._next_response()


def _quote_payload(symbol: str, price: str, timestamp: datetime) -> dict[str, object]:
    return {
        "symbol": symbol,
        "price": Decimal(price),
        "currency": "USD",
        "updatedAt": timestamp.isoformat().replace("+00:00", "Z"),
    }


@pytest.mark.parametrize(
    ("scenario", "expected_code", "expected_gets", "expected_post"),
    [
        ("accepted", 0, 2, _Response(200, {"ok": True})),
        ("stale_gold", 3, 2, _Response(200, {"ok": True})),
        ("stale_silver", 3, 2, _Response(200, {"ok": True})),
        ("timestamp_skew", 3, 2, _Response(200, {"ok": True})),
        ("future_timestamp", 3, 2, _Response(200, {"ok": True})),
        ("gold_retrieval_failure", 3, 1, _Response(200, {"ok": True})),
        ("silver_retrieval_failure", 3, 2, _Response(200, {"ok": True})),
        ("invalid_gold_response", 3, 1, _Response(200, {"ok": True})),
        ("telegram_rejection", 1, 2, _Response(200, {"ok": False})),
        ("telegram_timeout", 1, 2, requests.ReadTimeout("synthetic timeout")),
        ("stale_delivery_rejection", 1, 2, _Response(200, {"ok": False})),
    ],
)
def test_production_composition_offline_end_to_end(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    scenario: str,
    expected_code: int,
    expected_gets: int,
    expected_post: _Response | Exception,
) -> None:
    now = datetime(2026, 12, 4, 6, 30, tzinfo=UTC)
    gold_time = now
    silver_time = now
    if scenario == "stale_gold":
        gold_time -= timedelta(days=1)
    elif scenario in {"stale_silver", "stale_delivery_rejection"}:
        silver_time -= timedelta(days=1)
    elif scenario == "timestamp_skew":
        gold_time -= timedelta(seconds=30)
    elif scenario == "future_timestamp":
        gold_time += timedelta(seconds=10)

    gold_response = _Response(200, _quote_payload("XAU", "4200.125", gold_time))
    silver_response = _Response(200, _quote_payload("XAG", "52.5", silver_time))
    api_payloads: list[_Response | Exception] = [gold_response, silver_response]
    if scenario == "gold_retrieval_failure":
        api_payloads = [_Response(503, {})]
    elif scenario == "silver_retrieval_failure":
        api_payloads = [gold_response, _Response(503, {})]
    elif scenario == "invalid_gold_response":
        api_payloads = [_Response(200, {"symbol": "XAU", "price": True})]
    api_payloads.append(expected_post)
    monkeypatch.setattr(finance_main, "_initialize_dotenv", lambda: None)
    monkeypatch.setattr(finance_main, "_report_date_ist", lambda: date(2026, 12, 4))
    monkeypatch.setattr(
        finance_main,
        "GoldSilverRatioService",
        lambda provider: RealGoldSilverRatioService(provider, clock=lambda: now),
    )
    for name, value in _environment().items():
        monkeypatch.setenv(name, value)
    for name in (
        "CHAT_ID",
        "AI_PROVIDER",
        "GEMINI_API_KEY",
        "OPENAI_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)

    # Exercise deterministic request queues per adapter invocation, while every
    # dependency is composed by the production entry-point path.
    requests_seen: list[tuple[str, str, dict[str, Any]]] = []
    response_queue = list(api_payloads)

    class OfflineCurrencyProvider:
        def __init__(self, *, timeout: float) -> None:
            assert timeout == 4.5

        def get_rate(self, base: str, quote: str) -> CurrencyRate:
            assert (base, quote) in {("USD", "INR"), ("EUR", "INR")}
            return CurrencyRate(
                base, quote, Decimal("90"), date(2026, 12, 4), "Frankfurter"
            )

    monkeypatch.setattr(
        finance_main, "FrankfurterCurrencyProvider", OfflineCurrencyProvider
    )

    class QueuedSession(_Session):
        def __init__(self) -> None:
            super().__init__(response_queue)

        def __exit__(self, *args: object) -> None:
            requests_seen.extend(self.requests_seen)
            return None

    monkeypatch.setattr(
        "personal_finance.commodities.gold_api_provider.requests.Session",
        QueuedSession,
    )
    caplog.set_level(logging.INFO)

    assert finance_main.main() == expected_code
    gets = [call for call in requests_seen if call[0] == "GET"]
    posts = [call for call in requests_seen if call[0] == "POST"]
    assert len(gets) == expected_gets
    assert len(posts) == 1
    assert [call[1].rsplit("/", 1)[-1] for call in gets] == (
        ["XAU"]
        if expected_gets == 1 and scenario != "silver_retrieval_failure"
        else ["XAU", "XAG"]
    )
    post = posts[0]
    assert post[2]["data"]["chat_id"] == _FINANCE_CHAT
    assert "parse_mode" not in post[2]["data"]
    report = post[2]["data"]["text"]
    assert report.startswith("PERSONAL FINANCE")
    assert "Report date: 04 December 2026" in report
    if scenario in {
        "stale_gold",
        "stale_silver",
        "timestamp_skew",
        "future_timestamp",
        "gold_retrieval_failure",
        "silver_retrieval_failure",
        "invalid_gold_response",
        "stale_delivery_rejection",
    }:
        assert "Gold: $" not in report
        assert "Ratio: 80." not in report
    if scenario in {"gold_retrieval_failure", "silver_retrieval_failure"}:
        assert "Commodity market data unavailable." in report
        assert "api.gold-api.com" not in report
    if scenario == "timestamp_skew":
        assert "timestamps differ beyond the permitted limit" in report
    if scenario == "future_timestamp":
        assert "ahead of the permitted time tolerance" in report


def test_disabled_feature_skips_external_requests(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _environment(enabled="false")
    settings.pop(_AGE)
    settings.pop(_SKEW)
    settings.pop(_FUTURE)
    monkeypatch.setattr(finance_main, "_initialize_dotenv", lambda: None)
    monkeypatch.setattr(finance_main, "_report_date_ist", lambda: date(2026, 12, 4))
    for key, value in settings.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(
        "personal_finance.commodities.gold_api_provider.requests.Session",
        lambda: pytest.fail("Disabled feature attempted HTTP"),
    )
    assert finance_main.main() == 0


@pytest.mark.parametrize(
    "problem",
    [
        "missing_bot_token",
        "missing_finance_destination",
        "destination_collision",
        "missing_freshness_threshold",
        "invalid_feature_flag",
        "invalid_timeout",
    ],
)
def test_invalid_configuration_stops_before_composition_or_http(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    problem: str,
) -> None:
    values = _environment()
    if problem == "missing_bot_token":
        values.pop("BOT_TOKEN")
    elif problem == "missing_finance_destination":
        values.pop("PERSONAL_FINANCE_CHAT_ID")
    elif problem == "destination_collision":
        values["CHAT_ID"] = _FINANCE_CHAT
    elif problem == "missing_freshness_threshold":
        values.pop(_AGE)
    elif problem == "invalid_feature_flag":
        values["FINANCE_GOLD_SILVER_RATIO_ENABLED"] = "sometimes"
    elif problem == "invalid_timeout":
        values["FINANCE_GOLD_API_TIMEOUT_SECONDS"] = "nan"

    for key in (
        "BOT_TOKEN",
        "PERSONAL_FINANCE_CHAT_ID",
        "CHAT_ID",
        "FINANCE_GOLD_SILVER_RATIO_ENABLED",
        "FINANCE_GOLD_API_TIMEOUT_SECONDS",
        _AGE,
        _SKEW,
        _FUTURE,
    ):
        monkeypatch.delenv(key, raising=False)
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(finance_main, "_initialize_dotenv", lambda: None)
    monkeypatch.setattr(
        finance_main,
        "_compose_application",
        lambda settings: pytest.fail("Invalid settings reached composition"),
    )
    monkeypatch.setattr(
        "personal_finance.commodities.gold_api_provider.requests.Session",
        lambda: pytest.fail("Invalid configuration attempted HTTP"),
    )
    caplog.set_level(logging.INFO)

    assert finance_main.main() == 2
    assert _TOKEN not in caplog.text
    assert _FINANCE_CHAT not in caplog.text


def test_fresh_process_import_and_module_guard_are_isolated() -> None:
    script = """
import logging, os, runpy, socket, sys
sys.path.insert(0, os.getcwd())
for key in ('BOT_TOKEN', 'CHAT_ID', 'PERSONAL_FINANCE_CHAT_ID', 'AI_PROVIDER',
            'GEMINI_API_KEY', 'OPENAI_API_KEY'):
    os.environ.pop(key, None)
os.environ['PYTHON_DOTENV_DISABLED'] = '1'
socket.getaddrinfo = lambda *a, **k: (_ for _ in ()).throw(AssertionError())
socket.create_connection = lambda *a, **k: (_ for _ in ()).throw(AssertionError())
def audit(event, args):
    if event in ('socket.getaddrinfo', 'socket.connect'):
        raise AssertionError('network access blocked')
sys.addaudithook(audit)
import dotenv
dotenv_calls = []
dotenv.load_dotenv = lambda *a, **k: dotenv_calls.append(k) or False
handlers = tuple(logging.getLogger().handlers)
import app.personal_finance_main as entry
assert dotenv_calls == []
assert tuple(logging.getLogger().handlers) == handlers
assert 'app.settings' not in sys.modules
assert 'app.config' not in sys.modules
assert 'app.main' not in sys.modules
assert 'providers.provider_factory' not in sys.modules
assert 'providers.gemini_provider' not in sys.modules
assert 'providers.openai_provider' not in sys.modules
assert 'services.summarizer' not in sys.modules
assert 'telegram.bot' not in sys.modules
try:
    runpy.run_module('app.personal_finance_main', run_name='__main__')
except SystemExit as exc:
    assert exc.code == 2
    assert len(dotenv_calls) == 1
else:
    raise AssertionError('module guard did not exit')
"""
    environment = os.environ.copy()
    for name in (
        "BOT_TOKEN",
        "CHAT_ID",
        "PERSONAL_FINANCE_CHAT_ID",
        "AI_PROVIDER",
        "GEMINI_API_KEY",
        "OPENAI_API_KEY",
    ):
        environment.pop(name, None)
    environment["PYTHON_DOTENV_DISABLED"] = "1"
    completed = subprocess.run(
        [sys.executable, "-I", "-c", script],
        cwd=_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr


@pytest.mark.parametrize(
    ("scenario", "expected_exit", "expected_gets", "expected_posts"),
    [
        ("success", 0, 2, 1),
        ("disabled", 0, 0, 0),
        ("configuration_failure", 2, 0, 0),
        ("degraded", 3, 2, 1),
        ("delivery_failure", 1, 2, 1),
        ("unexpected", 4, 0, 0),
    ],
)
def test_module_execution_guard_propagates_runtime_outcomes_offline(
    scenario: str,
    expected_exit: int,
    expected_gets: int,
    expected_posts: int,
    tmp_path: Path,
) -> None:
    script = r"""
import datetime, json, os, runpy, socket, sys
from decimal import Decimal
sys.path.insert(0, os.environ['FINANCE_TEST_REPO_ROOT'])
scenario = os.environ['FINANCE_TEST_SCENARIO']
counts = {'get': 0, 'post': 0}
def deny_network(event, args):
    if event in ('socket.getaddrinfo', 'socket.connect'):
        raise AssertionError('network audit blocked')
sys.addaudithook(deny_network)
socket.getaddrinfo = lambda *a, **k: (_ for _ in ()).throw(AssertionError())
socket.create_connection = lambda *a, **k: (_ for _ in ()).throw(AssertionError())
import dotenv
dotenv.load_dotenv = lambda *a, **k: False
import requests
import personal_finance.commodities.service as ratio_service
real_ratio_service = ratio_service.GoldSilverRatioService
fixed_now = datetime.datetime(2026, 12, 4, 6, 30, tzinfo=datetime.UTC)
def make_ratio_service(provider):
    return real_ratio_service(provider, clock=lambda: fixed_now)
ratio_service.GoldSilverRatioService = make_ratio_service
class Response:
    def __init__(self, status, payload):
        self.status_code, self.payload = status, payload
    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(response=self)
    def json(self, **kwargs):
        return self.payload
class Session:
    trust_env = True
    def __enter__(self): return self
    def __exit__(self, *args): return None
    def get(self, url, **kwargs):
        counts['get'] += 1
        if '/v2/rate/USD/INR' in url:
            return Response(200, {'date': '2026-12-04', 'base': 'USD',
                                 'quote': 'INR', 'rate': Decimal('90')})
        symbol = url.rsplit('/', 1)[-1]
        stamp = fixed_now
        if scenario == 'degraded':
            stamp -= datetime.timedelta(days=1)
        payload = {'symbol': symbol, 'price': Decimal('4200.25' if symbol == 'XAU' else '52.5'),
                   'currency': 'USD', 'updatedAt': stamp.isoformat().replace('+00:00', 'Z')}
        return Response(200, payload)
    def post(self, url, **kwargs):
        counts['post'] += 1
        status = 503 if scenario == 'delivery_failure' else 200
        return Response(status, {'ok': True})
requests.Session = Session
if scenario == 'unexpected':
    from personal_finance.commodities.gold_api_provider import GoldApiProvider
    def fail_constructor(self, timeout=10.0):
        raise RuntimeError('synthetic-sensitive-marker')
    GoldApiProvider.__init__ = fail_constructor
try:
    runpy.run_module('app.personal_finance_main', run_name='__main__')
except SystemExit as result:
    expected = int(os.environ['FINANCE_EXPECTED_EXIT'])
    assert result.code == expected, (result.code, expected)
else:
    raise AssertionError('module execution guard did not exit')
    expected_gets = int(os.environ['FINANCE_EXPECTED_GETS'])
    if scenario in ('success', 'degraded', 'delivery_failure'):
        expected_gets += 1
    assert counts == {'get': expected_gets,
                   'post': int(os.environ['FINANCE_EXPECTED_POSTS'])}, counts
"""
    environment = os.environ.copy()
    for name in tuple(environment):
        if name in {
            "BOT_TOKEN",
            "CHAT_ID",
            "PERSONAL_FINANCE_CHAT_ID",
            "AI_PROVIDER",
            "GEMINI_API_KEY",
            "OPENAI_API_KEY",
        } or name.startswith("FINANCE_"):
            environment.pop(name, None)
    environment.update(
        {
            "PYTHON_DOTENV_DISABLED": "1",
            "BOT_TOKEN": _TOKEN,
            "PERSONAL_FINANCE_CHAT_ID": _FINANCE_CHAT,
            "FINANCE_GOLD_SILVER_RATIO_ENABLED": "true",
            _AGE: "60",
            _SKEW: "10",
            _FUTURE: "5",
            "FINANCE_TEST_SCENARIO": scenario,
            "FINANCE_EXPECTED_EXIT": str(expected_exit),
            "FINANCE_EXPECTED_GETS": str(expected_gets),
            "FINANCE_EXPECTED_POSTS": str(expected_posts),
            "FINANCE_TEST_REPO_ROOT": str(_ROOT),
            "FINANCE_MARKET_HISTORY_PATH": str(tmp_path / "market_history.db"),
        }
    )
    if scenario == "disabled":
        environment["FINANCE_GOLD_SILVER_RATIO_ENABLED"] = "false"
        for name in (_AGE, _SKEW, _FUTURE):
            environment.pop(name)
    elif scenario == "configuration_failure":
        environment.pop("PERSONAL_FINANCE_CHAT_ID")

    completed = subprocess.run(
        [sys.executable, "-I", "-c", script],
        cwd=_ROOT.parent,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert _TOKEN not in completed.stdout + completed.stderr


def test_execution_guard_propagates_configuration_exit_code(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in (
        "BOT_TOKEN",
        "CHAT_ID",
        "PERSONAL_FINANCE_CHAT_ID",
        "AI_PROVIDER",
        "GEMINI_API_KEY",
        "OPENAI_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr("dotenv.load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.setattr(
        socket,
        "create_connection",
        lambda *args, **kwargs: pytest.fail("Execution attempted network access"),
    )

    with pytest.raises(SystemExit) as exit_info:
        runpy.run_path(
            str(_ROOT / "app" / "personal_finance_main.py"),
            run_name="__main__",
        )
    assert exit_info.value.code == 2


def test_composition_reuses_settings_policy_and_distinct_timeouts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = load_personal_finance_settings(_environment())
    calls: dict[str, Any] = {}

    class Provider:
        def __init__(self, *, timeout: float) -> None:
            calls["gold_timeout"] = timeout

    class RatioService:
        def __init__(self, provider: object) -> None:
            calls["provider"] = provider

    class Feature:
        def __init__(self, service: object, policy: object) -> None:
            calls["service"] = service
            calls["policy"] = policy

    class Transport:
        def __init__(self, token: str) -> None:
            calls["token"] = token

    class Delivery:
        def __init__(self, transport: object, *, chat_id: str) -> None:
            calls["transport"] = transport
            calls["chat_id"] = chat_id

    class Application:
        def __init__(
            self,
            *,
            gold_silver_ratio_feature: object,
            currency_rate_provider: object,
            delivery: object,
            observation_repository: object,
            dashboard_renderer: object,
        ):
            calls["feature"] = gold_silver_ratio_feature
            calls["currency_provider"] = currency_rate_provider
            calls["delivery"] = delivery
            calls["observation_repository"] = observation_repository
            calls["dashboard_renderer"] = dashboard_renderer

    monkeypatch.setattr(finance_main, "GoldApiProvider", Provider)
    monkeypatch.setattr(finance_main, "FrankfurterCurrencyProvider", Provider)
    monkeypatch.setattr(finance_main, "GoldSilverRatioService", RatioService)
    monkeypatch.setattr(finance_main, "GoldSilverRatioFeature", Feature)
    monkeypatch.setattr(finance_main, "TelegramTransport", Transport)
    monkeypatch.setattr(finance_main, "PersonalFinanceTelegramDelivery", Delivery)
    monkeypatch.setattr(finance_main, "PersonalFinanceApplicationService", Application)

    finance_main._compose_application(settings)

    assert type(calls["dashboard_renderer"]).__name__ == "DashboardRenderer"
    assert calls["gold_timeout"] == 4.5
    assert isinstance(calls["currency_provider"], Provider)
    assert calls["policy"] is settings.gold_silver_ratio.freshness_policy
    assert calls["token"] == _TOKEN
    assert calls["chat_id"] == _FINANCE_CHAT


def test_configuration_contract_does_not_require_ai_settings() -> None:
    loaded = load_personal_finance_settings(_environment())
    assert loaded.chat_id == _FINANCE_CHAT
    assert loaded.gold_silver_ratio.enabled
