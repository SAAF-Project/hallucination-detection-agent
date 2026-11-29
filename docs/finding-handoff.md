# Finding verification hand-off — contract 1

This is a file/API contract, not a claim that any particular upstream or
downstream agent has passed an integration test. `agent.yaml` intentionally has
no repository dependency until a producer and consumer revision are tested.

## Input and output

The caller supplies a JSON object with non-empty string fields `id`, `title`,
`risk_rating`, `observation` and `recommendation`. Other fields are retained.
This minimal validation is not validation of the complete shared finding
schema. Duplicate JSON keys, non-finite values and non-object input are refused.

`check_finding` returns a new object with original field values unchanged and an
added `hallucination_check`. It refuses an already annotated input; retain the
original for a rerun. JSON formatting may change; byte-for-byte equality applies
to the unchanged input file, not to the new serialized output. The CLI creates
a new output file and refuses an existing path, including the input path.

The annotation contains `run_at`, `model`, claim counts, `rag_backend`, all
ordered `verdicts`, `overall_risk`, `warning`, `blocked`, flagged/unverified
subsets and a summary. Verdict identities come from the extracted claim order;
a model cannot replace those identities. Identical claim text at two positions
does not merge their verdicts.

## Consumer obligations

- Exit 0 means the pipeline completed and wrote the annotation. A HIGH warning
  also exits 0. Inspect `hallucination_check.overall_risk`, `warning` and the
  individual verdicts. `blocked` remains false by the original design.
- LOW is not approval: the existing threshold still permits one UNVERIFIED
  claim or a low-confidence LIKELY_HALLUCINATED verdict. No human sign-off is
  created by this agent.
- Exit 1 is invalid input/output selection; exit 2 indicates missing environment
  or an environment-related processing failure; exit 3 is incomplete processing
  or output-write failure. Argparse usage errors also exit 2. Treat every nonzero
  result as unassessed, never infer a clean finding from a missing output.
- Preserve the producer's original finding, this repository's exact commit,
  corpus revision and the resulting output together. Runtime code revision and
  provider-returned model version are not yet automatically recorded.

The JSONL log contains finding ID, timestamp, counts, configured model label,
verdicts and overall risk. It is appended after verification and before output
publication. A later write failure may leave a completed-verification log with
no output file; the nonzero exit is authoritative. There is no authenticated
actor, immutable storage or concurrent/exactly-once execution guarantee.

## Synthetic acceptance evidence and pilot work

Run `python -m pytest tests/test_pipeline_contract.py -q` for an executable
synthetic finding-to-annotation demonstration. Provider and retrieval responses
are replaced with fixtures; sockets are forbidden. Tests cover HIGH with exit 0,
unchanged input, matching verdict log, duplicate claim order, incomplete
processing and preservation of existing evidence. They do not test a live model.

Before a pilot: accept an owner and licence, approve provider/region/corpus and
budget, implement retention/access controls, select real producer and consumer
commits, and run their contract test. Evaluate unrelated context, extraction
recall and source accuracy separately with a fixed model/evaluation set. Record
review findings and the resulting corrective version; no automatic PDCA uplift
is inferred from this document.

## Provenance and rollback

Original verifier tests and criteria corrections are preserved from
[izzetp's PR #1](https://github.com/SAAF-Project/hallucination-detection-agent/pull/1).
The standards follow-up is [PR #2](https://github.com/SAAF-Project/hallucination-detection-agent/pull/2).
The main-repository migration preserves Jim's contribution in
[SAAF-Project #137](https://github.com/SAAF-Project/SAAF-Project/pull/137) through
[follow-up #165](https://github.com/SAAF-Project/SAAF-Project/pull/165).

In preparation for the SAAF symposium on 8 December 2026, this follow-up was
prepared without prior individual coordination. Thank you for the original
contribution; its commits and tests are retained. Review and CI identify the
tested revision. Revert the follow-up merge before reverting its prerequisite
source contribution, preserving subsequent independent work and run evidence.
