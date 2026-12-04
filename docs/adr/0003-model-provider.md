# ADR-0003: Model provider for test generation

- **Status:** Proposed (open: decide in Sprint 1)
- **Date:** 2026-12-04

## Context
Test generation needs a code-capable model. Appendix C asks for cost awareness: free tiers or local models, a mock LLM in tests, record and replay, and a fallback provider. Free tiers change often, so check each vendor's current terms before deciding.

## Options considered (fill in measured data)
| Option | Cost | Quality on NP-101 (rubric) | Latency | Rate limits | Notes |
| --- | --- | --- | --- | --- | --- |
| Local model via Ollama | free | _measure_ | _measure_ | none | No account; needs a laptop with enough RAM |
| Hosted free tier A | _check_ | _measure_ | _measure_ | _check_ | |
| Hosted free tier B | _check_ | _measure_ | _measure_ | _check_ | Fallback |

## Decision
_Pending._ Whatever we choose, it goes behind `LLMClient` (`src/tester_agent/llm/clients.py`). CI always uses `mock`, and evaluations use `replay` recordings so results can be repeated.

## Consequences
Token counts come from the provider's response. A provider that does not report them must be measured another way, or reported as unavailable, never invented.
