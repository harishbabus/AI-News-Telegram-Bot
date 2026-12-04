# Project roadmap

## Phase 0 — Project context initialization

Inspect the repository and working tree. Establish engineering instructions, architecture, requirements, the decision register, module guides, and a living status record. Run baseline checks in the existing environment and document results or blockers.

## Phase 1 — Personal Finance foundation and Gold–Silver Ratio

Phase 1.1 completed the package foundation and domain models in one approved iteration. The initial ratio calculation landed as a property of the ratio model. Subsequent steps require approval.

1. Complete in Phase 1.1. Create the Personal Finance and commodities packages.
2. Complete in Phase 1.1. Implement commodity symbols, quote and ratio models, and domain validation.
3. Complete in Phase 1.2. Define the synchronous commodity market data provider protocol and its failure contract. Verify both paths with an in-memory implementation.
4. Complete in Phases 1.3 and 1.4. Verify Gold API's contract and implement the approved synchronous XAU/XAG adapter. See the [verification report](modules/COMMODITY_MARKET_DATA_API.md).
5. Complete in Phase 1.1. Calculate the ratio with Decimal through the domain model property.
6. Complete in Phase 1.5. Implement and test the pure commodities section formatter for a validated Gold–Silver Ratio.
7. Complete in Phase 1.6. Orchestrate Gold–Silver Ratio retrieval through the injected provider and clock.
8. Complete in Phase 1.7. Add a standalone quote age, timestamp skew, and future tolerance policy with explicit limits. Production threshold values still require evidence and approval.
9. Complete in Phase 1.8. Coordinate retrieval and assessment using an injected policy and return typed accepted or rejected outcomes. Verify the presentation boundary offline.
10. Complete in Phase 1.9. Personal Finance Report Composer. Render accepted and rejected commodity outcomes and assemble ordered, generic sections using an explicit report date.
11. Next milestone, pending approval. Create the second local Git checkpoint.
12. Add independent Personal Finance configuration validation after the checkpoint.
13. Later integration milestone. Extend Telegram delivery to accept the finance destination with existing AI News calls preserved.
14. Implement Personal Finance application orchestration and retrieval-failure handling.
15. Add its independent application entry point.
16. Complete unit and integration tests using controlled external-service boundaries.
17. Validate the complete application and AI News regressions.
18. Prepare deployment and verify operational prerequisites.
19. Configure independent cron scheduling after explicit production approval and timezone verification.

## Future planning

Phases 2–5 require explicit implementation approval.

| Phase | Scope |
| --- | --- |
| 2 — Historical financial data | Store commodity prices and ratios, compare with the previous day, calculate daily percentage change and seven- and thirty-day averages, monitor freshness, and prevent duplicate snapshots. |
| 3 — Financial market expansion | Add Indian and international equity indices, currency exchange rates, valuation indicators, fixed-income indicators, and configurable financial alerts. |
| 4 — Personal investment tracking | Add stock watchlists, portfolio snapshots, dividend tracking, REIT and InvIT distribution tracking, and investment performance analytics. |
| 5 — Financial intelligence | Add daily financial summaries, weekly market analysis, historical trends, optional AI commentary, and configurable personalized reports. |
