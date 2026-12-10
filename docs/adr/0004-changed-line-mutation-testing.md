# ADR-0004: Built-in changed-line mutation testing first

- **Status:** Proposed. **Not built:** S3.1 was cut on 2026-12-10 for time (see the backlog), so this records the design and the survivor rule for later work.
- **Date:** 2026-12-04

## Context
The charter asks for test-quality checks "(for example, mutation testing) to catch tests that prove nothing". Full-repository mutation runs are slow and blow the per-task time budget (120 s agreed with Team 4 in ADR-0007; 300 s in the brief's example envelope).

## Options considered
1. **mutmut.** Popular, but its CLI and output format changed across major versions, it mutates whole files by default, and it needs its own config.
2. **cosmic-ray.** Powerful, but heavy setup (session DB, workers).
3. **A small built-in mutator** limited to the Builder's changed lines. It flips one operator at a time (`>`↔`>=`, `+`↔`-`, `and`↔`or`, `True`↔`False`), caps the number of mutants (`checks.mutation.max_mutants`), and restores the original file in `finally`.

## Decision
Option 3 for now. It is fast, deterministic, has no extra dependency, and focuses on the code under review. The planned benchmark against mutmut on the seeded branches (L3) was cut on 2026-12-10 for time, so this choice is not benchmarked.

## Consequences
- Mutation runs only when the baseline suite is green. Otherwise the score is meaningless and the check reports `not_run`.
- A surviving mutant on a changed line makes the run `needs_clarification` / `inconclusive` (see the update below). The report lists each survivor.
- The operator set is narrow. Mutants of constants, boundaries in literals, and removed statements are not generated yet.

## Update 2026-12-10: a survivor makes the run inconclusive (issue #59)
- **Was:** a surviving mutant was a low-severity `test_quality` defect that did not fail the verdict, so weak tests could still give `succeeded`.
- **Why it changed:** in #54 one Gemini run wrote sound tests that skipped the exact-balance boundary, and the seeded NP-101 bug (`>=` instead of `>`) gave `succeeded`. The `>`/`>=` mutant would have survived, but as a low note it would not have changed the status. In a payments flow a false pass ships the bug, while a false `needs_clarification` only costs a review.
- **Now (decided at Sprint 3 planning, option 2 of #59):** a surviving mutant on a changed line makes the run `needs_clarification` / `inconclusive`, like changed-line coverage under 80 %. The report lists each survivor with its line and operator swap, so a reviewer can quickly judge an equivalent mutant (one no test can kill).
- **Not chosen:** a mutation-score threshold (for example 80 % on changed lines). On small changes like NP-101's it behaves the same as this rule.
- **Cost:** an equivalent mutant blocks a correct change until a person reviews it. The end-to-end test needs a recording with no survivors on the correct change.
- **Later (S3.2, proposed for Sprint 4):** send the survivors back to the model once, asking for a test that kills them.
