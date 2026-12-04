# Testing and Quality of AI-Generated Code

**Project:** YouTube Video Intelligence MCP Server (`yt-intel-mcp` 1.0.0) · **Date:** 2026-12-04

## 1. Quality controls
| Control | How it works |
|---|---|
| **Layered offline tests** | Unit, integration, system (in-process MCP client), negative and security suites run against a synthetic `FixtureProvider`. The tests are deterministic, need no network and can count API calls exactly (for example "zero calls when over budget"). |
| **CI gate** (`ci.yml`) | `ruff`, `pytest` on Ubuntu and Windows with Python 3.11 and 3.12, an **85 % coverage minimum**, skill and brain validators, and a `gitleaks` secret scan. Every PR has to pass. |
| **Human review** | Every AI diff needs one approving review. The PR template asks which parts the AI generated and who reviewed them. |
| **AI session notes** | Every significant AI session gets a note: goal, what the AI did, what worked and what failed, and what a human still has to check. `validate_brain.py` makes these sections mandatory. |
| **Defect log + regression tests** | Each defect goes in `docs/tests/defect-log.md`. `tests/unit/test_defect_log.py` fails if a listed regression test is missing. |
| **Safety tests** | The security tests check that prompt-injection text in video metadata does nothing, that no playlist is written without approval, that OAuth scopes stay minimal, and that no secrets end up in files or logs. These are the riskiest places for code to be subtly wrong. |

## 2. Results
Last full recorded run (2026-11-27): **257 passed, 0 failed**, **90.87 % line coverage**, lint clean. CI was green
in all 8 runs on `main`. By level: unit 151, integration 34, system 17, negative 33, security 22. Coverage is lowest
in `providers/live.py` (60 %), `approval.py` (67 %) and `auth.py` (70 %), the code that talks to the real API, the
browser and the OS keychain.

## 3. What the defect log shows
We logged eight defects (D-001 to D-008), all Low or Medium severity, and each has a regression test.

- **2 were found by our own tests and tools.** The benchmark found D-001 (an unclosed SQLite handle on Windows) and
  the quota unit tests found D-002 (quota became available again after `quotaExceeded`).
- **6 were found only by checking the code against the requirements** (D-003 to D-008). They were missing skill
  inputs, raw SDK validation errors leaking to the user, malformed URLs returning `internal_error`, token-refresh
  failures with no next step, and cache entries outliving their 7-day limit. The full test suite was passing when
  these were found.

**Main lesson:** the tests checked what the code does, not what the SRS requires. High coverage did not catch missing behaviour or wrong error handling. Systematic audits against the
requirements were what found most of the real defects.

## 4. Other observations
- **What worked:** synthetic fixtures made the whole suite run offline and repeatably. Building phase by phase with
  lint and tests after each phase caught regressions early. Driving the `video-to-playlist` skill through real MCP
  calls tested the six evaluation scenarios end to end.
- **What did not work:**
  - The first build was done in one session instead of stopping for review after each phase, and it was committed
    to `main` without a PR.
  - One AI audit missed a requirement (exposing Agent Skills through the server).
  - Shell edits containing non-ASCII text broke and had to be redone with file-based scripts.
- **Gaps that remain:**
  - All six AI session notes are still marked `pending-human-review`.
  - The weekly `live-api.yml` job has never run, because the secrets are not set.
  - The skill has not yet been evaluated in a real client (Claude Desktop).
  - `test-results.md` has no full run recorded since the regression tests for D-005 to D-008 were added.

## 5. Recommendations
1. **Write some tests before writing code.** Write acceptance tests for each FR and NFR first, so the tests come
   from the requirements rather than from the code.
2. **Make the requirements audit a CI step.** Each FR in `docs/traceability.md` should point to at least one test
   that exists and is named.
3. **Finish the human reviews.** Review the six AI session notes and mark them reviewed, starting with
   `playlist.py`, `approval.py`, `auth.py` and `quota.py`.
4. **Test what the offline suite cannot reach.** Set the live-API secrets, record a first live run, and add
   targeted tests for the auth and approval paths.
5. **Update the recorded results.** Re-run the suite and record it in `docs/tests/test-results.md`.
