# Feedparser Integration Regression Baseline

**Phase:** D.3.3.3.1B
**Status:** Locally implemented and validated on Windows / CPython 3.14.5. Linux and Python 3.12 runtime verification remain pending. This baseline does not approve a dependency migration or artifact.

## 1. Objective and dependency baseline

Establish reproducible, offline behavior for the real parser and application fetcher before evaluating a Feedparser upgrade.

The explicit project virtual environment reports CPython 3.14.5, `feedparser==6.0.12`, and `sgmllib3k==1.0.0`. Read-only `importlib.metadata` inspection confirmed distribution identities. `pip check` reports no broken requirements. No package was installed, removed, upgraded, downloaded, or built; the environment and dependency manifests remain unchanged. Candidate versions `feedparser==6.0.14` and `feedparser-sgmllib==2.1.0` remain unacquired, uninstalled, unapproved, and outside this test baseline.

## 2. Existing tests and integration gap

`tests/test_fetcher.py` contains **12 functions and 12 collected cases**. All 12 replace `news.fetcher.feedparser.parse` with fabricated parser results. They cover fetcher interaction, limits, empty and malformed parser results, exception containment, filtering, and publisher handling, but do not run Feedparser on XML. This corrects the earlier D.3.3.3.1A inventory estimate of 11 functions. The existing tests remain unchanged and all 12 pass.

The gap was real RSS and Atom parsing through the application fetcher, including malformed recovery, encoding, date interpretation, and fields the fetcher consumes. The 697-case Linux-accepted suite did not establish these parser behaviors because the parser boundary was mocked in the fetcher tests.

## 3. Test architecture and execution boundary

Two new layers are kept separate:

- `tests/test_feedparser_contract.py` calls the installed `feedparser.parse` directly with synthetic XML bytes. It asserts stable parser behavior used by the application and selected feed-level format/content behavior.
- `tests/test_fetcher_integration.py` calls the existing `_fetch_news` implementation with a source mapping whose value is a local XML file path. `_fetch_news` invokes the unpatched, real `feedparser.parse`; no adapter fabricates or alters parser output. Fixed `now` inputs make freshness deterministic. Public wrappers only use configured feeds and the current clock, so this internal fetcher seam is the existing interface that permits both offline input and deterministic time without production changes.

The tests use the actual `NewsArticle` model and production cleanup, sorting, date, publisher, filtering, and limit logic. The XML is parsed from bytes or local fixture files; tests never pass a remote feed URL to Feedparser.

## 4. Synthetic fixture inventory

Two small shared fixtures are present under `tests/fixtures/feeds/`:

- `rss_valid.xml`: fictional Example News feed with two ordered entries, fixed RFC publication dates, HTML-escaped description, Unicode title, and a Fictional Wire source field.
- `atom_valid.xml`: namespaced Atom feed with an author, HTML summary and content, fixed published/updated timestamps, a relative alternate link resolved through `xml:base`, and Unicode title.

Empty, missing-field, malformed, invalid-date, optional Atom-content, and Latin-1 encoding documents are short inline test inputs. The non-UTF-8 case constructs actual ISO-8859-1 bytes (including byte `0xE9`) and declares that encoding in the XML. All names and links are synthetic and use reserved `.example` / `.test` domains. No real news text or publisher feed is used.

## 5. Verified parser and fetcher behavior

### RSS

Feedparser recognizes the valid RSS 2.0 document, returns its feed title, keeps entries in input order, returns HTML markup in the `summary` field, represents `source.title`, preserves the RFC date string, and supplies a parsed time tuple. Valid input has a false `bozo` flag. The application fetcher sorts entries by parsed date before applying its limit, strips markup, unescapes entities, collapses whitespace, and emits `NewsArticle` values. The newest example article is first; its normalized summary is `A & B launch`, publisher is `Fictional Wire`, and timestamp is normalized to `2026-09-04T10:00:00+00:00`.

### Atom

