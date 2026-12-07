from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest.mock import Mock, patch

from personal_finance.commodities.feature import AcceptedGoldSilverRatio
from personal_finance.commodities.freshness import QuoteFreshnessAssessment
from personal_finance.commodities.models import (
    CommodityPrice,
    CommoditySymbol,
    GoldSilverRatio,
)
from personal_finance.commodities.result_formatter import (
    format_gold_silver_ratio_result,
)
from personal_finance.report import compose_personal_finance_report
from personal_finance.settings import load_personal_finance_settings
from telegram.transport import TelegramTransport


def test_finance_report_is_sent_plain_text_to_the_explicit_destination() -> None:
    mapping = {
        "BOT_TOKEN": "synthetic-finance-transport-token",
        "PERSONAL_FINANCE_CHAT_ID": "-100000001",
        "FINANCE_GOLD_SILVER_MAX_QUOTE_AGE_SECONDS": "60",
        "FINANCE_GOLD_SILVER_MAX_TIMESTAMP_SKEW_SECONDS": "0",
        "FINANCE_GOLD_SILVER_MAX_FUTURE_TOLERANCE_SECONDS": "0",
    }
    settings = load_personal_finance_settings(mapping)
    instant = datetime(2026, 12, 4, tzinfo=UTC)
    gold = CommodityPrice(
        CommoditySymbol.GOLD,
        Decimal("0.001"),
        "USD",
        "troy ounce",
        instant,
        "Synthetic & source",
    )
    silver = CommodityPrice(
        CommoditySymbol.SILVER, Decimal("1"), "USD", "troy ounce", instant, gold.source
    )
    ratio = GoldSilverRatio(gold, silver, instant)
    assessment = QuoteFreshnessAssessment(timedelta(), timedelta(), timedelta(), ())
    section = format_gold_silver_ratio_result(
        AcceptedGoldSilverRatio(ratio, assessment)
    )
    report = compose_personal_finance_report(instant.date(), [section])
    response = Mock(status_code=200)
    response.json.return_value = {"ok": True}

    with patch(
        "telegram.transport.requests.Session.post", return_value=response
    ) as post:
        assert (
            TelegramTransport(settings.bot_token).send_message(settings.chat_id, report)
            is True
        )

    post.assert_called_once()
    payload = post.call_args.kwargs["data"]
    assert payload["chat_id"] == settings.chat_id
    assert payload["text"] == report
    assert "Gold–Silver Ratio: <0.01" in payload["text"]
    assert "Updated: 2026-12-04 05:30:00 IST" in payload["text"]
    assert "Synthetic & source" not in payload["text"]
    assert "parse_mode" not in payload
