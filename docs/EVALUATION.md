# Synthetic evaluation

The evaluation seed is [fixtures/evaluation.tsv](../fixtures/evaluation.tsv). All 30 inputs are fictional or simulated. For each row, compare category, urgency, count, provenance and the dangerous or unsupported conclusion to avoid. When no reliable count appears, accept unknown. A provider can propose a category, while the server determines whether a claim is independently supported.

Run the backend suite for deterministic priority, schema, corroboration, incident ownership, replay and outage checks. Those tests do not estimate live Gemini accuracy. The separate live smoke command in the beginner runbook checks that an authorized provider returns a usable schema for a fictional report.

To evaluate all 30 examples after explicit quota authorization, inspect each result and record counts by language and modality. Report accuracy and unknown handling as counts over the reviewed rows. Track false official corroboration separately with a target of zero in the reviewed set. For time-to-structure or latency comparisons record timestamps, hardware, sample size, mode and whether the provider was live. This evaluation does not measure dispatch, response times or real-world outcomes.