Feedparser recognizes the namespaced Atom document, returns the feed author, title, summary, content, and alternate link. `xml:base` resolves the relative alternate link to `https://feeds.example.test/base/articles/one`. The parser preserves the published timestamp string and returns a parsed UTC tuple; it also returns the distinct updated value and tuple. The fetcher selects the published value before updated for both its display field and parsed `published_at`. It cleans the HTML summary but does not consume Atom `content` or `author`; because the entry has no `source.title`, the fetcher uses the configured source name as publisher. An Atom entry with no summary or content remains eligible when title and link are present and produces an empty application summary.

### Optional fields, dates, and links

An empty valid RSS or Atom feed has no entries and no parser warning. Parser mappings omit absent fields; an absent title is not necessarily represented as an empty string. The fetcher requires both title and link, drops entries missing either, and retains an entry with missing summary, publisher, and date. The latter fields become empty summary/date values and the configured feed name publisher. An invalid RSS date remains available as raw `published` text, has no parsed date, and is treated by the fetcher as undated rather than stale. Absolute links are retained; Atom relative alternate links resolve through the document's `xml:base`.

### Malformed feeds, warnings, and encoding

The deterministic malformed RSS input sets a truthy `bozo` value (`1` in this installed version), includes a parser exception, and returns two entries: one recoverable partial entry and one empty entry. The fetcher logs its parser-warning continuation message and keeps the usable entry after its normal required-field filtering. Tests assert the warning category/content rather than exception class text or location.

The parser decodes declared ISO-8859-1 bytes to `Café`; valid UTF-8 synthetic fixtures cover accented and Japanese titles. XML/HTML entities and embedded markup are represented by the parser and normalized by the fetcher. These checks cover application-relevant text handling, not a comprehensive HTML-sanitization security audit.

No application defect requiring a production change was established. Candidate-version behavior remains unknown.

## 6. Permanent test inventory

The baseline adds **17 portable permanent cases**:

| Module | Collected | Cases exercised |
| --- | ---: | --- |
| `tests/test_feedparser_contract.py` | 9 | RSS and Atom contract; two empty-feed parameters; absent fields; optional Atom summary/content; malformed recovery; actual Latin-1 bytes; invalid date representation. |
| `tests/test_fetcher_integration.py` | 8 | RSS normalization and metadata; sorting before limit; Atom normalization/date precedence/link; missing required and optional fields; absent Atom content; invalid date handling; empty feed; malformed warning with partial recovery. |
| **New total** | **17** | All new cases execute on Windows; none are skipped, deselected, xfailed, or xpassed. |

Previous permanent inventory was 697; current inventory is **714**. The existing mocked fetcher module remains at 12 cases. Personal Finance remains 338 cases.

## 7. Local validation evidence

All pytest commands used the explicit `.venv\Scripts\python.exe`, synthetic settings, `PYTHON_DOTENV_DISABLED=1`, a Python-level guard for DNS and socket connection entry points, and unique pytest `--basetemp` paths. Runs were sequential, not concurrent. The guard caused no test failure; no outbound request was needed. This is process-level test protection, not operating-system network isolation.

| Run | Result |
| --- | --- |
| Parser contract module | 9 passed, 0 skipped. |
| Fetcher integration module | 8 passed, 0 skipped; four Feedparser deprecation-warning instances. |
| New modules together, fresh process 1 | 17 passed, 0 skipped; four Feedparser deprecation-warning instances. |
| New modules together, fresh process 2 | 17 passed, 0 skipped; same four warnings. |
| Existing `tests/test_fetcher.py` | 12 passed, 0 skipped. |
| Personal Finance | 338 passed; one existing Google GenAI SDK deprecation warning. |
| Full Windows suite | 714 collected: 535 passed, 179 skipped, 0 failed; five warnings (four Feedparser deprecation instances and the existing Google GenAI SDK warning). |

The 179 skips are the existing platform-specific skips; all 17 added tests are portable and ran. The skip count is not Linux success evidence.

Ruff, Black, and strict MyPy passed. `pip check` passed. Python 3.12 grammar parsing passed for both new Python modules. The local interpreter is CPython 3.14.5 on Windows; this does not verify Python 3.12 or Linux runtime compatibility.

