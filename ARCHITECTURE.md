# Architecture

A same-origin modular monolith. `frontend/src/App.tsx` owns the citizen navigation and intake. A lazy-loaded module owns the browser-local exercise, including human review and simulated reservations. The service worker caches a small emergency guidance shell. Private requests bypass the cache.

- `main.py` bounds JSON input, enforces private session and CSRF checks, exposes versioned endpoints and serves the compiled app.
- `media.py` validates one JPEG/PNG and one PCM WAV, strips metadata and normalizes bytes before analysis.
- `gemini.py` makes a bounded structured-output request through the Google SDK. The version-controlled prompt has no tools. Provider output is validated against the strict extraction schema.
- `alerts.py` samples up to twelve IDs from the public RSS index and checks CAP documents at a fixed HTTPS origin. It caches public XML and sends ETags when present. Test, expired or unsuitable CAP documents cannot establish corroboration. Reference-based cancellation handling applies to the sampled documents.
- `decision.py` checks provenance and matches current official warnings to scope, hazard and time. Forward checks require an explicitly supplied warning date. Exact scope matching is deliberately conservative. An official warning is recorded separately from the reporter's statement.
- `workflow.py` binds source replacement, idempotency and AI quota reservation to session ownership. One report document owns the current result and two prior structured versions. Correcting a report requires the full replacement input and rechecks the evidence. The original uploads are transient.
- `store.py` implements bounded keyed reads and transactional changes. SQLite supports development and isolated tests. Production requires Firestore. The Firestore collection stores authenticated record IDs, JSON payload and TTL timestamp. Transactions guard quota and incident changes. Reports are hidden after signed session expiry and configured TTL purges them.
- A short processing lease keeps duplicate retries from initiating simultaneous work for the same accepted operation. A process death between an external AI request and the result write can consume quota twice after lease expiry. Abandoned requests never create confirmation of delivery.
- Reports can be opened, corrected/retried, exported or removed within the owning session. The API denies real operator routes. Demo data is generated from static fixtures and never enters the citizen repository.

Endpoint families include `/api/v1/session`, `incidents/analyze`, `incidents/{id}`, `incidents/{id}/clarifications`, `incidents/{id}/retry`, `incidents/{id}/action-packet`, `official-alerts`, `misinformation/check`, `system/status` and `demo/scenarios`. Health routes distinguish the process and persistence readiness.
