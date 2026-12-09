# Emergency workflow engineering review

## Root causes and changes

| Problem | Root cause and fix |
| --- | --- |
| Spreading indoor smoke could receive a moderate rating | Urgency depended on a short list of major danger phrases and Gemini's explicit flags. Policy IN-2.0 evaluates hazard and escalation signals together, preserves danger when a report contains reassurance, considers negation and temporal framing, and presents five named severity levels. |
| Advice arrived late and was often generic | The result rendered its safety checklist below the summary and evidence. Sourced actions and the 112 link are now first. A bounded text-triage request can display policy actions while Gemini and applicable source checking run. |
| Context went missing and clarification repeated itself | Model output could omit a working lift or reassurance. The extraction prompt now requests these as distinct grounded evidence and the server fills gaps with bounded excerpts. Curated questions replace the model's free-form question list. Answers preserve report versions, require private ownership and reassess urgency without erasing earlier danger signals. |
| Private emergencies showed unrelated external alerts | The report workflow attempted SACHET regardless of incident type. It now uses SACHET for location-bearing weather and flood reports and forwarded claims. Household hazards lean on reported evidence and published protocols. |
| Results required scrolling and navigation could collide | Results now start with severity and actions, followed by one clarification, then evidence. The evidence list remains accessible alongside a selectable relationship view. Navigation wraps at intermediate widths. Connection text describes the browser signal. |
| Input cleanup was inconvenient | Text, images and audio retain independent controls. Clear all resets the input form. The browser rejects unsupported file extensions early and the server still validates attachment signatures and bounds. |

Sources used by the policy are linked beside their actions. The India contact is sourced independently of the fire and first-aid guidance. [India ERSS](https://www.mha.gov.in/emergency-response-support-system-erss) · [London Fire Brigade](https://www.london-fire.gov.uk/safety/the-home/escape-plan/escape-plan-blocks-of-flats) · [NDMA SACHET](https://sachet.ndma.gov.in/CapFeed)

## Implementation and operation

Backend changes are in `backend/app/safety.py`, `decision.py`, `fallback.py`, `models.py`, `workflow.py`, `main.py`, and the extraction prompt. Frontend changes are in `frontend/src/App.tsx`, `ResultView.tsx`, `api.ts` and `styles.css`. Regressions are covered in the backend test suite and the Playwright workspace tests. Existing report correction and deletion, packet preview and export, phone links, forwarded-claim checking, offline guidance and the simulated operations workspace retain their existing entry points.

From the project folder in PowerShell, with dependencies installed:

```powershell
Push-Location frontend
npm.cmd run build
Pop-Location
.\.venv\Scripts\python.exe -m backend.app
```

Open [the local app](http://127.0.0.1:8000/). Existing local settings continue to apply. No environment variables are required for this update. A saved result from policy IN-1.0 retains its historical assessment until the user corrects or retries it.

## Judge demonstration

1. Start a smoke scenario using synthetic wording and show the sourced early guidance, critical severity, and conditional stairway advice.
2. Open the evidence graph and highlight the distinction between a working lift and a safe escape route. Answer **Not sure** and show the version change and persistent immediate actions.
3. Check a forwarded claim and compare its verification status to the household report. Preview a redacted action packet.
4. Show the clearly marked operations demo and the offline safety page.

## Verification

- Ruff and mypy passed. The backend suite passed 83 tests with 90% statement coverage, including simulated provider outages, negation and timing, smoke escalation, follow-up versions, and image-only and audio-only intake with a provider fixture.
- The frontend production build, three frontend unit tests, and seven Chromium workflows passed. The browser checks covered six viewport widths, attachment removal, offline startup, and the synthetic operations workflow.
- A synthetic smoke report passed through the running local HTTP API with real Gemini 3.5 Flash-Lite. It returned fire, critical severity, three evidence entries, and an external warning check marked not applicable. Live media interpretation, separate browser zoom and landscape runs, and a manual assistive-technology pass were not run.

## Limits

- Safety categorization remains a prototype. The deterministic rules cover common concepts and selected multilingual signals. Clinical decisions, authoritative routing, and real dispatch are outside the prototype.
- SACHET live retrieval from this machine previously timed out or returned HTML. Its XML behavior is covered by fixtures. The app has no independent live facility directory or second official weather service.
- The evidence relationship view connects the report's sources, evidence and assessment. It does not claim unverified causal links between individual evidence points and actions.
- A structured clarification can change the assessment and guidance while retaining prior evidence. Use a report correction for a new full extraction and official-warning lookup.
- The Cloud Run project still needs organizer-funded billing. Device media capture, video, live dispatch and expert safety validation are outstanding.
