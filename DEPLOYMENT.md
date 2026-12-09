# Cloud Run deployment

**State** · Deployment approved for project `janraksha-ai` after credit and access verification. The local Gemini check passed. The signed-in Cloud Console confirmed the project exists and has no linked billing account. Link the organizer-funded billing account from the [project billing page](https://console.cloud.google.com/billing/linkedaccount?project=janraksha-ai), then verify the credits. Secret Manager, Firestore and the deployed Gemini and NDMA checks remain pending.

## Check the intended project

In PowerShell from the source folder, install the [Google Cloud CLI](https://cloud.google.com/sdk/docs/install) if needed. Sign in through Google's browser dialog. Use the project selector to find the organizer-credited project, then confirm credits, quotas, service charges and budget with its owner before provisioning.

```powershell
gcloud auth login
gcloud auth list --filter=status:ACTIVE
$project = 'janraksha-ai'
$region = 'asia-south1'
gcloud projects describe $project --format="value(projectId)"
gcloud billing projects describe $project --format="value(billingEnabled)"
gcloud firestore databases list --project $project
```

Expected results are your active identity, the approved project ID, billing enabled with approved credits and the authorized Firestore database. Confirm the Firestore location and capacity before creating a database because the location affects data residency and cannot be changed in place. Cloud Run, Cloud Build, Artifact Registry, Firestore, Secret Manager and Gemini may be billed separately. Verify the organizer credits before enabling services or deploying. Links to [Cloud Run source deploy](https://docs.cloud.google.com/run/docs/deploying-source-code) and [Firestore pricing](https://cloud.google.com/firestore/pricing).

## Prepare approved resources

Use the APIs, Firestore database and service account already provisioned for this project's workloads where available. For missing resources, authorize provisioning and verify the required deployer and build identities in the [Cloud Run source deployment guide](https://docs.cloud.google.com/run/docs/deploying-source-code). The runtime identity needs Datastore User on the dedicated project or an equivalent narrower approved scope, and Secret Accessor for the two specific secrets. The deployer must be able to act as that runtime identity.

In the Cloud Console, create or add approved versions to these Secret Manager entries. Paste the values directly in the console.

| Secret | Value |
| --- | --- |
| `janraksha-gemini-key` | Organizer-provided Gemini API key |
| `janraksha-session-secret` | Separate, randomly generated secret with at least 32 characters |

Enable TTL for the deployed Firestore collection once the database is ready.

```powershell
gcloud firestore fields ttls update purge_at --collection-group=janraksha_v1 --database='(default)' --enable-ttl --project $project
```

Keep the Gemini secret independent from the signing secret. Rotating the signing secret invalidates existing browser sessions. Pin Secret Manager version numbers. Deployment guidance is available for [service identities](https://docs.cloud.google.com/run/docs/configuring/services/service-identity), [Cloud Run secrets](https://docs.cloud.google.com/run/docs/configuring/services/secrets) and [Firestore TTL](https://docs.cloud.google.com/firestore/native/docs/ttl).

## Build and deploy

Set the service account to the actual authorized email. Replace the two version examples with the approved numeric version IDs. Use the selected region only if the project has authorized it. The flags configure a public service for the exercise. Local source should have a reviewed checkpoint with secrets excluded.

```powershell
python scripts/check_repo.py
$runtimeAccount = 'REPLACE-WITH-AUTHORIZED-RUNTIME-SERVICE-ACCOUNT'
$geminiVersion = '1'
$sessionVersion = '1'
$secretRefs = "GEMINI_API_KEY=janraksha-gemini-key:${geminiVersion},SESSION_SECRET=janraksha-session-secret:${sessionVersion}"
$runtimeEnv = "APP_ENV=production,STORE=firestore,GOOGLE_CLOUD_PROJECT=$project,GEMINI_MODEL=gemini-3.5-flash-lite,AI_DAILY_LIMIT=100,AI_HOURLY_SESSION_LIMIT=6,AI_CONCURRENCY_LIMIT=4"
gcloud run deploy janraksha-ai --source . --project $project --region $region --service-account $runtimeAccount --allow-unauthenticated --port 8080 --cpu 1 --memory 1Gi --concurrency 8 --min-instances 0 --max-instances 3 --timeout 120 --set-env-vars $runtimeEnv --set-secrets $secretRefs
```

Expected result is a service URL and new revision. A failed readiness, permission or source-build check must be resolved before inviting external judging traffic. The instance settings and application quotas limit load but do not cap costs. The Dockerfile runs the service as a non-root user and uses the platform's `PORT`.

## Verify the release

```powershell
$url = gcloud run services describe janraksha-ai --project $project --region $region --format="value(status.url)"
gcloud run services describe janraksha-ai --project $project --region $region --format="value(status.latestReadyRevisionName)"
Invoke-RestMethod "$url/health/live"
Invoke-RestMethod "$url/health/ready"
Invoke-RestMethod "$url/api/v1/system/status"
Invoke-RestMethod "$url/api/v1/official-alerts"
```

Open the actual URL in the browser. Check a fictional text report and its Evidence Passport. Check uploads if enabled and authorized. Refresh within the same private session to confirm the accepted report persists. Try the same report URL in a second private window to verify ownership isolation. Verify the synthetic dashboard, outage simulation, no API secrets, sanitized logs, an appropriate mobile viewport and the real operator denial. Record URL, revision, results and time in `TEST_REPORT.md`.

To roll back an updated service, find the verified earlier revision using the Cloud Run revisions list and redirect traffic to it.

```powershell
$previousRevision = 'REPLACE-WITH-VERIFIED-REVISION'
gcloud run services update-traffic janraksha-ai --project $project --region $region --to-revisions "$previousRevision=100"
```

Verify health and a synthetic report again after rollback. Unmonitored prototype deployment and contest submission are separate actions.
