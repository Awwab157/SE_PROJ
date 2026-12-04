# Report sections 5 and 6: Skills, second brain and AI-assisted development

## 5. Agent skills and second brain usage

### What skills were made

  -----------------------------------------------------------------------
  Skill                               What it does
  ----------------------------------- -----------------------------------
  **video-to-playlist (SK-1)**        Turns one video into a playlist:
                                      metadata-based summary, similar
                                      videos, proposal, creation only
                                      after explicit user approval.

  **local-check (SK-2)**              Builds, lints, tests, starts the
                                      server on fixtures and calls one
                                      tool.

  **brain-ingest (SK-3)**             Records research as a note with
                                      sources, requirement IDs and links.

  **brain-refine (SK-4)**             Files inbox notes, merges
                                      duplicates, fixes broken links.

  **brain-query (SK-5)**              Answers only from the notes, with
                                      citations, and drafts ADRs.
  -----------------------------------------------------------------------

### How we used the skills

-   **video-to-playlist** is the product skill. The server serves it as
    an MCP prompt. We ran 6 scenarios through MCP on the fixture
    provider (approve, code approval, decline, expiry, injected
    instructions in a description, video with no metadata). All pass. A
    run in a real client is still pending.
-   **local-check** was run before pull requests. It passed 5/5 steps,
    including lint and the offline tests.
-   **brain-ingest** created the 12 research notes.
-   **brain-refine** and **brain-query** were tested on a copy of the
    vault with seeded problems (misplaced note, duplicate, broken link)
    and three questions. All passed. The AI ran these checks, so they
    need human confirmation.

### How we used the brain

-   **Research first.** The `brain/` vault (Obsidian, PARA) holds 12
    research notes, each with sources and the requirement IDs it
    supports. They fed the design and code. For example, the quota note
    records that `search.list` is charged in both quota buckets and
    keeps an open TBD on the 100-unit cost.
-   **Process record.** Three stage reviews and two phase reviews record
    what worked, what did not and what to change. Six AI-session notes
    record what the AI did and what a human must review. An index and a
    dated log tie it together.
-   **Kept honest.** `validate_brain.py` runs in CI and checks required
    sections, sources, requirement IDs and broken links. The research
    sources still need a human check.

## 6. AI-assisted development

### Where it helped

-   It built release 1.0 phase by phase (code, synthetic fixtures,
    tests, docs). **257 tests passed at 90.87% coverage.**
-   Tests and an audit found real defects, each with a regression test:
    an unclosed SQLite connection (D-001), quota reopening after
    `quotaExceeded` (D-002), and two gaps in video-to-playlist (D-003,
    D-004).
-   It wrote `architecture.md` with 12 diagrams and a script that builds
    the PDF from it.

### Where it went wrong

-   The whole build ran in one session, not one phase at a time, and was
    committed straight to `main` without a PR. We then added branches,
    required reviews, a PR template listing AI-generated parts, and
    AI-session notes.
-   The first audit missed that skills must be exposed through the
    server. We fixed it by serving `video-to-playlist` as an MCP prompt.
-   Commits carried an AI co-author trailer, so history was rewritten on
    2026-11-28. We now state AI-generated parts in the PR instead.
-   The AI could not check GitHub Actions or live-API results, so a
    human has to record them.

**An instance of human need.** The project statement requires the server
to expose Agent Skills, but FR-8.5 forbids registering them as tools or
resources. The AI could not resolve this, so a human chose the MCP
prompt route and the AI then implemented it. A human still has to
confirm that this is an acceptable reading of FR-8.5.
