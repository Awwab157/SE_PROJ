<!--
Project report (submission). Source for Project_Report.pdf, built with:
    python scripts/build_report_pdf.py
Content follows the team's shared report document of 4 December 2026.
-->

# YouTube Video Intelligence MCP Server: Project Report

## 1. Summary

We built and released version 1.0 of a local MCP server, `yt-intel-mcp` 1.0.0: a Python 3.11+ server that talks to the AI client over stdio and uses the official YouTube Data API v3. It lets an AI client find, analyse and curate YouTube videos for one signed-in user, and it creates a playlist only after the human approves it. Team details are on the cover page.

**Problem statement.** AI assistants cannot see a user's YouTube data, and YouTube has no API that finds similar videos. The task was an MCP server that an AI client (Claude, ChatGPT or Gemini) can call to:

- find videos similar to a given video, and channels similar to a given channel;
- recommend videos from the user's likes, subscriptions and playlists;
- analyse the user's viewing interests over a period;
- propose a playlist that meets duration and language limits, and create it only after explicit human approval.

The constraints were strict. We could use only the official API, with no scraping and no transcripts, and a hard daily quota of 10,000 units and 100 searches. We had to use OAuth with minimal scopes and treat all video text as untrusted. We also had to package Agent Skills (`video-to-playlist` plus four engineering skills) and keep a Second Brain knowledge base.

**Result in one line.** All eight functional requirement groups are implemented. 287 offline tests pass with 91% coverage, and eight defects were found and fixed, each with a regression test. Section 10 lists what remains open.

## 2. Scope and FR status

Six of the eight FR groups are done and two are partial; none is missing. Each partial item works in our tests but has a known gap in a real deployment, described in the Notes column.

| FR group | Sub-reqs | Status | Notes |
|---|---|---|---|
| FR-1 Similar videos | 7 | Done | Watch, Shorts, youtu.be and embed URLs or IDs; local TF-IDF cosine plus weighted metadata; each result explains its score |
| FR-2 Similar channels | 6 | Done | Channel ID, @handle, `/channel/`, `/user/` and `/c/` inputs; ranked by content first. A hidden subscriber count is returned as `null` rather than omitted |
| FR-3 Recommendations | 8 | Done | Interest profile from likes, playlists and subscriptions; each recommendation lists its contributing signals |
| FR-4 Engagement analysis | 7 | Done | Top channels and categories, trends, duration buckets, comparison of two periods; ISO 8601 durations |
| FR-5 Playlist creation | 10 | Done | Proposal under total-duration, maximum-video-length and language limits. Approval through MCP elicitation or a one-time code on a local page. Fails closed, never auto-retries writes, resumes partial runs |
| FR-6 Quota management | 8 | Partial | Two daily buckets, atomic reservation and rejection before the first call all work. `search.list` is charged 100 units, but FR-6.1 says 1 unit; ADR 0003 records this as a deliberate, conservative open item |
| FR-7 Authorisation | 5 | Partial | PKCE loopback OAuth, read-only scope first, write scope added later, keychain storage, revocation. A real-client test found that re-authorisation fails once the write scope has been granted (a scope-mismatch error in `oauthlib`). Fix planned as D-009 |
| FR-8 MCP tools and interface | 5 | Done | 9 tools, 3 resources, 1 prompt; structured results and errors; Agent Skills served as an MCP prompt, not as tools |

The Agent Skills are also delivered. `video-to-playlist` (SK-1) is the product skill. `local-check`, `brain-ingest`, `brain-refine` and `brain-query` (SK-2 to SK-5) support engineering.

## 3. Architecture and key design decisions

The server is one local Python process that the AI client starts and talks to over stdio. Each request passes through four layers: the MCP layer, a workflow service, a quota and cache layer, and a provider that is the only code allowed to call Google. The full design, with 11 UML, ER and sequence diagrams, is in `docs/architecture.md` and `docs/design.pdf`.

