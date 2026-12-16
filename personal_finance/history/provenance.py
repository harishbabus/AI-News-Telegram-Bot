"""Validate stored commodity derivations against their original inputs."""

from collections.abc import Mapping
from decimal import Context, localcontext

from personal_finance.currency.conversion import (
    gold_usd_per_troy_ounce_to_inr_per_10g,
    silver_usd_per_troy_ounce_to_inr_per_kg,
)
from personal_finance.currency.models import CurrencyRate
from personal_finance.history.models import (
    MarketObservation,
    ObservationQuality,
    ObservationType,
)
from personal_finance.history.observation_factory import (
    GOLD_INR,
    GOLD_SILVER_RATIO,
    GOLD_USD,
    SILVER_INR,
    SILVER_USD,
    USD_INR,
)

_USD_INPUT = {GOLD_INR: GOLD_USD, SILVER_INR: SILVER_USD}


def _input(
    inputs: Mapping[str, MarketObservation], item: MarketObservation, role: str
) -> MarketObservation | None:
    keys = [
        link.selection_key for link in item.source_observations if link.role == role
    ]
    if len(keys) != 1:
        return None
    source = inputs.get(keys[0])
    if (
        source is None
        or source.quality is not ObservationQuality.ACCEPTED
        or source.collected_at > item.collected_at
        or (
            source.observation_type is ObservationType.CURRENCY_REFERENCE
            and source.provider_timestamp is not None
            and source.provider_timestamp > item.collected_at
        )
    ):
        return None
    return source


def _commodity_input(
    inputs: Mapping[str, MarketObservation],
    item: MarketObservation,
    instrument: str,
    role: str,
) -> MarketObservation | None:
    source = _input(inputs, item, role)
    if (
        source is None
        or source.instrument_id != instrument
        or source.observation_type is not item.observation_type
        or source.observation_date != item.observation_date
        or source.currency != "USD"
        or source.unit != "troy ounce"
    ):
        return None
    return source


def has_valid_provenance(
    item: MarketObservation, inputs: Mapping[str, MarketObservation]
) -> bool:
    """Verify exact linked commodity and FX inputs at the original calculation time."""
    if item.instrument_id == GOLD_SILVER_RATIO:
        gold = _commodity_input(inputs, item, GOLD_USD, "gold_usd_input")
        silver = _commodity_input(inputs, item, SILVER_USD, "silver_usd_input")
        if gold is None or silver is None:
            return False
        with localcontext(Context(prec=28)):
            return item.value == gold.value / silver.value
    if item.instrument_id not in _USD_INPUT:
        return True
    gold_series = item.instrument_id == GOLD_INR
    role = "gold_usd_input" if gold_series else "silver_usd_input"
    quote = _commodity_input(inputs, item, _USD_INPUT[item.instrument_id], role)
    fx = _input(inputs, item, "usd_inr_reference_rate")
    if (
        quote is None
        or fx is None
        or fx.instrument_id != USD_INR
        or fx.observation_type is not ObservationType.CURRENCY_REFERENCE
        or fx.currency != "INR"
        or fx.unit != "INR per USD"
        or fx.observation_date > quote.observation_date
    ):
        return False
    rate = CurrencyRate("USD", "INR", fx.value, fx.observation_date, fx.source)
    convert = (
        gold_usd_per_troy_ounce_to_inr_per_10g
        if gold_series
        else silver_usd_per_troy_ounce_to_inr_per_kg
    )
    return item.value == convert(quote.value, rate)
