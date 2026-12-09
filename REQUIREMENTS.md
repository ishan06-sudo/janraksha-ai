# Requirement traceability

| Priority | Requirement | Implementation and verification |
| --- | --- | --- |
| P0 | Accessible responsive citizen reporting, consent and Call 112 | React citizen workspace, static fallback and local browser checks |
| P0 | Real Gemini and strict extraction | Live Gemini 3.5 Flash-Lite processed the Patia Square report. The server owns schema version and validates extracted fields. A rules-based text fallback is visibly labeled |
| P0 | Claim provenance, independent verification, urgency and safety | Evidence Passport, fixed official CAP adapter, exact warning scope and separate policy. Local deterministic checks use synthetic inputs |
| P0 | Persistence, session isolation and cost controls | Local SQLite verification, Firestore adapter, private sessions, transactional quota and idempotency. Cloud Firestore verification pending |
| P0 | Official source and outage | Public NDMA integration requires no API key. ETag, active interval, update, cancellation and partial results are covered with fixtures. The direct connection timed out. Reconfirm live retrieval from the deployment network |
| P0 | Cloud Run and public delivery | Container, deployment guide and source checks. Authorized deployment and confirmed public main are external gates |
| P1 | Combined text/image/audio, support for mixed language | JPEG/PNG and PCM WAV upload plus Gemini multilingual hints. Local combined upload test uses a fixture. Live modality and multilingual evaluation pending |
| P1 | Misinformation, contradictions and action packet | Forward workflow, provenance-backed conflicts, source comparison, redacted preview/copy/print/share/JSON |
| P1 | Isolated demo and related reports | Five fictional scenarios including outage. Browser-only exercise links or separates related reports, with audit and export |
| P2 | Coverage signals and resource coordination | Synthetic list and simulated capacity constraints with explicit approval and release, fictional coverage areas |
| P2 | Real operator auth, tenant scoping, durable resource assignments | Deferred. Real endpoints deny access |
| P3 | Offline, translated UI, maps and field readiness | Static offline guidance implemented. Full translated UI, live map, offline drafting, camera/mic capture, device read-aloud and jurisdiction config deferred |

Also pending before submission are an actual public URL, exact remote branch and size checks, and confirmation of the exact event's supplementary tool rules. No official submission is automated.
