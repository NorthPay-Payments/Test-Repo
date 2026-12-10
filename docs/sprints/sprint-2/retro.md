# Sprint 2 retrospective

Draft written 2026-12-10 by Ryan Fagan from the suggested topics below, for the team to confirm or change.

## Start

- **Test the way other teams use us:** install with a plain `pip install` and run through Team 4's orchestrator before saying a release is ready. Doing this on 2026-12-10 found the missing pytest (#56), the 404 tests on the real repository (#57) and Team 2's schema path, before Kiefer hit them.
- **Test against the real Target_Repo, not only our fixtures.** The fixtures hid both the missing helper (#53) and the route names (#57).
- **Write decisions down when they are made:** committed points, who demoed what, and feedback. This review had to be rebuilt from pull requests.

## Stop

- **Merging everything at the end:** 12 pull requests merged on 2026-12-10, most stacked on each other.
- **Treating a passing replay as proof the agent works:** a hand-made recording passed while the real model wrote tests with no assertions (#53).

## Continue

- **Mutation testing on decision-logic pull requests:** it found real gaps in #28, #29 and #48, and in #54, #55 and #57.
- **Small, verified pull requests with an AI_LOG entry each.**
- **Fixing other teams' reports quickly:** #22 for the configuration bug, and #55 to #57 on the same day as Kiefer's report.

## One improvement for the next sprint

- **Improvement:** before telling another team to install or reinstall, run NP-101 (correct and seeded change) through a fresh `pip install` and `adapter.run` on a copy of Target_Repo.
- **Owner:** Ryan Fagan
- **Measure:** in Sprint 3, no bug reported by another team that this run would have caught. Checked at the Sprint 3 retro.

## Follow-up on Sprint 1 improvement

- Sprint 1's retro did not record an improvement, so there is nothing to follow up. Track one this time.

## Suggested topics

Facts from the repository for the team to discuss. The answers above are the team's to write.

- **Merging came in one burst.** 12 of the sprint's pull requests merged on 2026-12-10, most of them stacked on each other, so integration problems showed up late.
- **Mutation testing found real gaps.** Runs on decision-logic pull requests found untested rules in the secret scanner (#29), the Bandit wrapper (#28) and the pipeline wiring (#48).
- **The sandbox needs Linux.** The network-isolated test sandbox does not run on Windows, so its tests ran only in CI until WSL2 was set up. Everyone running end-to-end tests locally needs WSL2 or Linux.
- **S2.4 waited on the stories before it.** S2.4 needed S1.2, S2.2 and S2.3 first, and it was not finished: T2.4.2 needs a real model client.
