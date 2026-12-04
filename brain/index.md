# Index — YouTube Video Intelligence MCP

Map of content for the team's second brain (PARA). Start here.

## Projects
- [[yt-intel-mcp-release-1]] — release 1.0 of the MCP server
- Stage reviews: [[stage-review-1-requirements]] · [[stage-review-2-design]] · [[stage-review-3-testing-ci]]
- Build-phase reviews: [[phase-review-implementation]] · [[phase-review-skills-and-docs]]
- AI sessions: [[ai-session-2026-11-26-initial-build]] · [[ai-session-2026-11-27-video-to-playlist-gaps]] · [[ai-session-2026-11-27-skill-prompt]] · [[ai-session-2026-11-27-design-docs]] · [[ai-session-2026-11-27-testing-ci]] · [[ai-session-2026-11-28-sdlc-gaps]]

## Areas
- [[youtube-api-compliance]] — ongoing: API terms, quota, privacy

## Resources (research, distilled)
- YouTube: [[youtube-data-api-v3]] · [[video-metadata]] · [[channel-metadata]] · [[playlist-creation]] · [[quota-management]]
- Auth & security: [[oauth-2-0]] · [[api-security-and-error-handling]]
- Similarity: [[tf-idf-and-cosine-similarity]]
- MCP: [[mcp]] · [[mcp-servers-tools-and-resources]]
- Process: [[agent-skills-format]] · [[obsidian-para-second-brain]]

## Archive
- (empty)

## Inbox
- Unprocessed captures go to `inbox/`; run `brain-refine` to file them.

## How the vault and the skills fit together
```mermaid
flowchart LR
    ingest["brain-ingest (SK-3)"] -- "new research note" --> inbox["brain/inbox"]
    ingest --> res["brain/resources"]
    refine["brain-refine (SK-4)"] -- "PARA moves, merge duplicates, fix links" --> res
    refine --> archive["brain/archive"]
    query["brain-query (SK-5)"] -- "cited answers, ADR / SRS drafts" --> docs["docs/adr, SRS"]
    res --> query
    idx["brain/index.md + log.md"] --- res
    v2p["video-to-playlist (SK-1)"] -- "MCP prompt" --> server["MCP server"]
    lc["local-check (SK-2)"] -- "build, test, start, call, stop" --> server
```