## 8. Coverage evidence

Windows statement coverage for the final full suite:

| Scope | Statements | Covered | Missing | Coverage |
| --- | ---: | ---: | ---: | ---: |
| Overall | 7,265 | 4,753 | 2,512 | 65% |
| `news/fetcher.py` | 106 | 101 | 5 | 95% |
| `tests/test_feedparser_contract.py` | 82 | 82 | 0 | 100% |
| `tests/test_fetcher_integration.py` | 73 | 73 | 0 | 100% |
| `scripts/prepare_dependencies.py` | 680 | 117 | 563 | 17% |
| `scripts/prepare_release.py` | 486 | 189 | 297 | 39% |
| Personal Finance package run | 408 | 408 | 0 | 100% |

The earlier Windows suite baseline was 7,110 statements, 4,592 covered, 2,518 missing (65%). The additions account for 155 statements across the two test modules; the full report shows 161 more covered statements and six fewer missing statements overall. Coverage is statement coverage, not branch coverage. Coverage of the two test modules is not coverage of Feedparser internals; no third-party package coverage is claimed. Deployment-module coverage is listed as Windows evidence and is not Linux verification.

## 9. Current Feedparser deprecation signal

When the invalid-date application case reads missing `updated` and `updated_parsed` attributes on Feedparser's mapping, Feedparser 6.0.12 emits compatibility-fallback deprecation warnings mapping those attributes to `published` values. The integration run reports four warning instances for that case. The fetcher's current date selection remains as asserted, but a future parser may remove these aliases. Candidate comparison should observe this explicitly; this phase does not alter application code or suppress the warning.

## 10. Future candidate comparison procedure

After a separately approved strategy decision and artifact acquisition, run these same application-relevant tests in separate disposable environments for the current and candidate pairs. Compare RSS/Atom field availability, malformed recovery, warning state, text/encoding, date precedence, relative links, sorting, normalization, filtering, and limits. Identify intentional upstream changes separately from regressions. Then run mocked fetcher tests, full application regression, `pip check`, coverage, and AI News and Personal Finance regression on Linux CPython 3.12 and 3.14 with network blocked. Do not compare all private parser dictionary representations, and do not modify this baseline only to make an unverified candidate pass. No candidate comparison was run in this phase.

## 11. Preserved deployment gates and approvals

The accepted D.3.3.2 installer remains fail-closed. `_approved_offline_wheelhouse(...)` still unconditionally raises `dependency_offline_artifacts_unavailable`; `PIP_NO_INDEX=1`, wheel-only policy, and fixed installer arguments remain. No artifact source is approved, no real candidate install or source build occurred, and no dependency manifest, schema v2 metadata, release pointer, or production configuration changed. CI test-environment dependency setup is distinct from candidate installation.

**I1 remains OPEN — mandatory before artifact-source activation or real candidate installation.** The aggregate 960-second preparation deadline and remaining-budget/recovery controls remain unimplemented. Complete Linux dependency resolution, artifact identities/provenance/hashes, OS-level egress enforcement, production resource and Oracle VM compatibility, dependency integrity, persistent readiness metadata, shared configuration, activation, rollback, orchestration, and production readiness remain unresolved. The D.3.3.3.3.1A source-build design remains a fallback; this baseline does not make it unnecessary.

## 12. Limitations and next approval

This baseline verifies only the locally installed Feedparser 6.0.12 / sgmllib3k 1.0.0 behavior on Windows CPython 3.14.5. It does not verify Linux, CPython 3.12 runtime behavior, candidate versions, candidate wheels, artifact provenance, the complete application dependency closure, OS-level network isolation, or production readiness. Synthetic parser tests used no real feeds and did not execute production applications or external services.

Next gate: separately review this test baseline, then authorize a D.3.3.3.1C dependency-strategy decision. Candidate compatibility testing, artifact acquisition, manifest edits, and candidate installation each require later authorization. Preserve the controlled source-build design until the strategy is formally selected. D.3.3 remains incomplete.
