"""SQLite persistence for canonical daily market observations."""

import os
import sqlite3
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal, DecimalException
from hashlib import sha256
from pathlib import Path
from typing import Protocol, cast

from personal_finance.history.models import (
    SOURCE_INPUT_PREFIX,
    MarketObservation,
    ObservationQuality,
    ObservationSource,
    ObservationType,
)
from personal_finance.history.provenance import has_valid_provenance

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
def _database_connection(
    database_path: Path, *, writable: bool = False
) -> Iterator[sqlite3.Connection]:
    mode = "rw" if writable else "ro"
    connection = sqlite3.connect(
        f"{database_path.as_uri()}?mode={mode}", uri=True, timeout=5.0
    )
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


class MarketObservationRepository(Protocol):
    """Persist one validated application reporting run."""

    def save(self, observations: tuple[MarketObservation, ...]) -> int:
        """Save idempotently and return the number of newly selected observations."""
        ...

    def list_observations(
        self,
        instrument_id: str,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
        include_source_inputs: bool = False,
    ) -> tuple[MarketObservation, ...]:
        """Read observations, optionally including noncanonical source inputs."""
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
        self._database_path = database_path
        self._repository_root = repository_root.resolve(strict=False)
        if self._is_inside_checkout():
            raise ValueError("Market history database must be outside the checkout.")

    def _is_inside_checkout(self) -> bool:
        resolved = self._database_path.resolve(strict=False)
        return (
            resolved == self._repository_root
            or self._repository_root in resolved.parents
        )

    def save(self, observations: tuple[MarketObservation, ...]) -> int:
        """Atomically store accepted rows, preserving the first daily snapshot."""
        eligible = tuple(
            item for item in observations if item.quality is ObservationQuality.ACCEPTED
        )
        inputs = {item.selection_key: item for item in eligible}
        try:
            self._prepare_private_database_path(create=True)
            with _database_connection(self._database_path, writable=True) as connection:
                connection.execute("PRAGMA foreign_keys = ON")
                connection.execute("BEGIN IMMEDIATE")
                self._check_schema(connection, initialize=True)
                count = 0
                for item in eligible:
                    observation_id = _insert(connection, item)
                    if observation_id is None:
                        continue
                    resolved_sources: list[ObservationSource] = []
                    resolved_inputs: dict[str, MarketObservation] = {}
                    for source in item.source_observations:
                        source_row = _source_row(
                            connection, source, inputs.get(source.selection_key)
                        )
                        exact = _observation(source_row)
                        resolved_inputs[exact.selection_key] = exact
                        resolved_sources.append(
                            ObservationSource(exact.selection_key, source.role)
                        )
                        connection.execute(
                            """INSERT INTO observation_sources
                               (derived_observation_id, source_observation_id, role)
                               VALUES (?, ?, ?)""",
                            (observation_id, source_row["id"], source.role),
                        )
                    if not has_valid_provenance(
                        replace(item, source_observations=tuple(resolved_sources)),
                        resolved_inputs,
                    ):
                        raise MarketHistoryStorageError("invalid_derived_observation")
                    count += 1
                return count
        except MarketHistoryStorageError:
            raise
        except (
            OSError,
            sqlite3.Error,
            ValueError,
            DecimalException,
            RuntimeError,
        ) as exc:
            raise MarketHistoryStorageError(type(exc).__name__) from exc

    @staticmethod
    def _check_schema(
        connection: sqlite3.Connection, *, initialize: bool = False
    ) -> None:
        version = int(connection.execute("PRAGMA user_version").fetchone()[0])
        if version == 0 and initialize:
            existing = connection.execute(
                "SELECT 1 FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%' LIMIT 1"
            ).fetchone()
            if existing is None:
                for statement in _SCHEMA.split(";"):
                    if statement.strip():
                        connection.execute(statement)
                connection.execute(f"PRAGMA user_version = {_SCHEMA_VERSION}")
                return
        if version != _SCHEMA_VERSION:
            raise MarketHistoryStorageError("unsupported_schema_version")
        tables = connection.execute(
            "SELECT COUNT(*) FROM sqlite_schema WHERE type = 'table' "
            "AND name IN ('market_observations', 'observation_sources')"
        ).fetchone()
        if tables[0] != 2:
            raise MarketHistoryStorageError("invalid_schema")

    @contextmanager
    def _read_database(self) -> Iterator[sqlite3.Connection | None]:
        try:
            if not self._prepare_private_database_path(create=False):
                yield None
                return
            with _database_connection(self._database_path) as connection:
                connection.execute("BEGIN")
                self._check_schema(connection)
                yield connection
        except MarketHistoryStorageError:
            raise
        except (
            OSError,
            sqlite3.Error,
            ValueError,
            DecimalException,
            RuntimeError,
        ) as exc:
            raise MarketHistoryStorageError(type(exc).__name__) from exc

    def count(self) -> int:
        """Return the number of persisted observations, primarily for diagnostics."""
        with self._read_database() as connection:
            if connection is None:
                return 0
            result = connection.execute(
                "SELECT COUNT(*) FROM market_observations"
            ).fetchone()
            return int(result[0])

    def source_keys(self, selection_key: str) -> tuple[tuple[str, str], ...]:
        """Return source selection keys and roles for a derived observation."""
        with self._read_database() as connection:
            if connection is None:
                return ()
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

    def list_observations(
        self,
        instrument_id: str,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
        include_source_inputs: bool = False,
    ) -> tuple[MarketObservation, ...]:
        """Read an instrument series in date/time order with source links intact."""
        if not instrument_id.strip():
            raise ValueError("Instrument identifier must not be blank.")
        if start_date is not None and end_date is not None and start_date > end_date:
            raise ValueError("Start date must not follow end date.")
        clauses = ["instrument_id = ?"]
        parameters = [instrument_id]
        if not include_source_inputs:
            clauses.append("selection_key NOT LIKE ?")
            parameters.append(f"{SOURCE_INPUT_PREFIX}%")
        if start_date is not None:
            clauses.append("observation_date >= ?")
            parameters.append(start_date.isoformat())
        if end_date is not None:
            clauses.append("observation_date <= ?")
            parameters.append(end_date.isoformat())
        with self._read_database() as connection:
            if connection is None:
                return ()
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
                observations.append(_observation(row, sources))
            return tuple(observations)

    def _prepare_private_database_path(self, *, create: bool) -> bool:
        path = self._database_path
        if path.is_symlink():
            raise MarketHistoryStorageError("database_path_is_symlink")
        if self._is_inside_checkout():
            raise MarketHistoryStorageError("database_path_inside_checkout")
        parent = path.parent
        try:
            parent_mode = parent.stat().st_mode
        except FileNotFoundError:
            if not create:
                return False
            missing: list[Path] = []
            directory = parent
            while not directory.exists():
                missing.append(directory)
                directory = directory.parent
            for new_directory in reversed(missing):
                new_directory.mkdir(mode=0o700, exist_ok=True)
            parent_mode = parent.stat().st_mode
        if not stat.S_ISDIR(parent_mode):
            raise MarketHistoryStorageError("database_parent_not_directory")
        if os.name == "posix" and parent_mode & 0o077:
            raise MarketHistoryStorageError("database_directory_permissions")
        try:
            file_mode = path.lstat().st_mode
        except FileNotFoundError:
            if not create:
                return False
            try:
                descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
            except FileExistsError:
                file_mode = path.lstat().st_mode
            else:
                os.close(descriptor)
                return True
        if not stat.S_ISREG(file_mode):
            raise MarketHistoryStorageError("database_path_not_regular_file")
        if os.name == "posix" and file_mode & 0o077:
            raise MarketHistoryStorageError("database_file_permissions")
        return True


