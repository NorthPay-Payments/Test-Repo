# Sprint 2 retrospective

## Start

- TBD

## Stop

- TBD

## Continue

- TBD

## One improvement for the next sprint

- **Improvement:** TBD
- **Owner:** TBD
- **Measure:** TBD

## Follow-up on Sprint 1 improvement

- Sprint 1's retro did not record an improvement, so there is nothing to follow up. Track one this time.

## Suggested topics

Facts from the repository for the team to discuss. The answers above are the team's to write.

- **Merging came in one burst.** 12 of the sprint's pull requests merged on 2026-12-10, most of them stacked on each other, so integration problems showed up late.
- **Mutation testing found real gaps.** Runs on decision-logic pull requests found untested rules in the secret scanner (#29), the Bandit wrapper (#28) and the pipeline wiring (#48).
- **The sandbox needs Linux.** The network-isolated test sandbox does not run on Windows, so its tests ran only in CI until WSL2 was set up. Everyone running end-to-end tests locally needs WSL2 or Linux.
- **S2.4 waited on the stories before it.** S2.4 needed S1.2, S2.2 and S2.3 first, and it was not finished: T2.4.2 needs a real model client.
