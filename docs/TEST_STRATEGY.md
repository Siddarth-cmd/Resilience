# Phase 5 quality gates

From the repository root create a Python 3.14 venv and install backend/requirements-test.lock. From an activated venv run:

```sh
python -m pip check
python -m compileall -q backend/app tests/backend
ruff check backend/app tests/backend
python -m pytest -q tests/backend --cov=backend/app --cov-report=term --cov-report=xml:docs/evidence/phase-05/backend-coverage.xml --junitxml=docs/evidence/phase-05/backend.xml
cd frontend
npm ci
npm run lint
npm run typecheck
npm test -- --coverage --reporter=default --reporter=junit --outputFile.junit=../docs/evidence/phase-05/frontend.xml
npm run build > ../docs/evidence/phase-05/build.txt
node node_modules/playwright-core/cli.js install webkit
E2E_EVIDENCE=../docs/evidence/phase-05 node phase4-smoke.mjs
```

On PowerShell set $env:E2E_EVIDENCE before running the Node command. Linux browser agents require WebKit system dependencies. Actual tests ran on Windows. Pytest uses temporary SQLite files. HTTP adapters use injected responses and exceptions; Trivy reads temporary JSON reports. The local file reader has file and parse error cases. Network authentication and connection errors apply to the three HTTP adapters. Installing httpx2 for Starlette's test client clears its deprecation warning while the application continues to use its pinned httpx.

Vitest mounts the React workspace with explicit fetch fixtures. The WebKit journey starts separate real Vite and FastAPI processes, removes external integration settings from the backend test environment and directs SQLite to temporary storage. It checks E01–E12 in one journey, including actual stop and restart. Future CI should stop immediately on any nonzero command exit. The failure-gate transcript shows a deliberately failing isolated pytest process returning 1, then the permanent suite passing.

Security review included tracked files, ignore behavior, common key/token signatures and OpenAPI verbs. No files were tracked, the ignore probes succeeded and no matching private key or provider-token signatures were found in inspected source. Infrastructure routes read data only. This is a scoped source review. The chart and browser entrypoint have no Vitest line coverage. WebKit covers the native workspace, while live external service validation remains assigned to later phases.
