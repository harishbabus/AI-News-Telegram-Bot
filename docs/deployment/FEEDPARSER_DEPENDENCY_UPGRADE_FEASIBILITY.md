# Feedparser Dependency Upgrade Feasibility Review

**Phase:** D.3.3.3.1A — read-only dependency strategy investigation
**Status:** Metadata-based feasibility indicates a promising upgrade candidate; no dependency strategy is formally accepted, no artifact is approved, and no artifact was downloaded.
**Repository baseline:** `1189fe283ff8025120044238a4a3605aa1048359`. D.3.3.2 remains accepted only as a fail-closed installer foundation. D.3.3 is incomplete.

## 1. Executive summary

The current manifest pins `feedparser==6.0.12`, whose unconditional dependency is `sgmllib3k` without a version constraint. PyPI lists only an sdist for `sgmllib3k==1.0.0`. Official release-specific Feedparser notes establish that 6.0.13 migrated from `sgmllib3k` to the `feedparser-sgmllib` distribution; 6.0.14 upgraded that dependency to 2.0.0. PyPI metadata for 6.0.14 declares `feedparser-sgmllib>=2,<3`, and the replacement project currently has stable version 2.1.0.

**RECOMMENDATION FOR TESTING, NOT APPROVAL:** establish a real parser baseline against the current installed pair first, then use `feedparser==6.0.14` with a separately pinned `feedparser-sgmllib==2.1.0` as the leading compatibility candidate. Both packages publish `py3-none-any` wheels, and their metadata advertises Python >=3.10 / Python 3.12 and 3.14. The affected metadata subgraph therefore appears wheel-feasible for Linux x86_64. This is not an actual resolver result, artifact inspection, Linux execution, or proof that the complete application dependency closure is wheel-only.

The replacement dependency has PyPI-displayed provenance attestations and Trusted Publishing for the observed releases; Feedparser's 6.0.12–6.0.14 files do not. Published hashes were transcribed from PyPI but not independently verified. The parser implementation changed underneath the public API and application tests currently mock the parser, so real RSS/Atom integration tests are required before selecting the upgrade. Keep the controlled sgmllib3k source-build exception design as the fallback until a dependency strategy is formally accepted.

## 2. Current dependency and installer state

**VERIFIED:** committed `requirements.txt` pins `feedparser==6.0.12`. Local installed Feedparser 6.0.12 metadata says `Requires-Dist: sgmllib3k`; local `sgmllib3k` is 1.0.0. PyPI confirms the dependency is unconditional and unversioned. PyPI lists only `sgmllib3k-1.0.0.tar.gz`, no wheel. The accepted candidate installer is fixed, `PIP_NO_INDEX=1`, and wheel-only. `_approved_offline_wheelhouse(...)` unconditionally raises `dependency_offline_artifacts_unavailable`; no artifact source or candidate installation is enabled.

The project venv was inspected read-only using `importlib.metadata`; its Python version is 3.14.5. Its installed versions do not prove Linux resolution or PyPI artifact provenance. The manifests and venv were not changed.

## 3. Metadata sources and retrieval time

Read-only HTTPS metadata and project-page research was performed **2026-12-07, 06:17–06:26 UTC**, with normal TLS verification, no credentials, and bounded web requests. No artifact URL was requested and no package artifact was downloaded.

