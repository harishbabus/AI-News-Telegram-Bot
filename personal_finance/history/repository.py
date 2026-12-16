"""SQLite persistence for canonical daily market observations."""

import os
import sqlite3
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from decimal import Decimal, DecimalException
from pathlib import Path
from typing import Protocol

from personal_finance.history.models import (
    MarketObservation,
    ObservationQuality,
    ObservationSource,
    ObservationType,
)

_SCHEMA_VERSION = 1
_SCHEMA = """
CREATE TABLE IF NOT EXISTS market_observations (
    id INTEGER PRIMARY KEY,
    selection_key TEXT NOT NULL UNIQUE,
    instrument_id TEXT NOT NULL,
    observation_date TEXT NOT NULL,
    collection_date_ist TEXT NOT NULL,
    provider_timestamp TEXT,
    collected_at_utc TEXT NOT NULL,
    value_decimal TEXT NOT NULL,
    currency TEXT,
    unit TEXT NOT NULL,
    source TEXT NOT NULL,
    observation_type TEXT NOT NULL CHECK (observation_type IN (
        'scheduled_spot_snapshot', 'historical_close',
        'published_currency_reference'
    )),
    quality_status TEXT NOT NULL CHECK (quality_status IN (
        'accepted', 'stale', 'invalid'
    ))
);
CREATE INDEX IF NOT EXISTS market_observations_series_date
    ON market_observations(instrument_id, observation_type, observation_date);
CREATE TABLE IF NOT EXISTS observation_sources (
    derived_observation_id INTEGER NOT NULL
        REFERENCES market_observations(id) ON DELETE CASCADE,
    source_observation_id INTEGER NOT NULL
        REFERENCES market_observations(id) ON DELETE RESTRICT,
    role TEXT NOT NULL,
    PRIMARY KEY (derived_observation_id, source_observation_id, role)
);
"""


@contextmanager
def _database_connection(database_path: Path) -> Iterator[sqlite3.Connection]:
    connection = sqlite3.connect(database_path, timeout=5.0)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


class MarketObservationRepository(Protocol):
    """Persist one validated application reporting run."""

    def save(self, observations: tuple[MarketObservation, ...]) -> int:
        """Save eligible observations idempotently and return inserted count."""
        ...


class MarketHistoryStorageError(RuntimeError):
    """The externalized SQLite history store could not be used safely."""


