# ADR-0004: Built-in changed-line mutation testing first

- **Status:** Proposed
- **Date:** 2026-12-04

## Context
The charter asks for test-quality checks "(for example, mutation testing) to catch tests that prove nothing". Full-repository mutation runs are slow and blow the per-task time budget (120 s agreed with Team 4 in ADR-0007; 300 s in the brief's example envelope).

## Options considered
1. **mutmut.** Popular, but its CLI and output format changed across major versions, it mutates whole files by default, and it needs its own config.
2. **cosmic-ray.** Powerful, but heavy setup (session DB, workers).
3. **A small built-in mutator** limited to the Builder's changed lines. It flips one operator at a time (`>`↔`>=`, `+`↔`-`, `and`↔`or`, `True`↔`False`), caps the number of mutants (`checks.mutation.max_mutants`), and restores the original file in `finally`.

## Decision
Option 3 for now. It is fast, deterministic, has no extra dependency, and focuses on the code under review. Story S3.3 benchmarks it against mutmut on the seeded branches. This ADR will be superseded if mutmut proves better.

## Consequences
- Mutation runs only when the baseline suite is green. Otherwise the score is meaningless and the check reports `not_run`.
- Surviving mutants become low-severity `test_quality` defects. They inform the reviewer but do not fail the verdict.
- The operator set is narrow. Mutants of constants, boundaries in literals, and removed statements are not generated yet.