Official sources: [Feedparser 6.0.12 JSON](https://pypi.org/pypi/feedparser/6.0.12/json), [6.0.13 JSON](https://pypi.org/pypi/feedparser/6.0.13/json), [6.0.14 JSON](https://pypi.org/pypi/feedparser/6.0.14/json), [current Feedparser JSON](https://pypi.org/pypi/feedparser/json), and their [PyPI release pages](https://pypi.org/project/feedparser/6.0.14/). Release-specific upstream notes: [signed v6.0.13 release](https://github.com/kurtmckee/feedparser/releases/tag/v6.0.13) and [signed v6.0.14 release](https://github.com/kurtmckee/feedparser/releases/tag/v6.0.14). Replacement metadata: [feedparser-sgmllib PyPI JSON](https://pypi.org/pypi/feedparser-sgmllib/json), [1.0.0 page](https://pypi.org/project/feedparser-sgmllib/1.0.0/), [2.0.0 page](https://pypi.org/project/feedparser-sgmllib/2.0.0/), [2.0.1 page](https://pypi.org/project/feedparser-sgmllib/2.0.1/), and [2.1.0 page](https://pypi.org/project/feedparser-sgmllib/2.1.0/). The package's linked upstream is [python-syndication/feedparser-sgmllib](https://github.com/python-syndication/feedparser-sgmllib).

PyPI JSON reports empty vulnerability arrays for the queried Feedparser release data and replacement package data at retrieval. This is not an independent security assessment and does not establish absence of vulnerabilities. All hashes below are **PyPI-published expected digests**, not independently computed artifact hashes. PyPI metadata/page provenance is reported separately from our inspection; artifacts were not downloaded or verified locally.

## 4. Feedparser release comparison

All three releases are marked stable by PyPI, are not yanked, retain BSD-2-Clause license metadata, and publish a wheel tagged `py3-none-any` plus an sdist. Their PyPI metadata has no dependency environment markers. PyPI lists no provenance attestations and says Trusted Publishing was not used for their release files.

| Release | Date | Requires-Python / classifiers | Complete `Requires-Dist` | Wheel; size; published SHA-256 | Sdist; size; published SHA-256 |
| --- | --- | --- | --- | --- | --- |
| 6.0.12 | 2025-09-10 | `>=3.6`; classifiers through Python 3.9 | `sgmllib3k` (unconditional, unversioned) | `feedparser-6.0.12-py3-none-any.whl`; 81,480 B; `6bbff10f5a52662c00a2e3f86a38928c37c48f77b3c511aedcd51de933549324` | `feedparser-6.0.12.tar.gz`; 286,579 B; `64f76ce90ae3e8ef5d1ede0f8d3b50ce26bcce71dd8ae5e82b1cd2d4a5f94228` |
| 6.0.13 | 2026-07-28 | `>=3.10`; classifiers 3.10–3.14 | `feedparser-sgmllib<2,>=1` (unconditional) | `feedparser-6.0.13-py3-none-any.whl`; 80,666 B; `ff00fcd62a1bba943ad6dadb7e3139bc3e2d9e027859343283112d605e794e52` | `feedparser-6.0.13.tar.gz`; 286,155 B; `ceba9cd98a0a4bfc17e24e8ea47e649f194fbf881d417fd5bd0af2927a03c5c9` |
| 6.0.14 (current stable at review) | 2026-07-30 | `>=3.10`; classifiers 3.10–3.14 | `feedparser-sgmllib<3,>=2` (unconditional) | `feedparser-6.0.14-py3-none-any.whl`; 80,668 B; `e35e3f760151b0c3b22cac9684155cae186a233e16c49bcbc6c49e91e3131137` | `feedparser-6.0.14.tar.gz`; 286,108 B; `088679b0c4b543ee211a820dd544698c76a402122eae7473c04a43425f283d06` |

The `py3-none-any` tags indicate pip considers these wheels interpreter-generic and platform-independent by tag; archive contents and actual execution were not inspected. Feedparser 6.0.14 is the current stable release in the PyPI project JSON at retrieval, not automatically the preferred production version.

## 5. Migration and replacement dependency

The immutable upstream v6.0.13 release entry says it migrates from `sgmllib3k` to `feedparser-sgmllib` and drops support for Python 3.9 and lower. The v6.0.14 release entry says it upgrades `feedparser-sgmllib` to 2.0.0. These release-specific entries—not the mutable main-branch changelog—establish the transition. The dependency declarations have no marker, so the migration applies across supported Python versions. Feedparser-sgmllib's upstream source tree has top-level directory/import name `feedparser_sgmllib`; this was confirmed from the project repository listing, not by importing or downloading it. Its current project description is “sgmllib from Python 2.7. For feedparser use only.”

PyPI replacement metadata reports canonical distribution `feedparser-sgmllib`, maintainer Kurt McKee, license expression `PSF-2.0`, `Requires-Python >=3.10`, no `Requires-Dist`, and classifiers for Python 3.10 through 3.14. Each release publishes both an sdist and `py3-none-any` wheel. PyPI reports provenance and Trusted Publishing for files in the observed releases. The replacement source has no declared transitive dependencies in PyPI metadata. No native code or system-library requirement is declared; the wheels and source contents were not inspected, so binary/content claims remain unverified.

| Replacement release | Released | Feedparser range that can select it | Wheel (size; published SHA-256) | Sdist (size; published SHA-256) | PyPI provenance |
| --- | --- | --- | --- | --- | --- |
| 1.0.0 | 2026-07-27 | Feedparser 6.0.13: `>=1,<2` | `feedparser_sgmllib-1.0.0-py3-none-any.whl` (10,012 B; `d0d5daf29b3f315396d4d5a65b5fe28862d1bc4ea37dec826ccbf1021034a959`) | `feedparser_sgmllib-1.0.0.tar.gz` (9,431 B; `f73861ca2f6bb2798b2499fbab62d34bd27fd13379704a38ed616c67eb0a76a6`) | Both files listed with attestations; Trusted Publishing yes |
| 2.0.0 | 2026-07-30 | Feedparser 6.0.14: `>=2,<3` | `feedparser_sgmllib-2.0.0-py3-none-any.whl` (10,008 B; `91d4175a7de40c2fa08352021fb9aa42d1046150648487c5819fe561b379877d`) | `feedparser_sgmllib-2.0.0.tar.gz` (9,633 B; `a60ffefd15d61162fda24e6ac0ad90e148f7d074eba3c7d104d434225fb69bc4`) | Both files listed with attestations; Trusted Publishing yes |
| 2.0.1 | 2026-07-30 | Feedparser 6.0.14: `>=2,<3` | `feedparser_sgmllib-2.0.1-py3-none-any.whl` (10,008 B; `113d6e0d7e1196200a13013044999aef75772d515f25a3e77c5e2047eb82c212`) | `feedparser_sgmllib-2.0.1.tar.gz` (22,962 B; `32d46a92fe429d033c6793a45d4af28a150ff3e74f5bfdb598e26811ce4c2664`) | Both files listed with attestations; Trusted Publishing yes |
| 2.1.0 (current stable at review) | 2026-08-02 | Feedparser 6.0.14: `>=2,<3` | `feedparser_sgmllib-2.1.0-py3-none-any.whl` (11,652 B; `2cab2d43b95a954f920f18aebce7a4dbbb3f539780b127e2aa114f579821e01d`) | `feedparser_sgmllib-2.1.0.tar.gz` (26,845 B; `61facf2918c4389b5b00714f76c5e03431ffcd94cd1f51d657edd6cd7c396579`) | Both files listed with attestations; Trusted Publishing yes |

PyPI's project pages display provenance tied to GitHub Actions publishing from `python-syndication/feedparser-sgmllib`; 2.1.0's page exposes source commit `36924f1700d36901b31c4db30d91f0b55ee82ad2`. This is stronger public publication evidence than the old sgmllib3k listing, but the attestation was not independently verified cryptographically in this phase. It establishes publishing origin claims, not source safety, build reproducibility, suitability, or approval. Feedparser's own release files have no corresponding PyPI provenance.

## 6. Wheel-only closure feasibility

**Metadata-based conclusion for the affected subgraph:**

| Candidate | Declared affected closure | Candidate official wheel evidence | Linux CPython 3.12/3.14 assessment |
| --- | --- | --- | --- |
| 6.0.12 | feedparser 6.0.12 → sgmllib3k (unconstrained) | Feedparser universal wheel; no sgmllib3k wheel listed | Not wheel-only feasible from the listed artifacts unless a separately built/supplied sgmllib3k wheel is used. |
| 6.0.13 | feedparser 6.0.13 → feedparser-sgmllib `>=1,<2` → 1.0.0 | Both universal wheels exist; replacement metadata requires Python >=3.10 and advertises 3.12/3.14 | Appears metadata-feasible for both runtimes and x86_64; not resolver-tested or executed. |
| 6.0.14 | feedparser 6.0.14 → feedparser-sgmllib `>=2,<3` → 2.0.0/2.0.1/2.1.0 | Both universal wheels exist; replacement metadata requires Python >=3.10 and advertises 3.12/3.14 | Appears metadata-feasible for both runtimes and x86_64; not resolver-tested or executed. |

Because the replacement declares no transitive dependencies, its metadata does not introduce another dependency edge. No Linux resolver was run. Wheel filename compatibility is metadata, not independent package-content verification. The **full application runtime and development dependency closures**—all transitive versions, candidate conflicts with either existing manifest, platform-specific wheel availability and hashes—remain unverified. This phase does not claim the entire application can be installed wheel-only.

## 7. Supply-chain and license comparison

The current `sgmllib3k` release is from 2010, has no PyPI wheel or provenance, no `Requires-Python`, and a generic `BSD License` field. Its project description says it is not intended to be maintained. The replacement has releases from July/August 2026, a named maintainer, PSF-2.0 expression, Python >=3.10 metadata, universal wheel candidates, and PyPI-displayed Trusted Publishing/provenance attestations. The Feedparser artifacts themselves remain without provenance. PyPI vulnerability metadata was empty at lookup for both package data sets; this is not a vulnerability audit. Recent release dates and attestations do not prove secure code, ongoing support, or license-policy approval. A formal license/security review and independent digest verification remain required.

## 8. Feedparser behavior and application impact

The release-specific notes for 6.0.12 list a crash fix for Python 3.10+ and a `re.sub` deprecation warning fix. 6.0.13 lists dropping Python <=3.9, migrating the SGML dependency, and resolving package build warnings. 6.0.14 lists upgrading the replacement dependency to 2.0.0. The notes report no direct application API removal or changes to date parsing, RSS/Atom fields, sanitization, relative links, or feed entry shape. Classification: **no apparent public API incompatibility in release notes; parser behavior requires functional verification** because the underlying SGML implementation changes. No security fix is explicitly identified in these brief release notes; that is not evidence of no security changes or vulnerabilities.

`news/fetcher.py` calls `feedparser.parse(feed_url)`, handles parser warnings (`bozo`) with and without entries, iterates `entries`, and reads title, summary, link, source publisher, published/updated text and parsed dates. It filters freshness, normalizes HTML/entities/whitespace, drops missing title/link, and builds `NewsArticle`. No version-specific assumption is evident from source. The parser upgrade could affect malformed HTML/XML recovery, warnings, encodings, and parsed fields even if the public API remains stable. Likely no application-source change is needed, but this is **NOT VERIFIED** until real parser integration tests compare user-relevant outputs.

### Existing regression gap

The earlier D.3.3.3.1A inventory estimated 11 test functions in `tests/test_fetcher.py`; direct inspection and collection in D.3.3.3.1B established the actual inventory is 12 functions and 12 cases, all patching `news.fetcher.feedparser.parse`. They cover mocked interaction and app-side transformations, not real parsing. Repository-wide search found no other application tests executing real Feedparser parsing. There were no real RSS/Atom fixture, malformed-feed, encoding, or parser sanitization tests. Thus the passing 697-case Linux suite did not establish compatibility with Feedparser 6.0.13/6.0.14.

## 9. Proposed parser baseline (separate D.3.3.3.1B)

Before changing dependencies, add deterministic tests against the existing installed `feedparser==6.0.12` and `sgmllib3k==1.0.0`; do not contact live endpoints. Keep short inline XML fixtures, or a small local fixture file set, under version control only after separate authorization.

| Direct parser contract cases | Application integration cases |
| --- | --- |
| RSS 2.0 and Atom valid feeds; multiple and empty entries; missing title/description/link; RSS description; Atom summary/content; publisher/source metadata; published/updated/invalid dates; malformed XML and `bozo`; HTML entities and embedded HTML; Unicode and UTF-8; representative declared non-UTF-8 encoding; relative links. | Feedparser-produced objects through `_fetch_news`/public fetcher path: title/link filtering, summary normalization, publisher fallback, published/updated handling, freshness, parser-warning with/without entries, exception containment, output ordering and no outbound network. |

Direct tests should call the real parser with synthetic text/bytes (never a URL). Integration tests should bind the fetcher's configured source call to a wrapper that calls the original parser on the fixture bytes; they must not patch away parsing or use live RSS. Assert application-relevant normalized outputs, not private parser object internals. Separate expected upstream differences from regressions after the baseline is reviewed.

## 10. Proposed upgrade comparison testing

Use separate disposable environments for current 6.0.12 and selected candidate pair 6.0.14/2.1.0. Do not reuse or mutate the developer's current venv. First acquire and verify approved wheel artifacts under a later authorization; enforce no network during tests. Run the same parser contract and application integration cases on Linux CPython 3.12 and 3.14, then existing mocked fetcher tests, full application regression, `pip check`, and coverage. Preserve AI News behavior and Personal Finance isolation; compare only behavior promised by application contracts, not every upstream internal representation. No comparison test was executed here.

## 11. Strategy comparison and candidate recommendation

| Strategy | Advantages | Costs / unknowns | Assessment |
| --- | --- | --- | --- |
| A. Keep 6.0.12 and build sgmllib3k | Preserves existing pin and parser baseline | Old unmaintained sdist, no wheel/provenance, unknown build graph, custom isolated builder and wheel audit | Keep as fallback; avoid production VM build. Existing source-build design remains intact. |
| B. Use 6.0.13 + feedparser-sgmllib 1.0.0 | Removes sgmllib3k; published wheels and metadata support both target Python versions; provenance visible | First replacement release; Feedparser artifacts lack attestations; parser change untested; full closure unknown | Feasible test candidate, but 6.0.14 supersedes it and allows later 2.x versions. |
| C. Use 6.0.14 + feedparser-sgmllib 2.1.0 | Current stable Feedparser; replacement updated beyond 2.0.0; both artifacts publish compatible wheel tags; replacement has PyPI-displayed provenance | Feedparser artifacts lack provenance; range must be pinned for reproducibility; parser integration and complete resolver closure unverified | **Leading candidate for compatibility tests**, not an accepted dependency decision or artifact approval. |
| D. Newer stable than 6.0.14 | None identified at metadata retrieval; PyPI's current JSON still reports 6.0.14 | No newer stable candidate observed | Not applicable in this review; recheck in future authorized phase. |
| E. Vendor the required SGML compatibility source | Could make the compatibility implementation locally visible and avoid a package source build | Still requires source identity, license review, maintained fork/update policy, provenance, packaging and compatibility evidence; copied code can drift from upstream | No evidence supports this over the published replacement; introduces ongoing maintenance and review burden. |
| F. Replace Feedparser or remove the dependency | Could eliminate this parser dependency chain entirely | Requires a separate parser selection or implementation, broad RSS/Atom behavior and security review, and migration tests; replacement may introduce its own dependency/build graph | Not evaluated experimentally; retain as a future architectural alternative, not the current recommendation. |

No tested artifact or resolver output exists. The upgrade would likely avoid the custom sgmllib3k source build for this subgraph if the required official wheels are later acquired and verified. It does not resolve missing artifact hashes/provenance for Feedparser, full application closure, I1, egress, production resources, or installer activation. Candidate pair 6.0.14/2.1.0 is recommended only for separately authorized compatibility testing. A future manifest should consider explicitly pinning the replacement version rather than relying on Feedparser's range; that change requires separate authorization.

## 12. Decision gate

The candidate may advance to a formal dependency strategy decision only after:

- candidate Feedparser is stable and not yanked (metadata currently satisfies this);
- Python requirements and classifiers permit CPython 3.12/3.14 (metadata currently satisfies this);
- the affected subgraph has official wheel candidates and removes sgmllib3k (metadata currently supports this, not an installation test);
- no replacement source-build requirement is identified (no source build is implied by metadata, but actual approved wheel consumption and full closure are not tested);
- license policy review accepts BSD-2-Clause and PSF-2.0 (not approved here);
- no unacceptable security finding is identified (not established by empty PyPI vulnerability lists);
- app API compatibility appears feasible (no release-note API break seen; parser tests remain absent);
- real parser and full regression comparison passes on both Linux runtimes;
- dependency versions, artifact hashes, provenance, and rollback are documented.

Several criteria remain unverified. Metadata feasibility is not dependency approval. Do not mark the source-build fallback unnecessary until a strategy decision is formally accepted.

## 13. Proposed phases and fallback

**Upgrade path, not authorized by this review:**

1. **D.3.3.3.1B — Real parser integration regression baseline:** implement and pass the synthetic current-version parser contract tests.
2. **D.3.3.3.1C — Dependency strategy decision:** review baseline, current metadata, license/security policy, and choose upgrade versus source-build fallback.
3. **D.3.3.3-U.1 — Candidate artifact acquisition and verification:** separately acquire official candidate wheels, verify published and independently computed digests/provenance; no installation approval implied.
4. **D.3.3.3-U.2 — Isolated candidate compatibility testing:** install only verified wheels in disposable Linux CPython 3.12/3.14 environments, run parser comparison and regressions.
5. **D.3.3.3-U.3 — Controlled runtime manifest update:** separately authorize exact Feedparser/replacement pins and documentation; preserve rollback.
6. **D.3.3.3-U.4 — Full local and hosted Linux regression:** verify complete suite, zero-skip/JUnit gates, static checks and disabled deployment.
7. **D.3.3.3-U.V — Formal dependency migration acceptance:** scope acceptance to verified artifacts, dependency closure and behavior.

Until 3.3.3.1C formally selects the upgrade, preserve the source-build fallback subdivisions: D.3.3.3.2 controlled source acquisition/identity, .3 isolated wheel build, .4 wheel integrity/compatibility, .5 offline artifact integration, and D.3.3.3-V acceptance. Neither path can activate an artifact source before I1 and all mandatory operational prerequisites are satisfied.

## 14. Blockers, limits, and approvals

**I1 remains OPEN — mandatory before artifact-source activation or real candidate installation.** The aggregate 960-second preparation deadline is not implemented. A Feedparser upgrade does not resolve aggregate deadline accounting or any operational gate.

Still required: full Linux dependency resolution, complete artifact inventory, independently verified hashes and provenance, OS-level installer egress enforcement, production resource and Oracle VM compatibility validation, dependency integrity, persistent metadata transition, shared configuration validation, release activation, rollback/recovery, orchestration, and production readiness. No artifact was downloaded; no installed dependency or application behavior changed; no parser test was executed; no Linux resolver run was performed. Wheel filename and package metadata are not contents inspection or compatibility testing. All supplied hashes are published values, not independently checked values.

## 15. Required approvals and recommendation

This phase authorizes no dependency upgrade, artifact acquisition, installation, source build, manifest edit, candidate installer enablement, or production operation. The existing [controlled source-build exception design](CONTROLLED_SOURCE_BUILD_EXCEPTION_DESIGN.md) remains the fallback and must not be removed or marked unnecessary yet.

**Recommendation:** separately authorize **D.3.3.3.1B — Real Parser Integration Regression Baseline** against the current installed 6.0.12/1.0.0 pair. Then review the candidate pair 6.0.14/2.1.0 in D.3.3.3.1C before choosing a path. The 6.0.14/2.1.0 pair is metadata-feasible and the strongest candidate found, but it is not approved or operationally ready.

## D.3.3.3.1B — real parser baseline result

D.3.3.3.1B added 17 portable cases in `tests/test_feedparser_contract.py` and `tests/test_fetcher_integration.py`, with two shared synthetic XML fixtures under `tests/fixtures/feeds/`. The installed Feedparser 6.0.12 / sgmllib3k 1.0.0 parser was exercised directly on bytes and through the unmodified fetcher on local fixture paths. Both focused modules passed independently and together twice on Windows Python 3.14.5; the full Windows suite is now 714 cases (535 passed, 179 existing skips, zero failures). This is not Linux or Python 3.12 runtime evidence. Full behavior and coverage results are recorded in [the integration baseline](FEEDPARSER_INTEGRATION_REGRESSION_BASELINE.md).

The tests confirm the current RSS/Atom fields, malformed recovery, encoding, date and application normalization behavior; they also expose Feedparser's deprecation warnings for its `updated` compatibility aliases on invalid-date entries. No application defect requiring production changes was established. The candidate pair 6.0.14/2.1.0 remains untested, unauthorized, and unapproved. The next proposed gate is a separately reviewed D.3.3.3.1B baseline followed by **D.3.3.3.1C — Dependency Strategy Decision**. Preserve the source-build fallback until that decision. I1 remains **OPEN — mandatory before artifact-source activation or real candidate installation**.
