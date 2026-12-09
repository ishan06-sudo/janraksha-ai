# Build state

**Current checkpoint** · The local build runs safety policy IN-2.0. Contextual escalation, immediate sourced actions, versioned follow-up answers and the selectable evidence view work on the updated reporting path. A live Gemini smoke report and the local test matrix passed. See the [engineering review](docs/ENGINEERING_REVIEW.md).

**Implemented** · Citizen text/media intake, private sessions, Gemini SDK integration, deterministic priority and sourced guidance, NDMA CAP adapter and outage support, Evidence Passport, contradiction and forwarded-message flows, redacted sharing, static offline page, and five synthetic scenarios with an in-browser operations simulation.

**External gates** · The signed-in Cloud Console confirmed project `janraksha-ai` exists and has no linked billing account. The project needs an organizer-funded billing account and credit verification before deployment. Secret Manager, Firestore, live CAP retrieval and verification of the deployed revision remain pending. Public GitHub access and manual submission remain separate. The public SACHET feed requires no API key. Local requests either timed out or returned HTML instead of the expected feed.

See [TEST_REPORT](TEST_REPORT.md) for verification evidence, [REQUIREMENTS](REQUIREMENTS.md) for deferrals and [HANDOFF](HANDOFF.md) for transfer.