```mermaid
flowchart TB
    client["AI client<br/>(Claude, ChatGPT, Gemini)"] -- "stdio" --> mcp["MCP layer<br/>server.py, schemas.py"]
    mcp --> read["Read services<br/>similar videos, similar channels,<br/>recommendations, engagement"]
    mcp --> pl["Playlist service<br/>(only write path)"]
    human(["User approval<br/>elicitation or one-time code"]) -.-> pl
    read --> qc["Quota, cache, similarity<br/>quota.py, cache.py, similarity.py"]
    pl --> qc
    qc --> prov{{"Provider interface"}}
    prov --> live["LiveProvider"]
    prov --> fix["FixtureProvider<br/>(tests)"]
    live --> yt[("YouTube Data API v3")]
    qc --> db[("SQLite state")]
    classDef write stroke-width:2.4px,fill:#e2e2e2;
    class pl write;
```
*Figure: Component view: four layers, one write path.*

The playlist service, highlighted, is the only path that writes to YouTube. Tests swap in `FixtureProvider` without changing any service code.

**Main parts**

- **MCP layer (`server.py`, `schemas.py`).** Registers 9 tools, 3 resources and the `video-to-playlist` prompt. Every input and output is a pydantic model. Errors come back as structured results with `code`, `cause` and `next_step`; raw library messages are never shown.
- **Services.** Five workflows: similar videos, similar channels, recommendations, engagement and playlist. The playlist service holds a proposal state machine: PROPOSED → APPROVED → CREATING → COMPLETED or PARTIAL, with DECLINED and EXPIRED as terminal states.
- **Quota, cache and similarity.** The ledger reserves each workflow's worst-case cost atomically before its first call. The cache serves responses for 24 hours and deletes them after 7 days. Similarity is computed locally with TF-IDF and weighted metadata.
- **Providers.** `LiveProvider` is the only module that imports the Google client. `FixtureProvider` serves synthetic JSON, so every test runs offline.
- **State.** One SQLite file in `~/.yt-intel-mcp`, outside the repository. OAuth tokens are kept in the OS keychain, with an encrypted file as fallback.

**Key design decisions** (each recorded as an ADR in `docs/adr/`)

| Decision | Choice | Why |
|---|---|---|
| Runtime (ADR 0001) | Python 3.11+, official MCP SDK, stdio only | Good Google and scikit-learn libraries; a desktop tool needs no network server |
| Playlist approval (ADR 0002) | MCP elicitation, else a one-time code on a local page, else refuse | Approval must come from the human through a channel the model cannot fake, even if a video description contains injected instructions |
| Quota (ADR 0003) | Per-bucket ledger with atomic reservation | Refusing up front is better than running out between creating a playlist and adding its items |
| Similarity (ADR 0004) | TF-IDF cosine (0.55) plus tags, category, channel, duration and language | Explainable, deterministic and cheap; YouTube has no related-videos API |
| Storage (ADR 0005) | One SQLite file outside the repo; tokens in the keychain | No database server to run; tokens can never be committed |

Two smaller choices mattered a lot in practice. The write scope is requested only when the first playlist is created, so read features never hold write access. The playlist ID is stored right after it is created, so a retry resumes the same playlist instead of making a duplicate.

## 4. Testing and quality of AI-generated code

All 287 offline tests pass with 91.28% line coverage, against a CI minimum of 85% (run of 4 December 2026). Even so, most real defects were found by auditing the code against the SRS, not by the tests.

**Quality controls**

| Control | How it works |
|---|---|
| Layered offline tests | Unit, integration, system (an in-process MCP client), negative and security suites run against a synthetic `FixtureProvider`. They are deterministic, need no network, and can count API calls exactly (e.g. "zero calls when over budget") |
| CI gate (`ci.yml`) | `ruff`, `pytest` on Ubuntu and Windows with Python 3.11 and 3.12, the 85% coverage gate, the skill and brain validators, and a `gitleaks` secret scan on every PR |
| Human review | Every AI diff needs one approving review; the PR template asks which parts were AI-generated |
| Defect log + regression tests | Each defect is logged in `docs/tests/defect-log.md`; a unit test fails if the regression test named there is missing |
| Safety tests | Prompt-injection text in metadata does nothing; no playlist is written without approval; scopes stay minimal; no secrets in files or logs |

**Results by level**

