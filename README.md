# Track 5 — AI Governance & QA Tools

Tools for the SAAF Track 5 mission: validate outputs from other tracks for accuracy, security, and auditor-defensibility.

## What it does

The verifier extracts checkable claims from a single audit finding and compares
them with retrieved regulatory passages. It records claim verdicts for the
auditor who reviews the finding.


| Tool | Purpose | Status |
|---|---|---|
| [`hallucination/`](./hallucination/) | Claim-extract → RAG-verify pipeline. Flags unsupported or hallucinated claims in AI-generated audit findings. | Built at Hackathon 3 |

## Input and output

Supply a finding JSON object with `id`, `title`, `risk_rating`, `observation` and
`recommendation`. The original file and finding fields are preserved. A
completed check writes a new `_checked.json` file, or the path selected with
`--output`, with a `hallucination_check` annotation. The run also appends its
verdict to a local JSONL log.

Inspect `overall_risk`, `warning` and the claim verdicts before passing the
finding on. A completed HIGH warning can exit 0. An incomplete model reply
exits 3 before a checked output or verdict log entry is published. A later
output-write failure may leave a verdict log entry and also exits 3.

### Optional saved-report handoff

The verifier can read one finding from a Compliance Report Generator ZIP.
Obtain the SHA-256 of `provenance.json` through the approved evidence channel
before using the handoff.

```bash
python -m hallucination --report-handoff findings.zip --manifest-sha256 APPROVED_DIGEST --finding-id F-01
```

The CLI checks the manifest and selected finding's bytes before analysis. It
records the selected digests, report pointers and producer status in the
annotation and log. It does not extract the archive to disk. The supported ZIP
uses uncompressed members, as emitted by the generator. The archive limit is
128 MiB and the manifest and selected finding are limited to 8 MiB each.
For an older bundle without finding digests, export again from the saved report
using the matching generator revision. The normal raw JSON input remains available.

The report digest and pointers are producer provenance. Review the original
report and source material separately. A verified transfer does not approve the
finding. The advisory execution still requires the approved provider and data
scope described below.

AI assisted with the optional handoff in preparation for the SAAF symposium on
8 December 2026.

## Offline demo

```bash
python -m pip install --require-hashes -r requirements-dev.txt
python -m pytest tests/test_pipeline_contract.py -q
```

The tests use temporary synthetic findings and fake retrieval and model
responses. They block network access and verify that the input stays intact
and the annotation matches the verdict log.

## Prerequisites

