# Knowledge feature (Dev 3)

Deterministic, offline retrieval over a curated JSON knowledge base. The service
returns **evidence + source IDs + a speakable message**; it never asks an LLM to
generate or paraphrase an answer.

## What this owns

- Loading and validating `app/infrastructure/knowledge/data/kb.json`
- Building retrieval chunks with stable `chunk_id` and `source` values
- TF-IDF cosine retrieval with a synonym map and a query-coverage gate
- A safe `"I don't have that information."` abstention
- Controlled failure when the KB is missing or malformed
- A factory for Yash to wire at Gate C

It does **not** import scheduling, handoff, voice, DI, or MCP. It is inactive in
production until the factory is wired in `app/dependencies/providers.py`.

## Files

```text
app/infrastructure/knowledge/
  models.py       # Pydantic schema + cross-reference validation
  catalog.py      # load / validate / deterministic lookups
  chunking.py     # records -> retrieval chunks + speakable text
  text.py         # normalization, stopwords, synonyms, tokenizer
  schema.py       # JSON Schema export for authors and editors
  data/kb.json    # dental-clinic seed (Sumit owns final content)
  README.md       # content-authoring guide

app/features/knowledge/
  retriever.py    # in-memory TF-IDF cosine index
  default.py      # DefaultKnowledgeService + build_knowledge_service()
  authoring.py    # stats, starter template, offline retrieval evaluation
```

## Quick start

```bash
cd agent
uv run python scripts/demo_knowledge.py
uv run python scripts/validate_kb.py
uv run python scripts/kb_health.py --questions tests/fixtures/knowledge/eval.jsonl
uv run python -m pytest tests/unit/test_knowledge_*.py -q
```

Content owners should read
[`app/infrastructure/knowledge/README.md`](../../infrastructure/knowledge/README.md)
for the field reference, starter template, and validation checklist.

Custom KB:

```bash
KNOWLEDGE_KB_PATH=/path/to/kb.json uv run python scripts/demo_knowledge.py
KNOWLEDGE_MIN_SCORE=0.12 uv run python scripts/demo_knowledge.py
```

`KNOWLEDGE_KB_PATH` and `KNOWLEDGE_MIN_SCORE` are read without changing
`app/core/config.py`.

## Wiring for Yash (Gate C)

```python
from app.features.knowledge.default import build_knowledge_service

# in the production container builder:
knowledge = build_knowledge_service()
```

The factory never raises at startup. If the KB is missing or invalid, searches
return a controlled `EXTERNAL_SERVICE_UNAVAILABLE` result and the agent can
abstain instead of crashing.

## Response shape

Success — evidence found:

```json
{
  "ok": true,
  "data": {
    "query": "what are your hours on sunday",
    "category": null,
    "found": true,
    "message": "We are closed on Sunday.",
    "fallback_message": "I don't have that information.",
    "chunks": [
      {
        "chunk_id": "hours:sunday",
        "source": "knowledge/kb.json#hours/sunday",
        "content": "We are closed on Sunday.",
        "score": 0.95
      }
    ],
    "count": 1,
    "top_score": 0.95
  }
}
```

Success — no evidence:

```json
{
  "ok": true,
  "data": {
    "query": "do you treat unicorns",
    "category": null,
    "found": false,
    "message": "I don't have that information.",
    "fallback_message": "I don't have that information.",
    "chunks": [],
    "count": 0,
    "top_score": 0.0
  }
}
```

Failure — KB unavailable:

```json
{
  "ok": false,
  "error": {
    "code": "EXTERNAL_SERVICE_UNAVAILABLE",
    "message": "Knowledge base is unavailable.",
    "retryable": true
  }
}
```

`message` is deterministic: it is the speakable text of the top evidence chunk.
An unknown `category` is treated as no evidence rather than an error, so the
voice agent can abstain cleanly.

## Knowledge base schema

Top-level keys: `business`, `hours`, `services`, `providers`, `policies`, `faqs`.
IDs are lowercase slugs and unique per collection. Services and providers are
cross-checked so a dangling reference fails validation with a clear message.

To add content, edit `data/kb.json` (or point `KNOWLEDGE_KB_PATH` at another
file). Validation runs on every startup; malformed JSON, duplicate IDs, bad
times, and unknown references are rejected.

Authoring workflow (from `agent/`):

```bash
uv run python scripts/validate_kb.py              # validate + count content
uv run python scripts/validate_kb.py --schema     # print JSON Schema
uv run python scripts/validate_kb.py --template data/kb.json
uv run python scripts/kb_health.py --questions path/to/eval.jsonl
```

See [`app/infrastructure/knowledge/README.md`](../../infrastructure/knowledge/README.md)
for the full field reference and acceptance checklist.

## Retrieval behaviour

1. Normalize Unicode/case, remove stopwords, light plural stemming.
2. Map synonyms (for example `timings`/`schedule` → `hours`, `doctor` → `provider`,
   `cost`/`fee` → `price`, `pay`/`card` → `payment`).
3. Score chunks with TF-IDF cosine; titles and keyword aliases are weighted above
   body text.
4. Require at least 60% of query terms to appear in a candidate chunk.
5. Require `top_score >= KNOWLEDGE_MIN_SCORE` (default `0.12`).
6. Otherwise return `found=false` and the fallback message.

The evaluation gate is `tests/unit/test_knowledge_eval.py` and the fixture set is
`tests/fixtures/knowledge/eval.jsonl`. It currently requires 80% top-1 accuracy
plus correct abstention on every unsupported question.
