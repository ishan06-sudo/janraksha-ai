# Build state

**Current checkpoint** · The local build runs safety policy IN-3.1. Hazard assessments use grounded evidence, preserve uncertainty and report specific actions. Follow-up answers can change severity and guidance. See the [enhancement report](docs/PRODUCT_ENHANCEMENT.md) for verification and release gates.

**Implemented** · Citizen text/media intake, private sessions, Gemini SDK integration, deterministic priority and sourced guidance, NDMA CAP adapter and outage support, Evidence Passport, contradiction and forwarded-message flows, redacted sharing, static offline page, and five synthetic scenarios with an in-browser operations simulation.

**External gates** · The signed-in Cloud Console confirmed project `janraksha-ai` exists and has no linked billing account. The project needs an organizer-funded billing account and credit verification before deployment. Secret Manager, Firestore and verification of the deployed revision remain pending. The local app verified live SACHET CAP retrieval using the public index and linked CAP XML. The public feed requires no API key.

See [TEST_REPORT](TEST_REPORT.md) for verification evidence, [REQUIREMENTS](REQUIREMENTS.md) for deferrals and [HANDOFF](HANDOFF.md) for transfer.
