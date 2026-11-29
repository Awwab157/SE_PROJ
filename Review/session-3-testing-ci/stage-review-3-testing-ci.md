---
title: Stage review 3 — testing and CI
type: stage-review
status: pending-human-review
created: 2026-11-27
---
# Stage review 3 — testing and CI

## Summary
| Deliverable | State | Where |
|---|---|---|
| Continuous testing and CI plan | done | `docs/tests/test-plan.md` |
| Results | local CI-equivalent run on 2026-11-27: 257 passed, 0 failed, coverage 90.87 % (gate 85 %), lint and validators clean, local-check 5/5 | `docs/tests/test-results.md` |
| Product skill video-to-playlist with test results | 6 scenarios (7 tests) automated through MCP: all PASS | `tests/system/test_skill_video_to_playlist.py`, `docs/tests/skill-evaluations.md` |
| Defect log with regression tests | 4 defects (D-001 to D-004), each with a passing regression test; `tests/unit/test_defect_log.py` enforces it | `docs/tests/defect-log.md` |
| Review note per stage | done | [[stage-review-1-requirements]], [[stage-review-2-design]], this note |

CI now has a coverage gate and keeps JUnit and coverage reports as artifacts; the live workflow keeps its JUnit report too.

## Decisions
- CI tests use only the fixture provider; the live API runs weekly in `live-api.yml` with a budget of 6 searches and 800 units (TQ-5).
- Coverage gate 85 % on `yt_intel_mcp`; modules that need the network, a browser or a keychain (`providers/live.py`, `approval.py`, `auth.py`) are covered by fake services and the live job instead.
- Defect rows must name an existing regression test (checked in CI).

## Links
- [[stage-review-2-design]] · [[quota-management]] · [[api-security-and-error-handling]] · [[playlist-creation]]