"""Tests for externalized SQLite market observation history."""

import os
import sqlite3
from contextlib import closing
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from personal_finance.commodities.feature import (
    AcceptedGoldSilverRatio,
)
from personal_finance.commodities.freshness import QuoteFreshnessAssessment
from personal_finance.commodities.models import (
    CommodityPrice,
    CommoditySymbol,
    GoldSilverRatio,
)
from personal_finance.currency.models import CurrencyRate
from personal_finance.history.models import ObservationQuality
from personal_finance.history.observation_factory import (
    EUR_INR,
    GOLD_INR,
    GOLD_SILVER_RATIO,
    GOLD_USD,
    SILVER_INR,
    SILVER_USD,
    USD_INR,
    create_daily_observations,
    reference_selection_key,
    scheduled_selection_key,
)
from personal_finance.history.repository import (
    MarketHistoryStorageError,
    SQLiteMarketObservationRepository,
)

REPORT_DATE = date(2026, 12, 7)
COLLECTED_AT = datetime(2026, 12, 7, 1, 35, tzinfo=UTC)


def _ratio_result() -> AcceptedGoldSilverRatio:
    gold = CommodityPrice(
        CommoditySymbol.GOLD,
        Decimal("3780.6700"),
        "USD",
        "troy ounce",
        datetime(2026, 12, 7, 1, 34, 58, tzinfo=UTC),
        "Gold API",
    )
    silver = CommodityPrice(
        CommoditySymbol.SILVER,
        Decimal("45.920"),
        "USD",
        "troy ounce",
        datetime(2026, 12, 7, 1, 34, 59, tzinfo=UTC),
        "Gold API",
    )
    ratio = GoldSilverRatio(gold, silver, COLLECTED_AT)
    return AcceptedGoldSilverRatio(
        ratio,
        QuoteFreshnessAssessment(
            datetime.resolution,
            datetime.resolution,
            datetime.resolution,
            (),
        ),
    )


def _rates() -> tuple[CurrencyRate, CurrencyRate]:
    return (
        CurrencyRate("USD", "INR", Decimal("90.000"), date(2026, 12, 4), "Frankfurter"),
        CurrencyRate("EUR", "INR", Decimal("108.65"), date(2026, 12, 4), "Frankfurter"),
    )


def _repository(tmp_path: Path) -> SQLiteMarketObservationRepository:
    root = tmp_path / "checkout"
    root.mkdir()
    return SQLiteMarketObservationRepository(
        tmp_path / "private" / "market_history.db",
        repository_root=root,
    )


def test_persists_seven_market_series_with_exact_decimals_and_links(
    tmp_path: Path,
) -> None:
    usd, eur = _rates()
    observations = create_daily_observations(
        REPORT_DATE, COLLECTED_AT, _ratio_result(), usd, eur
    )
    repository = _repository(tmp_path)

    assert len(observations) == 7
    assert repository.save(observations) == 7
    assert repository.count() == 7
    assert repository.save(observations) == 0
    assert repository.count() == 7
    loaded = repository.list_observations(GOLD_USD)
    assert len(loaded) == 1
    assert loaded[0].value == Decimal("3780.6700")
    assert loaded[0].provider_timestamp == _ratio_result().ratio.gold.timestamp
    assert loaded[0].observation_date == REPORT_DATE
    assert loaded[0].collection_date_ist == REPORT_DATE
    assert loaded[0].source == "Gold API"

    with closing(
        sqlite3.connect(tmp_path / "private" / "market_history.db")
    ) as connection:
        rows = connection.execute(
            "SELECT instrument_id, value_decimal FROM market_observations"
        ).fetchall()
        saved = {str(instrument): Decimal(str(value)) for instrument, value in rows}
        currency_dates = connection.execute(
            "SELECT observation_date, collection_date_ist FROM market_observations "
            "WHERE instrument_id = ?",
            (USD_INR,),
        ).fetchone()

    assert set(saved) == {
        GOLD_USD,
        GOLD_INR,
        SILVER_USD,
        SILVER_INR,
        GOLD_SILVER_RATIO,
        USD_INR,
        EUR_INR,
    }
    assert saved[GOLD_USD] == Decimal("3780.6700")
    assert saved[SILVER_USD] == Decimal("45.920")
    assert saved[GOLD_SILVER_RATIO] == Decimal("3780.6700") / Decimal("45.920")
    assert currency_dates == ("2026-12-04", "2026-12-07")
    assert set(
        repository.source_keys(scheduled_selection_key(GOLD_INR, REPORT_DATE))
    ) == {
        (scheduled_selection_key(GOLD_USD, REPORT_DATE), "gold_usd_input"),
        (reference_selection_key(usd), "usd_inr_reference_rate"),
    }
    ratio_observation = repository.list_observations(GOLD_SILVER_RATIO)[0]
    assert {source.role for source in ratio_observation.source_observations} == {
        "gold_usd_input",
        "silver_usd_input",
    }
    assert (
        len(
            repository.source_keys(
                scheduled_selection_key(GOLD_SILVER_RATIO, REPORT_DATE)
            )
        )
        == 2
    )
    assert repository.list_observations(GOLD_USD, start_date=date(2026, 12, 8)) == ()


