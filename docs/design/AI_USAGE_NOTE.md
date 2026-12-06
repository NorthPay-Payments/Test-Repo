# Proposed AI Usage Note — Week 9 architecture milestone

**Status:** Team 3 draft for the Tester's ADD contribution, based on [AI_LOG.md](../../AI_LOG.md) and repository records through the S6.2 review. Entry numbers for the S6.2 work are provisional. This note is not the final AI-Assisted Development Report. The user reports ChatGPT independently rechecked the original brief, page 15, Section 13, and confirmed that each milestone needs a note identifying AI tools, their purposes and how results were checked; this note satisfies those three content requirements. Codex did not independently inspect the brief. Team 4's integrated submission format remains to be confirmed.

## Tools and uses

- **Claude Code (Claude Opus 5.5):** AI_LOG entry 21 records its use by Ryan Fagan to draft the S6.1 Level 0 and Level 1 DFDs, capability/technology mapping and Tester sequence. The drafts were marked as designs because many modules were empty.
- **ChatGPT:** the user reports independent reviews of the original brief, DFDs, architecture, sequence and ADD draft. Entries 41–47 record those reported reviews and the resulting S6.2 review/correction cycles. ChatGPT was also used for Sprint 2 planning drafts, as recorded in entries 39–40.
- **Codex:** entries 41–47 document repository and contract inspection, DFD and architecture revisions, separate current/planned sequences and the Tester ADD draft. Codex generated and edited documentation under human direction; proposed architecture and unresolved decisions remain subject to team review.

## Verification and human responsibility

Entry 21 records checks that named modules existed, technology choices matched the project metadata and ADRs, and routing was compared with the contract; it also records that Mermaid was not rendered locally. Entries 41–47 describe Codex's comparisons against `4424251`, the frozen contract, ADRs and diagrams, together with the user's reports of independent ChatGPT review. Codex checked F1–F9 boundary correspondence, module status and local ADD link destinations, and ran `git diff --check`; Git reported line-ending conversion warnings. The Builder retry limit was qualified after checking the previous sequence and pinned Team 4 contract. These are source and consistency checks, not proof of runtime integration.

The human requester directed scope, reported independent reviews and accepted the 15-section draft structure subject to corrections. The user reports manually previewing all eight final Mermaid diagrams in VS Code and that all rendered successfully. Minor label overlap and spacing limitations remain, and some screenshots did not capture the entire vertical diagram. Teammate review and Team 4 consistency review and handoff remain outstanding.

## Limits and follow-up

- The Section 13 content check above is based on the user's report of ChatGPT's independent review; Codex could not independently read the PDF. Confirm the required submission form and placement with Team 4.
- All eight final diagrams rendered in the user's VS Code preview. Remaining minor overlap, spacing and incomplete vertical screenshot coverage should be considered during teammate and integrated-document review.
- Team 4's current Govern-Repo implementation has not been independently reverified in this review. Reconfirm routing, retry policy, workspace lifecycle and artifact handling.
- S1.1, S4.1 and S4.2 remain separate unmerged PR work at baseline `4424251`. Pre-model security, Gitleaks history access and the unchanged-line High Bandit contract conflict remain open.
- AI output is draft material: validate claims against code, the frozen contract, ADRs and team decisions, and record subsequent reviews and changes in the log. Do not treat the existence of this note as completion of the separate final report.
