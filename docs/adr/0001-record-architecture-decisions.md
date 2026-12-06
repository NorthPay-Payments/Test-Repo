# ADR-0001: Record architecture decisions

- **Status:** Accepted
- **Date:** 2026-12-05

## Context
The Tester makes decisions that other people must be able to check and build on: which model provider it uses, how its verdict maps to Team 4's statuses, what it may write, and how it spends its budget. Several decisions involve another team (Team 4's contract and manager), and some were changed after review by our Product Owner. The brief asks the Tech Lead to keep an ADR folder current, and the Week 9 milestone asks for at least 4 ADRs. Without a written record, the reason behind a choice is lost once the conversation that made it is over, and the same question gets argued again.

## Options considered
1. **Architecture Decision Records** (Michael Nygard's format) in `docs/adr/`: one short Markdown file per decision, kept in the repo and reviewed through pull requests.
2. **Decisions in pull request descriptions or chat only.** No extra files, but hard to find later and not versioned with the code.
3. **One long design document.** Everything in one place, but it gets edited in place, so the history of what changed and why is lost.

## Decision
Option 1. Each ADR is a numbered file, `docs/adr/NNNN-short-title.md`, with:
- **Status** (Proposed, Accepted, Superseded by ADR-NNNN) and **Date**
- **Context:** the problem and the constraints
- **Options considered**, each with its trade-off
- **Decision:** the option chosen and why
- **Consequences:** what follows from it, including the downsides

Write an ADR when a decision is hard to reverse, affects another team, or changes the contract. ADRs go through a pull request like code. An accepted ADR is not rewritten: later facts are added as a dated **Update** section, and a reversal is a new ADR that supersedes the old one.

## Consequences
- Reviewers, other teams and the grader can see why each choice was made, not only what was chosen.
- The ADRs feed the Tester's section of the Architecture Design Document (S6.2) directly.
- It costs a few minutes per decision, and someone has to keep statuses current; the Tech Lead does this at each sprint review.
- After the contract freezes at v1.0, any contract change needs an RFC and an ADR agreed by every affected team (S0.3).
