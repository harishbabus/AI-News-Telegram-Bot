"""Validated observations and source relationships for market history."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

SOURCE_INPUT_PREFIX = "input:"


class ObservationType(StrEnum):
    """Market-data observation semantics."""

    SCHEDULED_SPOT = "scheduled_spot_snapshot"
    HISTORICAL_CLOSE = "historical_close"
    CURRENCY_REFERENCE = "published_currency_reference"


class ObservationQuality(StrEnum):
    """Quality state assigned by the validating application layer."""

    ACCEPTED = "accepted"
    STALE = "stale"
    INVALID = "invalid"


@dataclass(frozen=True, slots=True)
class ObservationSource:
    """Reference to an input observation used to derive another series."""

    selection_key: str
    role: str

    def __post_init__(self) -> None:
        if not self.selection_key.strip() or not self.role.strip():
            raise ValueError("Observation source key and role must not be blank.")


@dataclass(frozen=True, slots=True)
class MarketObservation:
    """One exact, dated observation with provenance and quality metadata."""

    selection_key: str
    instrument_id: str
    observation_date: date
    collection_date_ist: date
    provider_timestamp: datetime | None
    collected_at: datetime
    value: Decimal
    currency: str | None
    unit: str
    source: str
    observation_type: ObservationType
    quality: ObservationQuality
    source_observations: tuple[ObservationSource, ...] = ()

    def __post_init__(self) -> None:
        for name, value in (
            ("selection_key", self.selection_key),
            ("instrument_id", self.instrument_id),
            ("unit", self.unit),
            ("source", self.source),
        ):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must not be blank.")
        if (
            type(self.observation_date) is not date
            or type(self.collection_date_ist) is not date
        ):
            raise TypeError("Observation dates must be date instances.")
        if (
            not isinstance(self.value, Decimal)
            or not self.value.is_finite()
            or self.value <= 0
        ):
            raise ValueError("Observation value must be a positive finite Decimal.")
        for name, timestamp in (
            ("collected_at", self.collected_at),
            ("provider_timestamp", self.provider_timestamp),
        ):
            if timestamp is not None and (
                not isinstance(timestamp, datetime)
                or timestamp.tzinfo is None
                or timestamp.utcoffset() is None
            ):
                raise ValueError(f"{name} must be timezone-aware.")
        if self.currency is not None and not self.currency.strip():
            raise ValueError("Currency must be absent or nonblank.")
        if not isinstance(self.observation_type, ObservationType):
            raise TypeError("Observation type must use ObservationType.")
        if not isinstance(self.quality, ObservationQuality):
            raise TypeError("Observation quality must use ObservationQuality.")
        if not isinstance(self.source_observations, tuple):
            raise TypeError("Source observations must be an immutable tuple.")