def test_empty_save_initializes_versioned_database(tmp_path: Path) -> None:
    repository = _repository(tmp_path)
    assert repository.save(()) == 0
    database = tmp_path / "private" / "market_history.db"
    assert database.is_file()
    with closing(sqlite3.connect(database)) as connection:
        schema_version = connection.execute("PRAGMA user_version").fetchone()[0]
    assert schema_version == 1


def test_invalid_or_stale_same_day_values_cannot_replace_accepted_snapshot(
    tmp_path: Path,
) -> None:
    observations = create_daily_observations(
        REPORT_DATE, COLLECTED_AT, _ratio_result(), *_rates()
    )
    repository = _repository(tmp_path)
    repository.save(observations)
    gold = next(item for item in observations if item.instrument_id == GOLD_USD)
    later_valid = replace(
        gold,
        value=Decimal("4000"),
        collected_at=COLLECTED_AT.replace(day=8),
    )
    rejected = replace(gold, value=Decimal("1"), quality=ObservationQuality.STALE)

    assert repository.save((later_valid,)) == 0
    assert repository.save((rejected,)) == 0
    with closing(
        sqlite3.connect(tmp_path / "private" / "market_history.db")
    ) as connection:
        stored = connection.execute(
            "SELECT value_decimal, quality_status FROM market_observations "
            "WHERE selection_key = ?",
            (gold.selection_key,),
        ).fetchone()
    assert stored == ("3780.6700", "accepted")


def test_reused_currency_rate_is_idempotent_across_collection_days(
    tmp_path: Path,
) -> None:
    usd, _ = _rates()
    first = create_daily_observations(REPORT_DATE, COLLECTED_AT, None, usd, None)
    second_date = date(2026, 12, 8)
    second = create_daily_observations(
        second_date,
        datetime(2026, 12, 8, 1, 35, tzinfo=UTC),
        None,
        usd,
        None,
    )
    repository = _repository(tmp_path)

    assert repository.save(first) == 1
    assert repository.save(second) == 0
    with closing(
        sqlite3.connect(tmp_path / "private" / "market_history.db")
    ) as connection:
        row = connection.execute(
            "SELECT observation_date, collection_date_ist FROM market_observations"
        ).fetchone()
    assert row == ("2026-12-04", "2026-12-07")


def test_pair_failures_can_be_persisted_independently(tmp_path: Path) -> None:
    _, eur = _rates()
    observations = create_daily_observations(REPORT_DATE, COLLECTED_AT, None, None, eur)
    repository = _repository(tmp_path)

    assert repository.save(observations) == 1
    assert repository.count() == 1
    assert observations[0].instrument_id == EUR_INR


def test_database_path_must_be_outside_repository(tmp_path: Path) -> None:
    root = tmp_path / "checkout"
    root.mkdir()
    with pytest.raises(ValueError, match="outside the checkout"):
        SQLiteMarketObservationRepository(root / "history.db", repository_root=root)


def test_unsafe_database_object_fails_closed(tmp_path: Path) -> None:
    root = tmp_path / "checkout"
    root.mkdir()
    database_path = tmp_path / "private" / "market_history.db"
    database_path.parent.mkdir(parents=True)
    # `mkdir` inherits the process umask; establish the repository's required
    # private parent mode before testing the deliberately invalid DB object.
    if os.name == "posix":
        database_path.parent.chmod(0o700)
    database_path.mkdir(parents=True)
    repository = SQLiteMarketObservationRepository(database_path, repository_root=root)
    observations = create_daily_observations(REPORT_DATE, COLLECTED_AT, None, *_rates())

    with pytest.raises(
        MarketHistoryStorageError, match="database_path_not_regular_file"
    ):
        repository.save(observations)


@pytest.mark.skipif(os.name != "posix", reason="POSIX directory modes are required")
def test_insecure_database_parent_directory_fails_closed(tmp_path: Path) -> None:
    root = tmp_path / "checkout"
    root.mkdir()
    database_path = tmp_path / "private" / "market_history.db"
    database_path.parent.mkdir()
    database_path.parent.chmod(0o755)
    database_path.touch()
    repository = SQLiteMarketObservationRepository(database_path, repository_root=root)
    observations = create_daily_observations(REPORT_DATE, COLLECTED_AT, None, *_rates())

    with pytest.raises(
        MarketHistoryStorageError, match="database_directory_permissions"
    ):
        repository.save(observations)