def _insert(connection: sqlite3.Connection, item: MarketObservation) -> int | None:
    cursor = connection.execute(
        """INSERT INTO market_observations (
            selection_key, instrument_id, observation_date, collection_date_ist,
            provider_timestamp, collected_at_utc, value_decimal, currency, unit,
            source, observation_type, quality_status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(selection_key) DO NOTHING""",
        _row(item),
    )
    return cursor.lastrowid if cursor.rowcount else None


def _source_row(
    connection: sqlite3.Connection,
    source: ObservationSource,
    incoming: MarketObservation | None,
) -> sqlite3.Row:
    row = connection.execute(
        "SELECT * FROM market_observations WHERE selection_key = ?",
        (source.selection_key,),
    ).fetchone()
    if row is None:
        raise MarketHistoryStorageError("source_observation_missing")
    if incoming is None:
        return cast(sqlite3.Row, row)
    # Collection time may differ on replay. Compare the quote identity and
    # numeric value, retaining the original first-seen time for identical data.
    fields = (
        "instrument_id",
        "observation_date",
        "provider_timestamp",
        "currency",
        "unit",
        "source",
        "observation_type",
        "quality_status",
    )
    stored = tuple(row[field] for field in fields)
    values = _row(incoming)
    identity = (*values[1:3], values[4], *values[7:])
    if stored == identity and Decimal(row["value_decimal"]) == incoming.value:
        return cast(sqlite3.Row, row)
    if (
        incoming.observation_type is not ObservationType.SCHEDULED_SPOT
        or incoming.source_observations
    ):
        raise MarketHistoryStorageError("source_observation_conflict")
    digest = sha256(
        repr((incoming.selection_key, identity, values[6])).encode()
    ).hexdigest()
    exact = replace(incoming, selection_key=f"{SOURCE_INPUT_PREFIX}{digest}")
    _insert(connection, exact)
    exact_row = connection.execute(
        "SELECT * FROM market_observations WHERE selection_key = ?",
        (exact.selection_key,),
    ).fetchone()
    if exact_row is None:
        raise MarketHistoryStorageError("source_observation_missing")
    return cast(sqlite3.Row, exact_row)


def _observation(
    row: sqlite3.Row, sources: tuple[ObservationSource, ...] = ()
) -> MarketObservation:
    timestamp = row["provider_timestamp"]
    return MarketObservation(
        selection_key=row["selection_key"],
        instrument_id=row["instrument_id"],
        observation_date=date.fromisoformat(row["observation_date"]),
        collection_date_ist=date.fromisoformat(row["collection_date_ist"]),
        provider_timestamp=(
            datetime.fromisoformat(timestamp) if timestamp is not None else None
        ),
        collected_at=datetime.fromisoformat(row["collected_at_utc"]),
        value=Decimal(row["value_decimal"]),
        currency=row["currency"],
        unit=row["unit"],
        source=row["source"],
        observation_type=ObservationType(row["observation_type"]),
        quality=ObservationQuality(row["quality_status"]),
        source_observations=sources,
    )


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
