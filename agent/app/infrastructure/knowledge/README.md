# Knowledge base authoring

This folder owns the structured JSON knowledge base and the loader that both
retrieval and the read-only MCP tools share. Content is data, not code: the
content owner only edits `data/kb.json` (or a file pointed to by
`KNOWLEDGE_KB_PATH`).

## Files

```text
data/kb.json    # bundled seed content (replace with the final business content)
models.py       # Pydantic schema + cross-reference validation
catalog.py      # load / validate / deterministic lookups
chunking.py     # records -> retrieval chunks + speakable text
text.py         # normalization, stopwords, synonyms, tokenizer
schema.py       # JSON Schema export generated from models.py
```

## Authoring workflow

Run these from `agent/`:

```bash
# 1. Validate the current file and see content counts
uv run python scripts/validate_kb.py

# 2. Create a valid skeleton if starting from scratch
uv run python scripts/validate_kb.py --template data/kb.json
# refuses to overwrite an existing file unless you add --force

# 3. Validate a candidate file before committing
uv run python scripts/validate_kb.py path/to/candidate.json

# 4. Measure retrieval quality on a question set
uv run python scripts/kb_health.py path/to/candidate.json --questions path/to/eval.jsonl

# 5. Export the JSON Schema for editor autocomplete / review
uv run python scripts/validate_kb.py --write-schema schemas/knowledge-base.json
```

`validate_kb.py` exits `0` when valid, `1` when the content is invalid, and `2`
when the file does not exist. `kb_health.py` exits `1` when the retrieval gate
fails, so either command can be used in CI.

## Using a different file

The runtime reads the bundled file by default:

```text
app/infrastructure/knowledge/data/kb.json
```

Override it without changing any code:

```bash
KNOWLEDGE_KB_PATH=/path/to/kb.json uv run python scripts/demo_knowledge.py
```

On PowerShell:

```powershell
$env:KNOWLEDGE_KB_PATH = "C:\path\to\kb.json"
uv run python scripts/demo_knowledge.py
```

`KNOWLEDGE_MIN_SCORE` overrides the retrieval threshold (default `0.12`).

## Document shape

Top-level keys are `version`, `business`, `hours`, `services`, `providers`,
`policies`, and `faqs`. Unknown keys are rejected, so a typo fails loudly
instead of being silently ignored.

### business (required)

| Field | Type | Notes |
|---|---|---|
| `name` | string | Required, 1–160 characters. |
| `timezone` | string | IANA name such as `Asia/Kolkata`. Defaults to `UTC`. |
| `phone` | string or null | Shown when the caller asks for a number. |
| `address` | string or null | Shown when the caller asks for a location. |
| `description` | string or null | One or two sentences about the business. |

### hours

One record per day. Use lowercase day names: `monday` … `sunday`.

```json
{ "day": "monday", "open": "09:00", "close": "18:00" }
{ "day": "sunday", "closed": true }
```

- Times are 24-hour `HH:MM`.
- `open` must be earlier than `close`.
- When `closed` is not true, both `open` and `close` are required.
- Each day may appear at most once. Missing days produce an authoring warning.

### services

| Field | Type | Notes |
|---|---|---|
| `id` | slug | Required, lowercase letters/numbers/hyphens. |
| `name` | string | Required. |
| `aliases` | string list | Caller phrases such as `"checkup"`, `"scaling"`. |
| `description` | string | Required, one or two sentences. |
| `duration_minutes` | integer or null | 1–1440. |
| `price` | number or null | Must be zero or positive. |
| `currency` | string | Defaults to `INR`. |
| `provider_ids` | slug list | Must reference existing providers. |

### providers

| Field | Type | Notes |
|---|---|---|
| `id` | slug | Required. |
| `name` | string | Required. |
| `role` | string | Required, such as `Dentist` or `Dental Hygienist`. |
| `specialties` | string list | Used for lookup and retrieval. |
| `service_ids` | slug list | Must reference existing services. |
| `bio` | string or null | One or two sentences. |

Each service/provider link may be declared on either side; declaring both is
fine and is what the seed does. A service with no provider and a provider with
no service are flagged as warnings by `kb_health.py`.

### policies

```json
{
  "id": "cancellation",
  "title": "Cancellation policy",
  "content": "Please cancel at least 24 hours before your appointment."
}
```

`id` is a unique slug, `title` and `content` are required strings.

### faqs

```json
{
  "id": "parking",
  "question": "Is parking available?",
  "answer": "Yes, free parking is available in the basement.",
  "category": "general",
  "aliases": ["car park", "parking lot"]
}
```

`question` and `answer` are required; `category` defaults to `general`.

## Content rules

- Use unique lowercase slug IDs in every collection.
- Keep answers short and speakable: they are read aloud by the voice agent
  without an LLM rewriting them.
- Put caller vocabulary in `aliases` (including common Hinglish variants such
  as `"kitna"` or `"paisa"` where they help retrieval).
- Do not put prices, phone numbers, or hours only in free text; use the
  structured fields so MCP and retrieval return consistent answers.
- Do not include information the business has not approved. The agent answers
  only from this file and abstains otherwise.
- Search for real slot times with the scheduling service; this file only
  describes services, not availability.

## Retrieval evaluation file

`kb_health.py` accepts a JSON Lines file with one question per line:

```json
{"query": "what are your hours on sunday", "expected_chunk_id": "hours:sunday"}
{"query": "do you treat unicorns", "expected_chunk_id": null}
```

- `expected_chunk_id: null` means the correct behaviour is to abstain.
- Blank lines and lines starting with `#` are ignored.
- Use the chunk IDs printed by `scripts/demo_knowledge.py` (for example
  `service:teeth-cleaning`, `faq:parking`, `hours:all`, `business:general`).

The default gate requires at least 80% top-1 accuracy on supported questions and
zero false positives on unsupported questions.

## Validation checklist before handing content back

```bash
uv run python scripts/validate_kb.py path/to/kb.json
uv run python scripts/kb_health.py path/to/kb.json --questions path/to/eval.jsonl
uv run pytest -q
```

- [ ] File validates.
- [ ] No authoring warnings, or every warning is understood and accepted.
- [ ] Every service has at least one provider and every provider has at least
      one service.
- [ ] All seven days are present, including closed days.
- [ ] Prices, durations, and currency are correct.
- [ ] Answers are short, factual, and approved by the business.
- [ ] Supported questions retrieve the right chunk; unsupported questions abstain.
