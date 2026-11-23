# Track 5 — AI Governance & QA Tools

Tools for the SAAF Track 5 mission: validate outputs from other tracks for accuracy, security, and auditor-defensibility.

## What's here

| Tool | Purpose | Status |
|---|---|---|
| [`hallucination/`](./hallucination/) | Claim-extract → RAG-verify pipeline. Flags unsupported or hallucinated claims in AI-generated audit findings. | Built at Hackathon 3 |

## Prerequisites

- Python 3.10+
- An **Anthropic API key** — this tool is BYOK (Bring Your Own Key). See [API Key Setup](#api-key-setup) below.
- `pip install -r requirements.txt`

## Quickstart

Run from the repository root:

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=...      # see API Key Setup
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
- TODO(owner): state the hosting region of the model calls, and whether an EU-hosted or local model option is supported or planned.

## Limitations & human-review gate

- The tool is a second pair of eyes, not a gate. A HIGH result is a warning: the original finding fields are preserved and a `hallucination_check` annotation is added; the auditor decides (`AUDIT-CRITERIA.md`, CO-3).
- Verdicts are only as good as the regulatory corpus: ten hand-written markdown files in `hallucination/dummy_data/mini_rag_corpus/`.
- Only regulatory claims are checked. Internal policies, workpaper references and system names are skipped.
- Clean findings can score MEDIUM because operational facts are not in the corpus. See `AUDIT-CRITERIA.md` section 5 for all known gaps.

## Guardrails

The application code calls the Anthropic SDK, optionally connects to a configured ChromaDB server, and reads/writes local files. No shell-execution entry point is present in the current `hallucination/` modules. This source observation is not a sandbox or a proof about every dependency or network request. Dependencies are installed before running the agent.

## Maintainer and licence

- **Recorded contributor:** Jim / furyknl, as named in `AUDIT-CRITERIA.md`. Operational ownership and a contact channel still need confirmation; this document does not assign either.
- **Licence:** no `LICENSE` file is present in this revision. The repository does not yet record an agreed licence decision.

## Offline checks

```bash
python -m pip install -r requirements-dev.txt
python -m pytest tests -q
```

These synthetic tests cover finding I/O, deterministic scoring, repository paths, missing-key handling and verification without usable evidence. PR CI runs them with no provider credentials on Python 3.10 and 3.12. They do not validate model accuracy, provider availability, data residency or the optional ChromaDB integration. Live evaluations remain separate.
