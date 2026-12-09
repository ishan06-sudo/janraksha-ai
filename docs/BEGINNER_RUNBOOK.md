# Start JANRAKSHA AI on Windows

Use **Windows PowerShell** or the **PowerShell terminal in Antigravity**. Open the project folder that contains `README.md`, `Dockerfile`, `frontend` and `backend`. If starting from the source archive, extract it into a new folder to preserve any existing repository or private `.env`.

## Start a local demo

Check tools from that folder.

```powershell
python --version
node --version
npm.cmd --version
git --version
```

Use Python 3.14 and Node 24 or compatible newer Node. The local app was built with Windows PowerShell and npm. Install missing tools from the [Python](https://www.python.org/downloads/), [Node](https://nodejs.org/en/download) or [Git](https://git-scm.com/downloads/win) download sites.

Install the locked Python dependencies in an isolated environment. The explicit executable avoids changing PowerShell's script execution policy.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.lock -r backend/requirements-dev.lock
```

Build the browser UI and start the same-origin service.

```powershell
Push-Location frontend
npm.cmd ci
npm.cmd run build
Pop-Location
.\.venv\Scripts\python.exe -m backend.app
```

Expected output includes `Uvicorn running on http://127.0.0.1:8000`. Keep this terminal open. Open [the local app](http://127.0.0.1:8000) and click **Rising floodwater**. Use Ctrl+C in the server terminal to stop it. For another command while serving, use a second PowerShell terminal in the same project folder. If port 8000 is busy, set `$env:PORT='8010'` and use the corresponding URL.

The first local start creates an ignored SQLite database and private session-signing file under `.data`. The fictional demo requires no credentials. When Gemini is unavailable, a text report can still show a labeled local analysis with exact excerpts and safety guidance. Gemini is required to interpret photo and audio attachments.

## Connect the organizer Gemini key

Stop the service. In the project folder, create `.env` from the example only if none exists.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad.exe .env
```

Paste the key after `GEMINI_API_KEY=` in the editor, save and close it. Keep the key out of chat, screenshots, Git and shell history. The configurable model defaults to `gemini-3.5-flash-lite`. Confirm quota and model availability with the organizer before using the key.

Run one fictional provider check in the project root after approving the quota use.

```powershell
.\.venv\Scripts\python.exe -m scripts.smoke_gemini
```

Expected output is the model, schema version, category and claim count. If it returns an unavailable message, check the configured model, account quota and connection privately. Start the app again and submit a fictional test report through **Analyze & verify**.

If you already have a report open that says Gemini is unavailable, refresh the page after restarting and choose **Retry analysis**. Paste the original report into the form if the browser no longer has it. Under **Trust centre**, **Check official alert feed** checks the public SACHET feed without an API key.

## Validate locally

```powershell
.\.venv\Scripts\python.exe -m ruff check backend scripts
.\.venv\Scripts\python.exe -m mypy backend/app
.\.venv\Scripts\python.exe -m pytest --cov=backend.app --cov-report=term-missing
Push-Location frontend
npm.cmd test
npm.cmd run build
npx.cmd playwright install chromium
Pop-Location
```

Browser tests expect a separate server running on port 8000 with Gemini unconfigured, `OFFICIAL_ALERTS=0` and a temporary `LOCAL_DB`. In the second terminal, run `npm.cmd run e2e` from `frontend`. You can point `JANRAKSHA_CHROME` at an installed Chromium executable to reuse it.

## Publish after authorization and review

Open the [Cloud Run guide](../DEPLOYMENT.md) for the authorized project. In Antigravity, clone the approved new public repository once the event’s tooling rules and your authenticated account are confirmed. Use the [handoff](../HANDOFF.md) to transfer the reviewed source and continue the work there. Review and verify the single public main branch with `python scripts/check_repo.py --remote`. Confirm the organizer’s repository size metric in the submission portal.

Once the mandatory release gates pass, open the public repository while signed out and verify that it loads. Copy the actual GitHub URL and submit through the event’s **Submissions** tab yourself. The supplied rules allow at most two attempts. Keep them for reviewed entries.
