from dataclasses import FrozenInstanceError
from datetime import date
from typing import cast

import pytest

from personal_finance.report import (
    FinanceReportSection,
    compose_personal_finance_report,
)


def test_normalizes_outer_whitespace_and_preserves_internal_formatting() -> None:
    section = FinanceReportSection(" \nEQUITIES\n\n  Example  index: 100\n\t")

    assert section.content == "EQUITIES\n\n  Example  index: 100"


@pytest.mark.parametrize("content", ["", " \t\n"])
def test_rejects_blank_section(content: str) -> None:
    with pytest.raises(ValueError, match="must not be blank"):
        FinanceReportSection(content)


def test_rejects_non_string_content() -> None:
    with pytest.raises(TypeError, match="must be a string"):
        FinanceReportSection(cast(str, 123))


def test_section_is_immutable() -> None:
    section = FinanceReportSection("EQUITIES")

    with pytest.raises(FrozenInstanceError):
        section.content = "CURRENCIES"  # type: ignore[misc]


def test_composes_one_unavailable_section_for_explicit_date() -> None:
    sections = (FinanceReportSection("EQUITIES\n\nData unavailable."),)

    assert compose_personal_finance_report(date(2026, 1, 2), sections) == (
        "PERSONAL FINANCE — DAILY UPDATE\n\n"
        "Report date: 02 January 2026\n\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "EQUITIES\n\n"
        "Data unavailable.\n\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━"
    )


def test_composes_multiple_generic_sections_without_mutating_order() -> None:
    equities = FinanceReportSection("EQUITIES\n\n  Example  index: 100")
    currencies = FinanceReportSection("CURRENCIES\nEUR/USD: 1.10")
    sections = [currencies, equities]
    report_date = date(2026, 12, 4)
    expected = (
        "PERSONAL FINANCE — DAILY UPDATE\n\n"
        "Report date: 04 December 2026\n\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "CURRENCIES\n"
        "EUR/USD: 1.10\n\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "EQUITIES\n\n"
        "  Example  index: 100\n\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━"
    )

    assert compose_personal_finance_report(report_date, sections) == expected
    assert compose_personal_finance_report(report_date, sections) == expected
    assert sections == [currencies, equities]


def test_rejects_empty_report() -> None:
    with pytest.raises(ValueError, match="at least one section"):
        compose_personal_finance_report(date(2026, 12, 4), ())
