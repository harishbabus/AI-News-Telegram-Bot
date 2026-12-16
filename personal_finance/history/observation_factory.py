"""Map validated current report inputs into persistent market observations."""

from datetime import UTC, date, datetime
from decimal import Context, Decimal, localcontext

from personal_finance.commodities.feature import AcceptedGoldSilverRatio
from personal_finance.currency.conversion import (
    gold_usd_per_troy_ounce_to_inr_per_10g,
    silver_usd_per_troy_ounce_to_inr_per_kg,
)
from personal_finance.currency.models import CurrencyRate
from personal_finance.history.models import (
    MarketObservation,
    ObservationQuality,
    ObservationSource,
    ObservationType,
)

GOLD_USD = "gold_usd_per_troy_ounce"
GOLD_INR = "gold_inr_per_10_grams"
SILVER_USD = "silver_usd_per_troy_ounce"
SILVER_INR = "silver_inr_per_kilogram"
GOLD_SILVER_RATIO = "gold_silver_ratio"
USD_INR = "USD_INR"
EUR_INR = "EUR_INR"


def reference_selection_key(rate: CurrencyRate) -> str:
    """Build a value-sensitive key so a repeated rate is not a new publication."""
    canonical_rate = format(rate.rate, "f")
    if "." in canonical_rate:
        canonical_rate = canonical_rate.rstrip("0").rstrip(".")
    return (
        f"reference:{rate.base}_{rate.quote}:{rate.effective_date.isoformat()}"
        f":{canonical_rate}"
    )


def scheduled_selection_key(instrument_id: str, report_date: date) -> str:
    """Select the first valid scheduled snapshot for an instrument on an IST day."""
    return f"scheduled:{instrument_id}:{report_date.isoformat()}"


def create_daily_observations(
    report_date: date,
    collected_at: datetime,
    ratio_result: AcceptedGoldSilverRatio | None,
    usd_inr: CurrencyRate | None,
    eur_inr: CurrencyRate | None,
) -> tuple[MarketObservation, ...]:
    """Build the seven supported series from only validated values."""
    if collected_at.tzinfo is None or collected_at.utcoffset() is None:
        raise ValueError("Collection timestamp must be timezone-aware.")
    collected_at_utc = collected_at.astimezone(UTC)
    observations: list[MarketObservation] = []
    for rate, instrument_id in ((usd_inr, USD_INR), (eur_inr, EUR_INR)):
        if rate is not None:
            observations.append(
                MarketObservation(
                    selection_key=reference_selection_key(rate),
                    instrument_id=instrument_id,
                    observation_date=rate.effective_date,
                    collection_date_ist=report_date,
                    provider_timestamp=None,
                    collected_at=collected_at_utc,
                    value=rate.rate,
                    currency=rate.quote,
                    unit=f"{rate.quote} per {rate.base}",
                    source=rate.source,
                    observation_type=ObservationType.CURRENCY_REFERENCE,
                    quality=ObservationQuality.ACCEPTED,
                )
            )

    if ratio_result is None:
        return tuple(observations)

    ratio = ratio_result.ratio
    gold_key = scheduled_selection_key(GOLD_USD, report_date)
    silver_key = scheduled_selection_key(SILVER_USD, report_date)
    observations.extend(
        (
            _spot(
                gold_key,
                GOLD_USD,
                report_date,
                collected_at_utc,
                ratio.gold.timestamp,
                ratio.gold.price,
                ratio.gold.currency,
                "troy ounce",
                ratio.gold.source,
            ),
            _spot(
                silver_key,
                SILVER_USD,
                report_date,
                collected_at_utc,
                ratio.silver.timestamp,
                ratio.silver.price,
                ratio.silver.currency,
                "troy ounce",
                ratio.silver.source,
            ),
        )
    )

    if usd_inr is not None:
        usd_key = reference_selection_key(usd_inr)
        observations.extend(
            (
                _spot(
                    scheduled_selection_key(GOLD_INR, report_date),
                    GOLD_INR,
                    report_date,
                    collected_at_utc,
                    ratio.gold.timestamp,
                    gold_usd_per_troy_ounce_to_inr_per_10g(ratio.gold.price, usd_inr),
                    "INR",
                    "10 grams (international spot equivalent)",
                    f"{ratio.gold.source} + {usd_inr.source}",
                    sources=(
                        ObservationSource(gold_key, "gold_usd_input"),
                        ObservationSource(usd_key, "usd_inr_reference_rate"),
                    ),
                ),
                _spot(
                    scheduled_selection_key(SILVER_INR, report_date),
                    SILVER_INR,
                    report_date,
                    collected_at_utc,
                    ratio.silver.timestamp,
                    silver_usd_per_troy_ounce_to_inr_per_kg(
                        ratio.silver.price, usd_inr
                    ),
                    "INR",
                    "kilogram (international spot equivalent)",
                    f"{ratio.silver.source} + {usd_inr.source}",
                    sources=(
                        ObservationSource(silver_key, "silver_usd_input"),
                        ObservationSource(usd_key, "usd_inr_reference_rate"),
                    ),
                ),
            )
        )

    with localcontext(Context(prec=28)):
        ratio_value = ratio.ratio
    observations.append(
        _spot(
            scheduled_selection_key(GOLD_SILVER_RATIO, report_date),
            GOLD_SILVER_RATIO,
            report_date,
            collected_at_utc,
            ratio.calculated_at,
            ratio_value,
            None,
            "ratio (gold USD/troy oz divided by silver USD/troy oz)",
            "Derived from Gold API quotes",
            sources=(
                ObservationSource(gold_key, "gold_usd_input"),
                ObservationSource(silver_key, "silver_usd_input"),
            ),
        )
    )
    return tuple(observations)


def _spot(
    selection_key: str,
    instrument_id: str,
    report_date: date,
    collected_at: datetime,
    provider_timestamp: datetime,
    value: Decimal,
    currency: str | None,
    unit: str,
    source: str,
    *,
    sources: tuple[ObservationSource, ...] = (),
) -> MarketObservation:
    return MarketObservation(
        selection_key=selection_key,
        instrument_id=instrument_id,
        observation_date=report_date,
        collection_date_ist=report_date,
        provider_timestamp=provider_timestamp,
        collected_at=collected_at,
        value=value,
        currency=currency,
        unit=unit,
        source=source,
        observation_type=ObservationType.SCHEDULED_SPOT,
        quality=ObservationQuality.ACCEPTED,
        source_observations=sources,
    )
