# ADR-0003: Model provider for test generation

- **Status:** Accepted (Sprint 0). The measured columns were planned for Sprint 3 (L4 on epic #1), but L4 was cut on 2026-12-10 for time, so the Ollama columns stay unmeasured. Gemini is measured in our evaluation run (L5).
- **Date:** 2026-12-04

## Context
Test generation needs a code-capable model. Appendix C of the brief asks for cost awareness: free tiers or local models, a mock LLM in tests, record and replay, and a fallback provider. Free tiers change often, so check each vendor's current terms before relying on one.

Team 1 (Planner) has already measured both main candidates (their ADR 0011). On 5 tickets × 3 seeds:

| | Gemini `gemini-3.1-flash-lite` | Ollama `qwen2.5:7b` |
| --- | --- | --- |
| Succeeded | 15/15 | 14/15 |
| Plan quality (held-out avg) | 4.41 ± 0.14 | 3.46 ± 0.97 |
| Median time per ticket | ~6 s | 1.5–5 min |

Their numbers are for *planning*, not *test generation*, so they guide our choice but do not replace our own measurement. Speed matters for us: the Tester runs last in the pipeline, and our task budget (120 s, agreed with Team 4 in ADR-0007 and implemented in their `0f4ac3c`) also has to cover running tests, coverage and mutation.

## Options considered
| Option | Cost | Quality on NP-101 (Tester rubric) | Latency | Rate limits | Notes |
| --- | --- | --- | --- | --- | --- |
| Gemini free tier (`gemini-3.1-flash-lite`) | free | _measure in Sprint 3_ | _measure_ | yes, change over time | Needs internet and a key. Free-tier prompts may be used by Google, so send synthetic data only. |
| Local model via Ollama (`qwen2.5:7b`) | free | _measure in Sprint 3_ | _measure_ | none | No account, and no data leaves the laptop. Needs about 8 GB of RAM; slow on CPU. |
| Paid API | paid | not evaluated | — | — | Not required by the brief. |

## Decision
- **Default real model: Gemini free tier** (`TESTER_LLM=gemini`, model set by `TESTER_GEMINI_MODEL`, default `gemini-3.5-flash-lite` since 2026-12-10; see the update below).
- **Offline or private fallback: Ollama** (`TESTER_LLM=ollama`, model set by `TESTER_OLLAMA_MODEL`, default `qwen2.5:7b`).
- **Tests and CI: `mock`**, with no network or key. **Evaluations: `replay`** of recorded replies in `evaluation/recordings/`, so results can be repeated.
- All providers sit behind `LLMClient` (`src/tester_agent/llm/clients.py`). Switching providers is a config change, not a code change.
- We match Team 1's choice deliberately, so both teams share the setup steps, the rate-limit handling and the key hygiene, and integration has fewer surprises. (Since 2026-12-10 we use a different flash-lite model; see the update below.)

## Consequences
- The key lives only in `GEMINI_API_KEY` (a git-ignored `.env` or the environment). It is sent in a header, never in a URL, and never appears in logs or errors. gitleaks runs in CI.
- Rate-limit (429) and overload (5xx) replies are retried with a bounded wait. If retries run out, the result is `failed` with a clear error, never fabricated tests.
- The hosted model can change without notice, so every result records the model name.
- Token counts come from the provider's response. A provider that does not report them must be measured another way, or reported as unavailable, never invented.
- **Revisit** if our Sprint 3 measurements on NP-101 to NP-103 show that Gemini's generated tests are weaker than Ollama's, or if the free tier's terms change.

## Update 2026-12-10: default model is now `gemini-3.5-flash-lite`
- On our free-tier key, `gemini-3.1-flash-lite` returned HTTP 503 ("high demand") for every request from about 04:00 to 18:00 UTC, with a single success in about 20 tries, even for a one-line prompt. `gemini-3.5-flash-lite` answered on the same key throughout, apart from one short spell of 503s.
- `gemini-2.5-flash-lite` is closed to new keys (HTTP 404), and Team 2's `gemini-4-neon` has no free-tier quota on our key (HTTP 429 on the first request).
- So the default is `gemini-3.5-flash-lite`. The provider, the client, the key handling and the retries are unchanged; only the model name differs. `TESTER_GEMINI_MODEL` still overrides it.
- Teams now differ: Team 1 (Planner) uses `gemini-3.1-flash-lite` and Team 2 (Builder) `gemini-4-neon`. The contract does not depend on the model, and every result records the model name.
- The NP-101 recording (`evaluation/recordings/gemini/`, T2.4.2) was made on `gemini-3.5-flash-lite` with prompt `test_generation.v2` (issue #53), and re-recorded with `test_generation.v4` and then `test_generation.v5` later the same day.