- Python 3.10+
- An **Anthropic API key** — this tool is BYOK (Bring Your Own Key). See [API Key Setup](#api-key-setup) below.
- `pip install --require-hashes -r requirements.txt`

## Quickstart

Set the key as described in [API Key Setup](#api-key-setup), then run from the repository root:

```bash
pip install --require-hashes -r requirements.txt
python -m hallucination hallucination/dummy_data/sample_findings/F-0001.json
```

The command uses the hosted Anthropic API and may incur provider charges. Use the synthetic sample first and review the data boundary below before supplying other findings.

## API Key Setup

**This code does not ship with an API key. You must provide your own.**

The code reads `ANTHROPIC_API_KEY` from the environment. If missing, it fails fast with a clear error.

Set it in the environment of the process that runs the agent, for example through your approved secrets manager. For a local terminal session:

```bash
export ANTHROPIC_API_KEY='your-own-key'
```

A `.env` file is **not loaded by this code**. `.env.example` documents the variable name only; copying it to `.env` does not configure the process. The ignore rules reduce accidental staging but do not prevent a forced commit. Never put a real key in tracked files or command examples shared with others.

### Get a key

Go to [console.anthropic.com](https://console.anthropic.com) → Settings → API Keys → Create key. Note: API usage is billed separately from your Claude Pro/Max subscription.

### For organizations adopting this tool

You (the adopting org) must supply your own `ANTHROPIC_API_KEY` via your secrets manager, CI variable, or environment. **This tool ships with zero embedded credentials.** This is a deliberate security posture (OWASP A02 — Cryptographic Failures).

## Folder layout

```
hallucination-detection-agent/
├── README.md                       This file
├── requirements.txt
├── .env.example                    Placeholder env file (safe to commit)
└── hallucination/                  Hallucination-detection pipeline
    ├── README.md                   Architecture, claim types, decision log
    ├── __init__.py
    ├── cli.py                      python -m hallucination <finding.json>
    ├── extractor.py                S2 — claim extraction (Haiku)
    ├── verifier.py                 S3 — batched claim verification (Sonnet)
    ├── aggregator.py               S4 — rule-based risk scoring
    ├── annotator.py                S5 — write-back + JSONL log
    ├── rag.py                      RAG lookup (ChromaDB + markdown fallback)
    ├── claude_client.py            Claude API wrapper w/ prompt caching
    ├── finding_io.py               Load/save finding-schema.json
    └── dummy_data/
        ├── sample_findings/        5 findings — 2 with seeded hallucinations
        └── mini_rag_corpus/        Markdown regulatory snippets (fallback RAG)
```

## Related plans

- [plans/hackathon-3/table-9-execution-plan.md](https://github.com/SAAF-Project/SAAF-Project/blob/main/plans/hackathon-3/table-9-execution-plan.md) — execution plan for Hackathon 3 Table 9.
- [plans/hackathon-3/llm-hallucination-detection-agent.md](https://github.com/SAAF-Project/SAAF-Project/blob/main/plans/hackathon-3/llm-hallucination-detection-agent.md) — parent plan (architecture + prompts).

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `EnvironmentError: ANTHROPIC_API_KEY not set` | No key in env | See [API Key Setup](#api-key-setup) |
| `401 Unauthorized` from the API | Invalid / expired key | Rotate at console.anthropic.com |
| `429 Rate limit` | Too many calls in short window | Retry with back-off; batching reduces call count |
| RAG returns no context for known terms | ChromaDB not running → fallback to markdown; markdown corpus missing file | Check `hallucination/dummy_data/mini_rag_corpus/` |

## Model & data residency

- **Models:** claim extraction uses one Anthropic request. Batched verification adds a request only when verifiable claims and non-empty retrieved context exist; SDK retries can add attempts. This is not a fixed two-request or cost guarantee. The model ids are set in `hallucination/claude_client.py` (`MODEL_EXTRACTOR`, `MODEL_VERIFIER`); see `hallucination/README.md`.
- **Data sent:** the finding text and the claims extracted from it, plus the retrieved regulatory snippets, go to Anthropic under your own API key. The bundled markdown corpus and JSONL log are local. If `RAG_BACKEND=chromadb`, the retrieval query is also sent to `CHROMADB_HOST` / `CHROMADB_PORT` (defaults: localhost / 8000); failures fall back to the bundled markdown corpus.
- Provider processing region and a local-model route remain unverified. Confirm the processing region before using real findings.

## Limitations & human-review gate

- The tool is a second pair of eyes, not a gate. A HIGH result is a warning: the original finding fields are preserved and a `hallucination_check` annotation is added; the auditor decides (`AUDIT-CRITERIA.md`, CO-3).
- Verdicts are only as good as the regulatory corpus: ten hand-written markdown files in `hallucination/dummy_data/mini_rag_corpus/`.
- Only regulatory claims are checked. Internal policies, workpaper references and system names are skipped.
- Clean findings can score MEDIUM because operational facts are not in the corpus. See `AUDIT-CRITERIA.md` section 5 for all known gaps.

## Security notes

The [SAAF organization security policy](https://github.com/SAAF-Project/.github/blob/main/SECURITY.md) applies, including private reporting and response commitments. The boundaries below add technical context.

## Guardrails

The application code calls the Anthropic SDK, optionally connects to a configured ChromaDB server, and reads/writes local files. No shell-execution entry point is present in the current `hallucination/` modules. This source observation is not a sandbox or a proof about every dependency or network request. Dependencies are installed before running the agent.

## Maintainer and licence

- **Recorded contributor:** Jim / furyknl, as named in `AUDIT-CRITERIA.md`. Operational ownership and a contact channel still need confirmation; this document does not assign either.
- **Licence:** no `LICENSE` file is present in this revision. The repository does not yet record an agreed licence decision.

## Offline checks

```bash
python -m pip install --require-hashes -r requirements-dev.txt
python -m pytest tests -q
```

These synthetic tests cover finding I/O, deterministic scoring, repository paths, missing-key handling and verification without usable evidence, per-claim identity/order, incomplete model replies and the finding-to-annotation contract. PR CI runs them with no provider credentials on Python 3.10 and 3.12. They do not validate model accuracy, provider availability, data residency or the optional ChromaDB integration. Live evaluations remain separate.


## Finding hand-off and evidence

See [contract 1](docs/finding-handoff.md) for input/output, dependencies,
exit codes, original contributions and rollback order. A successful process
exit is not a clean finding: HIGH warnings also exit 0. LOW is not a human
approval. The verifier reads one finding object. The separate
[Compliance Report Generator export](https://github.com/SAAF-Project/Compliance-Report-Generator/pull/87)
can split a supported report into individual findings. Pilot work still
includes a live hand-off and deciding how warnings reach the Track 4 Word draft.

The [offline demo](#offline-demo) exercises the finding-to-annotation contract.

The runtime and test locks are generated from `requirements.in` and
`requirements-dev.in` using pip-tools 7.5.2 / pip 25.2 with `--generate-hashes`.
CI installs both locks in separate environments and runs `pip check`. The
optional ChromaDB backend remains outside these locks and is untested.
`python-dotenv` was removed because the application never reads `.env` files.

Pilot Check/Act work remains explicit in the contract: owner and licence,
provider/region approval, live evaluations, retention/access controls and real
producer/consumer tests. `building` / `confirmed: false` is deliberate; this
follow-up does not declare an accepted owner or complete operational readiness.
