# Build state

**Current checkpoint** · The local build runs safety policy IN-3.0. It retains multiple hazards with separate severities, prioritizes compatible actions, and reassesses private reports when answers or new evidence are added. See the [enhancement report](docs/PRODUCT_ENHANCEMENT.md) for verification and release gates.

**Implemented** · Citizen text/media intake, private sessions, Gemini SDK integration, deterministic priority and sourced guidance, NDMA CAP adapter and outage support, Evidence Passport, contradiction and forwarded-message flows, redacted sharing, static offline page, and five synthetic scenarios with an in-browser operations simulation.

**External gates** · The signed-in Cloud Console confirmed project `janraksha-ai` exists and has no linked billing account. The project needs an organizer-funded billing account and credit verification before deployment. Secret Manager, Firestore, live CAP retrieval and verification of the deployed revision remain pending. Public GitHub access and manual submission remain separate. The public SACHET feed requires no API key. Local requests either timed out or returned HTML instead of the expected feed.

See [TEST_REPORT](TEST_REPORT.md) for verification evidence, [REQUIREMENTS](REQUIREMENTS.md) for deferrals and [HANDOFF](HANDOFF.md) for transfer.
