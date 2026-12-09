# JANRAKSHA AI product enhancement

## IN-3.1 reliability and safety fix

- **Gemini.** The earlier request logs recorded the app response and duration. The provider exception was reduced to an upstream category, so those logs cannot recover the exact Google status or cause. Fresh live text and mixed text/photo requests succeeded with the existing configuration. The adapter now records safe failure metadata including HTTP status, elapsed time and reason. It retries HTTP 500, 502, 503 and 504 within an overall deadline. Credentials, raw reports and provider bodies stay out of the logs.
- **SACHET.** The official RSS URL returned a rendered HTML index even with an XML Accept header. The CAP links inside it returned XML. The adapter now accepts the recognized index for link discovery, validates the origin and identifier, and parses the linked CAP documents for alerts. A live request through the app returned 10 active alert entries from its bounded sample. HTML index text never verifies a claim. This remains an area-warning service with incomplete coverage of individual incidents. [SACHET subscription page](https://sachet.ndma.gov.in/CapFeed) · [CAP integration guide](https://sachet.ndma.gov.in/docs/Integration_Guide_For_Agencies.pdf)
- **Safety and fallback.** Wires in water, breathing symptoms, vulnerable occupants exposed to rising water, and obstructed routes now have separate assessments. Rising water alone is high severity. Evidence of exposed occupants with an obstructed escape route can raise it to critical. The same assessment applies to local and Gemini results. Evidence retains attribution and negation, including when a Gemini excerpt quotes only part of a sentence. The local summary preserves reported context and uncertainty. Language detection covers English, Hindi, Odia, Bengali and common Hinglish cues. Resource cards distinguish reported needs from available facilities.
- **Result screen.** What you should do now places the applicable answer and 112 action first. Retry analysis appears with the provider message. The graph shows excerpts and status, with severity indicated by both text and colour. Follow-up answers can add evidence-linked actions and skip questions answered in the report.
- **Regression checks.** 97 backend tests passed with 91% statement coverage. Ruff, mypy, TypeScript and the production build passed, along with three frontend unit tests and eight Chromium flows. The browser flows used local fallback and simulated data. Live Gemini and SACHET checks ran separately.

The earlier checkpoint is described below for comparison. The latest live SACHET test supersedes the older format-failure result.

## Before and after

| Before | After |
| --- | --- |
| One category selected the action checklist. Another hazard could influence urgency without receiving its own guidance. | Grounded excerpts support separate hazards and severity levels. The overall assessment uses the most urgent signal. Compatibility rules suppress ordinary stairway advice when floodwater, electricity or a reported obstruction may affect escape. |
| Results showed a summary and general questions. | Supported safety questions about evacuation, floodwater, electricity, medical help and supplies receive direct policy-based answers. The next question accounts for existing evidence and saved answers. |
| Follow-ups could save a clarification. Corrections replaced the report. | Follow-up answers regenerate actions. An append operation combines previous and new evidence, retains stronger danger signals, and records a new timeline version. Corrections still support replacing a mistaken report. |
| The evidence view listed sources and claims separately. | The interactive graph draws recorded connections among sources, excerpts, hazards, actions and resource types. Nodes can be opened, filtered by hazard, scrolled and resized. The Evidence Passport retains detailed provenance. |
| Verification showed a feed label. | Verification explains network, response format and upstream failures. Area warnings show issuer, scope and validity. Relevant results link to official weather information and distinguish it from the checked CAP sample. |
| Copying a redacted packet was the main sharing option. | The redacted packet includes hazard types. A separate handover preview lets the reporter explicitly include their reported location and copy what to tell a call handler. |

The existing React/FastAPI architecture, private report storage with expiration, deletion, Gemini structured extraction, emergency number, synthetic scenarios, forwarded-warning checks, offline cache and operations simulation are preserved. Input language labels use full language names. The offline page includes Hindi and English safety guidance. Selected files get local previews and can still be cleared independently. The simulated operations queue supports search, severity and review-status filters.

## Files and security

- `backend/app/hazards.py` defines grounded hazard detection, count uncertainty, safety constraints and action selection. `decision.py`, `models.py` and `extraction_prompt.txt` integrate typed evidence, assessments and follow-ups.
- `backend/app/main.py` and `workflow.py` add the append endpoint. It uses the existing private session, CSRF, idempotency and optimistic version checks. Append preserves evidence and uses distinct IDs across versions. Attachment playback uses browser-local object URLs permitted by the content security policy.
- `frontend/src/EvidenceGraph.tsx`, `ResultView.tsx`, `api.ts`, `App.tsx` and `styles.css` implement the result views, graph, safe sharing and report editing. `Operations.tsx` adds the exercise queue filters. `frontend/public/offline.html` and `sw.js` refresh public offline guidance.
- `backend/tests/test_safety_review.py` and `frontend/tests/e2e/workspace.spec.ts` cover hazard combinations, hypothetical mentions, blocked-route answers, concurrent version checks, graph filters and timeline persistence.

Gemini proposes structured claims. Server policy chooses actions and uses excerpts matched to an attributed source. The scope of a matching public alert is the warning area. Public packet generation omits private locations and evidence excerpts. Previewing or copying the emergency handover does not send it to responders. Live operator access remains disabled.

## Local run

From the repository on Windows, with Python 3.14 and Node.js installed:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.lock
npm --prefix frontend ci
npm --prefix frontend run build
.\.venv\Scripts\python.exe -m backend.app
```

Open [the local app](http://127.0.0.1:8000/). The existing ignored `.env` keeps the server-side `GEMINI_API_KEY` private. No new variables are required. The public NDMA SACHET feed uses no key. Set `OFFICIAL_ALERTS=0` in a separate process to exercise deliberate source degradation. Leave cloud credentials and deployment variables in their existing configuration. See [deployment](../DEPLOYMENT.md).

## Demo

1. Submit a fictional report about dense smoke in a corridor, a flooded stairwell, a sparking outlet, a person with difficulty breathing and about 10 occupants. Ask whether to use the stairs.
2. Check individual hazard severities, the direct answer, and the emergency action order. Filter the graph to one hazard and inspect its supporting evidence.
3. Answer the next question from the supplied facts, then add a separate update about a drinking-water need. Reopen the report and check its timeline.
4. Preview the public action packet and the private emergency handover. Open the operations exercise or offline guidance for the supporting workflows.

## Verification and release gates

- `python -m pytest --cov=backend.app` passed 87 tests with 91% statement coverage. `python -m ruff check backend scripts` and `python -m mypy backend/app` passed. The production build, three Vitest cases and eight Chromium flows passed. The browser suite used a separate instance with external services disabled.
- Live Gemini requests used fictional content. Gemini returned valid structured text, attributed image observations to a fictional photo, and returned audio transcript evidence for a synthesized WAV. A temporary upstream failure on an earlier request triggered the local text pipeline. The mixed report still produced critical fire, electrical and medical assessments, high flood severity, and a preserved approximate count.
- The NDMA RSS URL returned HTML where the adapter expected XML. The app displayed the format failure and official portal link. Live CAP retrieval remains a release gate. IMD links are for manual checking. An independently integrated live IMD or CWC data adapter remains pending. [NDMA agency integration guide](https://sachet.ndma.gov.in/docs/Integration_Guide_For_Agencies.pdf) · [India Meteorological Department](https://mausam.imd.gov.in/)
- Resource recommendations refer to response types and sources. Local facilities, availability and safe routes require a verified local directory. The timeline records version-level summaries. A detailed historical comparison view and complete multilingual result translation remain pending.
- The production entry JavaScript was 85.46 kB gzipped and the lazy-loaded operations bundle was 3.73 kB gzipped. A live text-plus-photo analysis took 8.8 seconds end to end in the local server log. No before-and-after latency benchmark was run.
- A previous signed-in Cloud Console check found the project `janraksha-ai` without linked billing. Deployment and verification of a public Cloud Run revision remain pending. [Google Cloud billing setup](https://docs.cloud.google.com/billing/docs/how-to/modify-project)