| Level | Tests | What it covers |
|---|---|---|
| Unit | 152 | IDs, durations, similarity, quota, cache, playlist logic, validation |
| Integration | 34 | Services with fixtures, quota with proposals, error mapping |
| System | 17 | FR-1 to FR-5 through MCP, the `video-to-playlist` chain, prompt and resources |
| Negative | 62 | Bad and malformed input, private videos, `quotaExceeded`, expired tokens, rate limits |
| Security | 22 | Scopes, secrets, injection, approval bypass |

Coverage is lowest in `providers/live.py` (60%), `approval.py` (67%) and `auth.py` (70%). That is the code that talks to the real API, the browser and the OS keychain, which offline tests cannot reach.

**What the defect log shows.** Eight defects (D-001 to D-008) were logged, all Low or Medium, each with a regression test:

- **Two were found by our own tools.** The benchmark found an SQLite file handle left open on Windows (D-001). Quota unit tests found that quota became available again after `quotaExceeded` (D-002).
- **Six were found only by auditing against the requirements** (D-003 to D-008), while the full suite was passing: inputs the skill needed but did not get; raw SDK validation errors reaching the user; malformed URLs returning `internal_error`; token-refresh failures with no next step; and cache entries outliving their 7-day limit.
- **A ninth defect** appeared only in a real Claude Desktop session: re-authorisation fails after the write scope has been granted. No offline test exercises Google's real token response.

**Main lesson.** Our tests checked what the code does, not what the SRS requires, so high coverage missed both missing behaviour and wrong error handling. Requirement audits and real-client runs found the defects that mattered.

## 5. Agent skills and second brain usage

We wrote five Agent Skills: one product skill that the server exposes, and four that supported our own engineering. A 12-note Obsidian vault held the research behind the design.

| Skill | What it does | How we used it |
|---|---|---|
| `video-to-playlist` (SK-1) | Takes one video through a metadata-based summary, similar videos and a playlist proposal, then creates the playlist only after explicit approval | Served by the server as an MCP prompt. Six scenarios pass through MCP on fixtures: approve, approve by code, decline, expiry, injected instructions in a description, and a video with no metadata. Also used in Claude Desktop to build a real 10-video GitHub playlist |
| `local-check` (SK-2) | Builds, lints, tests, starts the server on fixtures and calls one tool | Run before pull requests; passes all 5 steps |
| `brain-ingest` (SK-3) | Records research as a note with sources, requirement IDs and links | Created the 12 research notes |
| `brain-refine` (SK-4) | Files inbox notes, merges duplicates, fixes broken links | Tested on a copy of the vault seeded with a misplaced note, a duplicate and a broken link; all fixed |
| `brain-query` (SK-5) | Answers only from the notes, with citations, and drafts ADRs | Answered three test questions with citations; drafted ADR text |

**How we used the brain**

- **Research first.** The `brain/` vault (PARA layout) holds 12 research notes, on topics such as the YouTube API, quota, OAuth, TF-IDF and MCP. Each lists its sources and the requirement IDs it supports, and the notes fed the design directly. For example, the quota note records that `search.list` is charged in both buckets and keeps the 100-unit cost question open.
- **Process record.** Three stage reviews, two phase reviews and six AI-session notes record what worked, what did not, and what a human still had to check. An index and a dated log tie them together.
- **Kept honest.** `validate_brain.py` runs in CI. It checks required sections, sources, requirement IDs and broken wikilinks, so the brain cannot drift into unsourced notes. The research sources themselves still need a human check.

## 6. AI-assisted development

Humans and AI worked on the project together from start to finish. An AI coding assistant (Claude Code) drafted much of the code, tests and documentation, and helped audit the system against the SRS. Team members set the process, made the design and requirement decisions, reviewed every AI-generated change, and ran the steps the AI could not, such as signing in to YouTube in a real client. The AI contributed speed; human judgement and review kept the result correct.

## 7. Team process

Each member owned one part of the work, as shown below.

**Communication.** The team coordinated work through GitHub (issues, pull requests and reviews) and used a group chat for day-to-day discussion.

**Contribution**

