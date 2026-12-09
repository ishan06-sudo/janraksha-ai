# Verification report

The latest emergency-workflow regression results are recorded in the [engineering review](docs/ENGINEERING_REVIEW.md). The table below preserves the earlier Gemini and deployment checkpoint evidence.

Local runs used Windows PowerShell, Python 3.14.4, Node 26.14.0 and installed Chrome. See [the Windows runbook](docs/BEGINNER_RUNBOOK.md) for reproduction.

| Check | Status | Evidence |
| --- | --- | --- |
| TypeScript and production build | PASS | `npm run build`. Main JavaScript ≈81 KB gzip and lazy operations module ≈3.5 KB gzip |
| Backend tests and coverage | PASS | `python -m pytest --cov=backend.app --cov-report=term-missing`. 66 cases, 91% overall statement coverage |
| Frontend unit tests | PASS | `npm test`. Three Vitest cases for resource reservation, report linking and redacted packet wording |
| Browser end-to-end | PASS | `npm run e2e`. Four Chromium flows against the local production build and API, including the Patia Square text fallback, 320 px layout, fixture outage, offline reload, private read and delete, and synthetic situation export |
| Accessibility | PASS for tested rules | Desktop reporting scan returned zero Axe violations for WCAG 2.0 A/AA and WCAG 2.1 AA tags. Assistive-technology review was not run |
| Consent, priority and expiry regressions | PASS | Numeric consent is rejected, explicit English negation does not trigger a matching danger phrase, and cached alerts are filtered by their active interval |
| Locked installs | PASS | `python -m pip check` reported no broken production requirements. `npm ci --offline` installed 60 locked packages from the local registry cache in a clean directory |
| Backend lint and static typing | PASS | Ruff passed and mypy reported no issues across 14 backend modules |
| Python dependency advisories | PASS | `python -m pip_audit --disable-pip --no-deps -r backend/requirements.lock` returned no known vulnerabilities |
| npm advisory audit | BLOCKED | Registry advisory DNS resolution failed on two attempts. The alternate OSV npm advisory request also failed to connect |
| Real Gemini | PASS | The private key passed model lookup. Live Gemini 3.5 Flash-Lite processed the Patia Square report through the local HTTP API and returned Flooding, the reported landmark, urgent assistance, five user-reported claims and three guidance entries. The schema version is now assigned by the server |
| Real NDMA feed | BLOCKED | NDMA publishes a public RSS/CAP feed without an application key. Direct Windows requests timed out or received HTML instead of the expected XML. Local CAP fixtures covered current and partial samples, ETags, update/cancellation, expiry, and Patia's district matching |
| Authorized Firestore and Cloud Run | BLOCKED | The signed-in Cloud Console confirmed that project `janraksha-ai` has no linked billing account. Cloud credit verification, provisioning and a deployed revision are pending |
| Public GitHub and submission | BLOCKED | No remote configured. Submission is manual |
| Local source and secret-pattern scan | PASS | `git diff --cached --check` and `python scripts/check_repo.py`. Working source is about 0.32 MB, with no matched credential patterns in working files, staged blobs or available history |
| Local fixture timing | PASS | 90 successful localhost requests to the flood demo across 1, 5 and 10 workers, 30 per group. Observed p50 was 15.4, 7.9 and 20.8 ms, with p95 of 27.7, 29.8 and 27.6 ms, respectively. This endpoint uses static fixtures |
| Independent safety audit and live load | NOT RUN | A production deployment, emulator, expert safety review and live workload test are pending |

Coverage excludes model quality, live provider behavior and Firestore runtime integration. The automated suite used test data. The requested real-model report was checked separately after the user configured the key. The 30-row [evaluation seed](fixtures/evaluation.tsv) is prepared for a larger authorized model evaluation.
