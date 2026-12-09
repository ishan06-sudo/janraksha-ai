# Security and privacy

| Risk | Implemented control | Remaining work |
| --- | --- | --- |
| Cross-session access and CSRF | Signed random sessions with expiry, HttpOnly cookies, Secure on production HTTPS, SameSite Strict, request token for mutations, and private ownership checks | Cloud integration test and production identity before enabling real operator access |
| Prompt injection and fabricated corroboration | Isolated extraction prompt, allowed schema, absent tools, input excerpt checks, separate official-source comparison and deterministic safety guidance | Expanded adversarial evaluation on an authorized real Gemini model |
| Stored and shared personal information | Ephemeral raw attachments, no full original body retained, limited email/Indian phone masking of stored excerpts and structured outputs, bounded session retention and redacted packet | Names and precise details can survive extraction. Use synthetic inputs. Verify TTL and provider terms before any pilot |
| Untrusted file handling | Bounded request streaming, signature and format allowlists, pixel and sample caps, decoder validation, metadata removal and same-origin serving | Independently review the public upload threat model and audit dependencies before public deployment |
| External source access | Fixed HTTPS endpoints, redirects off, XML entity/DTD prohibition, fixed ID allowlist, ETag and bounded network time/size | Verify deployment egress and review update/cancellation semantics against real samples. Missing notices never prove safety |
| Resource abuse | Transactional global/day and per-session/hour caps plus concurrent leases, configurable instance cap guidance and per-request media/token limits | Strong trusted network-level control and advanced anonymous abuse protection before an open pilot. Limits do not guarantee spend |
| Browser and logs | CSP, frame restrictions, no inline executable output, cache restrictions, HSTS on production and redacted route-level JSON logs | Cloud logging retention, incident review process and independent security review |
| Secrets | Environment only, local ignored file and independent signing secret, Secret Manager and workload identity on Cloud Run | Configure IAM, secret versions and rotation on the authorized project |

The repository scan checks working, staged and available historical blobs with explicit patterns and lists excluded binaries. See [TEST_REPORT](TEST_REPORT.md) for execution. Keep access to report data narrow, keep real operations disabled and use synthetic judging inputs. Application deletions remove the Firestore/SQLite record and versions. Provider-side data handling follows the [Gemini API terms](https://ai.google.dev/gemini-api/terms). Firestore TTL cleanup is asynchronous.