| Member | Roll number | Role and contribution |
|---|---|---|
| Awwab Ghole | BT2024033 | Design and coding of the project |
| Avi Mathur | BT2024026 | Testing |
| Muzhaib Manzoor | BT2024129 | Requirements engineering and testing |
| Tanmay Dixit | BT2024016 | Review and coding of the project |

## 8. Challenges

The hardest problems were not algorithms. They were the edges where our code met Google, the AI client, the operating system and each other's work.

**Technical**

- **No related-videos API.** Similarity had to be built from public metadata alone (TF-IDF plus weighted signals) and stay explainable.
- **A tiny quota.** 100 searches and 10,000 units a day forced the reservation design, the cache, and rejecting a workflow before it makes any call.
- **A safe write path.** Playlist approval had to resist prompt injection inside video descriptions. It also had to work in clients without elicitation, which led to the local one-time-code page.
- **Windows specifics.** A SQLite file stayed locked (D-001). Smart App Control blocked a freshly installed `cryptography` library. Non-ASCII text broke shell edits.
- **Real OAuth behaviour.** Google merges previously granted scopes into new tokens, which our library rejects (FR-7 defect). Google also expires tokens in "Testing" mode after 7 days.

**Team and coordination**

- **Missing process at the start.** The first build landed on `main` in one session without a PR, so branch, review and PR rules had to be added afterwards.
- **Contributors stepping on each other.** A commit to another area deleted the generated `docs/api.md`, and no check caught it; the final audit did.
- **Uneven ownership.** Most code came from one member with AI help, so reviewers had to read large AI diffs they had not written.

**AI-related**

- **Confident but incomplete output.** Audits and documents generated by AI missed requirements, or stated things the code did not do, until checked line by line against the SRS.
- **What the AI could not reach.** It could not see GitHub Actions results, live-API runs or a real Claude Desktop session, so those steps fell to humans.
- **Review load.** Every AI diff needs human review, which takes time.

## 9. Learnings and individual reflections

Our shared lesson: tests written from the code prove the code is consistent, not that it is correct. Correctness came from the requirements, from reviews and from running the real thing.

- **Awwab Ghole (design and coding).** Designing the hard parts first made the rest straightforward: the quota reservation, the approval state machine and the provider boundary. AI sped up the coding, but I had to check every generated claim against the SRS and the code. The real-client OAuth failure showed me that integration points need tests against real behaviour, not only fixtures.
- **Avi Mathur (testing).** Writing negative and edge-case tests taught me to ask what happens when an input is wrong rather than whether a feature works. Fixtures made tests fast and repeatable, but I learned which risks they cannot cover: real OAuth, the browser and live quota.
- **Muzhaib Manzoor (requirements and testing).** A precise SRS paid off. Requirement IDs on every note, test and ADR made gaps visible during audits. I also learned that an ambiguous requirement, such as FR-8.5 against the project statement, needs a recorded human decision before anyone codes it.
- **Tanmay Dixit (review and coding).** Reviewing large AI-generated diffs is real work. A checklist tied to the SRS and the ADRs worked better than reading line by line. Recording each review in the brain kept decisions traceable when files later changed.

## 10. Limitations and future work

Version 1.0 is complete for a single user on a desktop. The open items below are mostly about real-world integration rather than missing features.

| Limitation | Future work |
|---|---|
| Re-authorisation fails once the write scope has been granted (FR-7); the OAuth redirect line in the log includes the one-time code | Fix as D-009 and D-010: accept the scopes Google actually grants, silence the redirect log, add regression tests |
| `search.list` costs 100 units against FR-6.1's 1 unit | Confirm against the Google Cloud quota page and update `config/quota.yaml` |
| Similarity uses shared words only; weak across languages; no transcripts by design | Try embeddings, if an approved, local model fits the constraints |
| The weekly live-API job has never run (secrets not set); macOS untested | Set the CI secrets, record a first live run, add a macOS runner |
| One user per installation; stdio only | Out of scope for 1.0; would need per-user token storage and a remote transport |
| Six AI-session notes are still marked `pending-human-review`; no `v1.0.0` release tag | Finish the reviews, update `test-results.md`, tag the release |