class SQLiteMarketObservationRepository:
    """Store exact Decimal strings in a private SQLite database outside Git."""

    def __init__(self, database_path: Path, *, repository_root: Path) -> None:
        if not database_path.is_absolute():
            raise ValueError("Market history path must be absolute.")
        if database_path.is_symlink():
            raise ValueError("Market history database must not be a symlink.")
        self._database_path = database_path.resolve(strict=False)
        root = repository_root.resolve(strict=False)
        if self._database_path == root or root in self._database_path.parents:
            raise ValueError("Market history database must be outside the checkout.")

    def save(self, observations: tuple[MarketObservation, ...]) -> int:
        """Atomically store accepted rows, preserving the first daily snapshot."""
        eligible = tuple(
            item for item in observations if item.quality is ObservationQuality.ACCEPTED
        )

        try:
            self._prepare_private_database_path()
            with _database_connection(self._database_path) as connection:
                connection.execute("PRAGMA foreign_keys = ON")
                connection.execute("PRAGMA busy_timeout = 5000")
                connection.executescript(_SCHEMA)
                version = int(connection.execute("PRAGMA user_version").fetchone()[0])
                if version not in {0, _SCHEMA_VERSION}:
                    raise MarketHistoryStorageError("unsupported_schema_version")
                connection.execute(f"PRAGMA user_version = {_SCHEMA_VERSION}")
                count = 0
                for item in eligible:
                    cursor = connection.execute(
                        """INSERT OR IGNORE INTO market_observations (
                            selection_key, instrument_id, observation_date,
                            collection_date_ist, provider_timestamp, collected_at_utc,
                            value_decimal, currency, unit, source, observation_type,
                            quality_status
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        _row(item),
                    )
                    if cursor.rowcount == 0:
                        continue
                    if cursor.lastrowid is None:
                        raise MarketHistoryStorageError("observation_insert_failed")
                    observation_id = cursor.lastrowid
                    for source in item.source_observations:
                        source_row = connection.execute(
                            "SELECT id FROM market_observations "
                            "WHERE selection_key = ?",
                            (source.selection_key,),
                        ).fetchone()
                        if source_row is None:
                            raise MarketHistoryStorageError(
                                "source_observation_missing"
                            )
                        connection.execute(
                            """INSERT INTO observation_sources
                               (derived_observation_id, source_observation_id, role)
                               VALUES (?, ?, ?)""",
                            (observation_id, int(source_row[0]), source.role),
                        )
                    count += 1
                return count
        except MarketHistoryStorageError:
            raise
        except (OSError, sqlite3.Error) as exc:
            raise MarketHistoryStorageError(type(exc).__name__) from exc

    def count(self) -> int:
        """Return the number of persisted observations, primarily for diagnostics."""
        try:
            if not self._database_path.exists():
                return 0
            with _database_connection(self._database_path) as connection:
                result = connection.execute(
                    "SELECT COUNT(*) FROM market_observations"
                ).fetchone()
                return int(result[0])
        except (OSError, sqlite3.Error, TypeError) as exc:
            raise MarketHistoryStorageError(type(exc).__name__) from exc

    def source_keys(self, selection_key: str) -> tuple[tuple[str, str], ...]:
        """Return source selection keys and roles for a derived observation."""
        try:
            with _database_connection(self._database_path) as connection:
                rows = connection.execute(
                    """SELECT source.selection_key, links.role
                       FROM observation_sources AS links
                       JOIN market_observations AS derived
                         ON derived.id = links.derived_observation_id
                       JOIN market_observations AS source
                         ON source.id = links.source_observation_id
                       WHERE derived.selection_key = ?
                       ORDER BY links.role, source.selection_key""",
                    (selection_key,),
                ).fetchall()
                return tuple((str(row[0]), str(row[1])) for row in rows)
        except (OSError, sqlite3.Error) as exc:
            raise MarketHistoryStorageError(type(exc).__name__) from exc

    def list_observations(
        self,
        instrument_id: str,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> tuple[MarketObservation, ...]:
        """Read an instrument series in date/time order with source links intact."""
        if not instrument_id.strip():
            raise ValueError("Instrument identifier must not be blank.")
        if start_date is not None and end_date is not None and start_date > end_date:
            raise ValueError("Start date must not follow end date.")
        if not self._database_path.exists():
            return ()
        clauses = ["instrument_id = ?"]
        parameters: list[str] = [instrument_id]
        if start_date is not None:
            clauses.append("observation_date >= ?")
            parameters.append(start_date.isoformat())
        if end_date is not None:
            clauses.append("observation_date <= ?")
            parameters.append(end_date.isoformat())
        try:
            with _database_connection(self._database_path) as connection:
                rows = connection.execute(
                    "SELECT * FROM market_observations WHERE "
                    + " AND ".join(clauses)
                    + " ORDER BY observation_date, collected_at_utc, selection_key",
                    parameters,
                ).fetchall()
                observations: list[MarketObservation] = []
                for row in rows:
                    source_rows = connection.execute(
                        """SELECT source.selection_key, links.role
                           FROM observation_sources AS links
                           JOIN market_observations AS source
                             ON source.id = links.source_observation_id
                           WHERE links.derived_observation_id = ?
                           ORDER BY links.role, source.selection_key""",
                        (row["id"],),
                    ).fetchall()
                    sources = tuple(
                        ObservationSource(str(source[0]), str(source[1]))
                        for source in source_rows
                    )
                    provider_timestamp = (
                        datetime.fromisoformat(row["provider_timestamp"])
                        if row["provider_timestamp"] is not None
                        else None
                    )
                    observations.append(
                        MarketObservation(
                            selection_key=str(row["selection_key"]),
                            instrument_id=str(row["instrument_id"]),
                            observation_date=date.fromisoformat(
                                row["observation_date"]
                            ),
                            collection_date_ist=date.fromisoformat(
                                row["collection_date_ist"]
                            ),
                            provider_timestamp=provider_timestamp,
                            collected_at=datetime.fromisoformat(
                                row["collected_at_utc"]
                            ),
                            value=Decimal(row["value_decimal"]),
                            currency=(
                                str(row["currency"])
                                if row["currency"] is not None
                                else None
                            ),
                            unit=str(row["unit"]),
                            source=str(row["source"]),
                            observation_type=ObservationType(row["observation_type"]),
                            quality=ObservationQuality(row["quality_status"]),
                            source_observations=sources,
                        )
                    )
                return tuple(observations)
        except (OSError, sqlite3.Error, ValueError, DecimalException) as exc:
            raise MarketHistoryStorageError(type(exc).__name__) from exc

    def _prepare_private_database_path(self) -> None:
        parent = self._database_path.parent
        if parent.exists():
            if os.name == "posix" and stat.S_IMODE(parent.stat().st_mode) & 0o077:
                raise MarketHistoryStorageError("database_directory_permissions")
        else:
            missing: list[Path] = []
            directory = parent
            while not directory.exists():
                missing.append(directory)
                directory = directory.parent
            for new_directory in reversed(missing):
                new_directory.mkdir(mode=0o700)
                if os.name == "posix":
                    os.chmod(new_directory, 0o700)
        if self._database_path.is_symlink():
            raise MarketHistoryStorageError("database_path_is_symlink")
        if self._database_path.exists():
            if not self._database_path.is_file():
                raise MarketHistoryStorageError("database_path_not_regular_file")
            if (
                os.name == "posix"
                and stat.S_IMODE(self._database_path.stat().st_mode) & 0o077
            ):
                raise MarketHistoryStorageError("database_file_permissions")
            return
        descriptor = os.open(
            self._database_path,
            os.O_CREAT | os.O_EXCL | os.O_RDWR,
            0o600,
        )
        os.close(descriptor)


def _row(item: MarketObservation) -> tuple[str | None, ...]:
    provider_timestamp = (
        item.provider_timestamp.isoformat() if item.provider_timestamp else None
    )
    collected_at_utc = item.collected_at.astimezone(UTC).isoformat()
    return (
        item.selection_key,
        item.instrument_id,
        item.observation_date.isoformat(),
        item.collection_date_ist.isoformat(),
        provider_timestamp,
        collected_at_utc,
        format(item.value, "f"),
        item.currency,
        item.unit,
        item.source,
        item.observation_type.value,
        item.quality.value,
    )
