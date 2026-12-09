# JANRAKSHA AI

**From distress to direction.** An India-first emergency information prototype for the PromptWars fictional Odisha flood exercise.

JANRAKSHA turns a distress message, photo or PCM WAV recording into a structured incident using Gemini. It links claims to evidence, checks whether an official area warning can support them and selects safety steps from versioned policy. The citizen workspace also checks forwarded messages. The fictional operations workspace supports review, duplicate linking, coverage signals, shelter reservations, capacity release and situation report export.

**For an immediate emergency in India, call 112.** The prototype is unmonitored and has no dispatch connection. Use fictional inputs.

## Start here

1. Follow the [Windows beginner runbook](docs/BEGINNER_RUNBOOK.md) to install dependencies and start the backend.
2. Open [the local workspace](http://127.0.0.1:8000). Choose **Rising floodwater**, **Waterlogged road** or **Dam collapse rumour**. Expand **More scenarios** for conflicting accounts and relief coordination.
3. Connect Gemini privately after confirming quota. Run the fictional provider smoke test.
4. Use the [deployment runbook](DEPLOYMENT.md) after checking credits and authorizing the cloud project.

## What the workspace does

- **Citizen reporting** accepts combined text, JPEG/PNG and PCM WAV. The form offers automatic language detection and English, Hindi, Odia, Bengali and Hinglish hints.
- **Evidence Passport** shows attribution, excerpts, the source and check times, status, geography and reasoning. The official integration samples the public NDMA SACHET All-India RSS index and consumes CAP documents using fixed provider endpoints.
- **Provider outages** keep a clearly identified, rules-based text result with exact excerpts, reported landmarks, hazard triage and sourced safety guidance. Photo and audio interpretation requires Gemini. The public NDMA feed requires no application key.
- **Safety** keeps urgency independent of corroboration. The call link and guidance work during provider failures. The offline page is cached after a first connected visit.
- **Sharing** previews a redacted packet before copy, print, JSON download or device sharing. Opening a share target cannot establish delivery.
- **Synthetic operations** uses fictional data and tab-local actions. Real operator endpoints deny access.

## Engineering and status

```mermaid
flowchart LR
    Web["React citizen workspace"] --> API["FastAPI · private session and consent"]
    API --> Gemini["Gemini · structured extraction"]
    API --> Alerts["NDMA SACHET · RSS and CAP"]
    Gemini --> Checks["Server-side provenance and safety policy"]
    Alerts --> Checks
    Checks --> Store["SQLite locally · Firestore on Cloud Run"]
    Checks --> Output["Evidence Passport and redacted packet"]
    Demo["Synthetic exercise"] --> Web
```

The configurable default is Gemini 3.5 Flash-Lite. The configured model, integration results, available deployment and remaining release gates are documented in [BUILD_STATE](BUILD_STATE.md), [TEST_REPORT](TEST_REPORT.md) and [REQUIREMENTS](REQUIREMENTS.md).

The current workspace uses React, TypeScript, Vite, Lucide, FastAPI, Pydantic and the Google GenAI SDK. The Dockerfile serves the production UI and APIs on the same origin. See [architecture](ARCHITECTURE.md), [security](SECURITY.md), [synthetic evaluation](docs/EVALUATION.md) and [demo script](docs/DEMO_SCRIPT.md).

Potential pilot uses include district control-room intake, municipal hazard triage and NGO relief tracking. A monitored pilot requires separately authorized identity and operations, independently reviewed safety policy, privacy evaluation, accessibility testing and reliability measurements. The current application demonstrates the workflow with fictional data.

## Reference and attribution

- [India Emergency Response Support System](https://www.mha.gov.in/emergency-response-support-system-erss)
- [Ministry of Home Affairs urban flood guidance](https://dgfscdhg.gov.in/urban-floods)
- [NDMA SACHET subscriptions](https://sachet.ndma.gov.in/CapFeed) and [CAP integration guide](https://sachet.ndma.gov.in/docs/Integration_Guide_For_Agencies.pdf)
- [Gemini structured output](https://ai.google.dev/gemini-api/docs/structured-output) and the [Gemini 3.5 Flash-Lite model](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite)
- The code and fictional illustration are original to this project. The icon library is [Lucide](https://lucide.dev/license). Dependencies retain their respective licenses. See [LICENSE](LICENSE).
