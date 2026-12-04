# Repository engineering instructions

<!-- postman-cli:installation:start -->
Postman CLI is installed on this device, and can be used for API Engineering work.
<!-- postman-cli:installation:end -->

## Before implementation

- Read this file, [architecture](docs/ARCHITECTURE.md), [requirements](docs/REQUIREMENTS.md), [decisions](docs/DECISIONS.md), [roadmap](docs/ROADMAP.md), [project status](docs/PROJECT_STATUS.md), and the relevant [module documentation](docs/modules/).
- Check the Git working tree, preserve unrelated user changes, and inspect the existing implementation before editing.
- Identify affected components, callers, and tests.

## Engineering standards

- Follow existing conventions, use complete Python type annotations, and maintain strict mypy compatibility. Follow the repository's Ruff and Black settings.
- Prefer simple, maintainable designs. Apply SOLID principles and dependency injection where they improve the code. Keep domain logic separate from infrastructure. Avoid unnecessary abstractions and dependencies.
- Use immutable domain models where appropriate, Decimal for financial calculations, and timezone-aware datetimes.
- Keep credentials out of code and sensitive information out of logs.

## Implementation

- Implement the approved scope, preserve existing functionality and backward compatibility, and obtain explicit approval for any compatibility change.
- Keep unrelated refactoring out of the change. Add or update tests for new functionality and mock external APIs and infrastructure in unit tests.
- Isolate failures across application modules where practical. Obtain explicit approval before modifying production infrastructure.
- Treat `python -m app.main` as a live command capable of external delivery.

## Validation

Use the project virtual environment interpreter explicitly for local Python validation, even when the environment is activated. From the repository root on Windows, run the applicable commands below. On Linux use `.venv/bin/python`.

```text
.venv\Scripts\python.exe -m ruff check .
.venv\Scripts\python.exe -m black --check .
.venv\Scripts\python.exe -m mypy .
.venv\Scripts\python.exe -m pytest
.venv\Scripts\python.exe -m pytest --cov=. --cov-report=term-missing
.venv\Scripts\python.exe -m pip check
git diff --check
```

Use the same interpreter with `-m pip` for authorized dependency installation. Use synthetic settings and mocked external services for unit testing. Set `COVERAGE_FILE` to a temporary path for local coverage runs to preserve the tracked `.coverage` file. Report failures and distinguish pre-existing issues from regressions.

## After implementation

- Update [project status](docs/PROJECT_STATUS.md) and relevant module documentation.
- Record explicitly approved architectural decisions in [the decision register](docs/DECISIONS.md).
- Report created and modified files, test results and coverage, blockers, remaining technical debt, and deviations from approved requirements.
- Commit or push only with explicit approval.
