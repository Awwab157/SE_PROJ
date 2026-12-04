<!--
Source of docs/design.pdf. Rebuild the PDF with `python scripts/build_design_pdf.py` after every change to this file.
This document describes the design of the current system only. Decision records: docs/adr/.
Test architecture: docs/tests/test-plan.md. Knowledge base (Second Brain): brain/index.md.
Each Mermaid diagram is followed by a caption line "*Figure: ...*"; the PDF build numbers the figures.
-->

# YouTube Video Intelligence MCP Server — System Architecture and Design

## 1. Introduction

### 1.1 Purpose
This document describes the architecture and detailed design of the YouTube Video Intelligence MCP Server, release
1.0. It covers the system context, deployment, components, interfaces, main workflows, state, data, algorithms,
quota handling, error handling and security controls of the system as implemented.

### 1.2 System overview
The server is a local Model Context Protocol (MCP) server. An AI client (for example Claude Desktop) starts it as a
child process and calls its tools to:

- find videos similar to a given video (FR-1) and channels similar to a given channel (FR-2);
- recommend videos from the user's likes, subscriptions and playlists (FR-3);
- analyse the user's engagement over a period (FR-4);
- propose a playlist for given constraints and, after explicit human approval, create it on YouTube (FR-5).

All YouTube data comes from the official YouTube Data API v3 on behalf of one authorised user.

### 1.3 References
| Document | Content |
|---|---|
| Software Requirements Specification (`FINAL_SUBMISSION_SRS.pdf`) | Requirements referenced as FR-, NFR-, UI-, SK-, TQ- |
| API reference (`docs/api.md`) | Tool, resource and prompt schemas |
| Architecture decision records (`docs/adr/`) | Context and consequences of the decisions in section 16 |
| User guide (`docs/user-guide.md`) | Installation, client configuration, sign-in |

## 2. Design goals and constraints
- **Single user, local process.** The server acts for one authorised user (BR-1) and runs on that user's computer.
- **Official API only.** Only the YouTube Data API v3 is used: no scraping, no transcripts, no watch history. The API has
  no related-videos endpoint, so similarity is computed locally from public metadata.
- **Quota is a hard limit.** By default 10,000 units and 100 search calls per day. Every workflow reserves its
  worst-case cost before its first API call.
- **One kind of write.** The only write is the creation of a new playlist with its items, and only after explicit
  approval by the human. Existing videos and playlists are never modified or deleted.
- **Untrusted content.** Titles, descriptions, tags and channel names are data, never instructions.
- **Platform.** Python 3.11 or later, official MCP Python SDK, stdio transport. All state is kept outside the
  repository.

## 3. System context

```mermaid
flowchart LR
    user(["User"])
    client["AI client<br/>Claude / ChatGPT / Gemini"]
    server["yt-intel-mcp<br/>MCP server (local process)"]
    google[("Google OAuth 2.0")]
    yt[("YouTube Data API v3")]
    browser["System browser<br/>sign-in, local approval page"]
    keychain[("OS keychain")]
    state[("state.db<br/>~/.yt-intel-mcp")]
    user -- chat --> client
    client -- "MCP over stdio<br/>tools, resources, prompts" --> server
    server -- HTTPS --> yt
    server -- "PKCE, loopback" --> google
    server -- opens --> browser
    user -- "consent, approval code" --> browser
    server --> keychain
    server --> state
```
*Figure: System context.*

The user talks to the AI client; the client calls the server over MCP. The server reaches Google only over HTTPS and
uses the system browser for two human-facing steps: the OAuth consent screen and, when the client cannot show an
approval dialog, the local playlist-approval page.

## 4. Deployment and configuration

```mermaid
flowchart TB
    subgraph pc["User's computer"]
        subgraph clientproc["AI client process"]
            cl["MCP client"]
        end
        subgraph srvproc["python -m yt_intel_mcp (child process, stdio)"]
            srv["YTIntelMCPServer"]
            http["Loopback HTTP 127.0.0.1<br/>OAuth redirect + approval page"]
        end
        db[("~/.yt-intel-mcp/state.db<br/>dir 0700, file 0600")]
        kc[("OS keychain<br/>fallback: encrypted file 0600")]
        cfg["config/quota.yaml<br/>config/similarity.yaml"]
        skills["skills/video-to-playlist/SKILL.md"]
    end
    cl <-- "stdin/stdout JSON-RPC" --> srv
    srv --> db
    srv --> kc
    srv --> cfg
    srv --> skills
    srv -- HTTPS --> api[("googleapis.com")]
```
*Figure: Deployment.*

The client starts the server as a child process with `python -m yt_intel_mcp` (or the `yt-intel-mcp` console
script). Standard output carries the MCP transport, so all logging goes to standard error. The only network listeners
are short-lived loopback servers on `127.0.0.1` for the OAuth redirect and the approval page.

| Setting | Default | Purpose |
|---|---|---|
| `YT_INTEL_PROVIDER` | `live` | `live` uses the YouTube API; `fixture` uses synthetic offline data |
| `YT_INTEL_CLIENT_SECRETS` | — | Path to the OAuth "Desktop app" client file, kept outside the repository |
| `YT_INTEL_STATE_DIR` | `~/.yt-intel-mcp` | Directory of `state.db` and the token-file fallback; refused inside the repository |
| `YT_INTEL_CONFIG_DIR` | `config/` | Directory of `quota.yaml` and `similarity.yaml` |
| `YT_INTEL_LOCAL_APPROVAL` | `auto` | `disabled` turns off the local approval page |
| `YT_INTEL_FIXTURES` | `tests/fixtures/` | Fixture directory for the `fixture` provider |
| `config/quota.yaml` | — | Daily bucket limits, reset time zone and cost per API method |
| `config/similarity.yaml` | — | Scoring weights, result limits and retrieval limits |

## 5. Component architecture

```mermaid
flowchart TB
    client["MCP client"] -- "stdio JSON-RPC" --> server["server.py<br/>YTIntelMCPServer: 9 tools, 3 resources, 1 prompt"]
    server --> support["Server support<br/>schemas.py: pydantic input/output models<br/>approval.py: elicitation, local code page<br/>logging_utils.py: redacted stderr logs<br/>SKILL.md: served as MCP prompt"]
    server --> services["services/<br/>similar_videos, similar_channels,<br/>recommendations, engagement, playlist"]
    services --> sim["similarity.py<br/>TF-IDF + weighted score"]
    services --> quota["quota.py<br/>reserve / charge / release"]
    services --> cache["cache.py<br/>CachingProvider"]
    cache --> provider{{"providers/base.py<br/>YouTubeProvider"}}
    provider --> live["providers/live.py<br/>only googleapiclient import"]
    provider --> fixture["providers/fixture.py<br/>offline fixtures"]
    live --> yt[("YouTube Data API v3")]
    live --> auth["auth.py<br/>OAuth PKCE, keyring"]
    quota & cache & services --> db[("state.db (SQLite)")]
    auth --> keychain[("OS keychain")]
```
*Figure: Component view.*

| Module | Responsibility | Requirements |
|---|---|---|
| `server.py` | `build_app` wires storage, cache, quota, provider, authoriser and approval. `create_server` registers tools, resources and the skill prompt on `YTIntelMCPServer`, an `MCPServer` subclass that also turns input-schema failures into structured `invalid_input` results. Runs services in worker threads, logs per-tool timing, maps results and errors to MCP | FR-8, UI-1, UI-3, NFR-19 |
| `schemas.py` | Pydantic models for every tool input and output; normalises API resources (`video_from_api`, `channel_from_api`) | FR-8.3, FR-1.2 |
| `services/similar_videos.py` | FR-1 workflow: seed lookup, candidate search, scoring | FR-1 |
| `services/similar_channels.py` | FR-2 workflow: channel resolution (ID, @handle, `/channel/`, `/user/`, `/c/`), content-first ranking | FR-2 |
| `services/recommendations.py` | Interest profile from likes, subscriptions and playlists; candidate search; contributing signals | FR-3 |
| `services/engagement.py` | Top channels and categories, trends, duration buckets, period comparison, computed locally | FR-4 |
| `services/playlist.py` | Planner (topic search or `candidate_video_ids`), proposal store, approval state machine, idempotent creation | FR-5 |
| `similarity.py` | Tokenising, TF-IDF cosine, weighted video score, channel ranking, explanations | FR-1.4, FR-2 |
| `quota.py` | Cost table, plans, atomic reservation, per-call charging, ledger, Pacific-time reset | FR-6, TQ-6 |
| `cache.py` | `CachingProvider`: serves entries up to 24 h old, purges entries older than 7 days, never caches writes | FR-6.6, NFR-11 |
| `providers/base.py` | `YouTubeProvider` interface: 10 reads and 2 writes; no update, delete or history methods | SE-6, NFR-5 |
| `providers/live.py` | Google API client, HTTP error mapping, bounded retries for reads only | NFR-13, NFR-15 |
| `providers/fixture.py` | Synthetic JSON fixtures, call log, error injection | TQ-5 |
| `auth.py` | Installed-app OAuth (loopback, `state`, PKCE), incremental write scope, token storage, revocation | FR-7 |
| `approval.py` | MCP elicitation and the local one-time-code page | FR-5.6 |
| `ids.py`, `duration.py` | URL and ID parsing, ISO 8601 durations | FR-1.1, FR-2.1, FR-4.5 |
| `errors.py` | `YTIntelError` hierarchy with code, cause and next step | UI-3 |
| `storage.py`, `clock.py`, `config.py`, `logging_utils.py` | SQLite state outside the repository, injectable clock, YAML configuration, redacted logging | NFR-10, NFR-1 |

## 6. Provider abstraction

```mermaid
classDiagram
    class YouTubeProvider {
        <<abstract>>
        +get_videos(ids)
        +search_videos(query, filters, page_token)
        +search_channels(query, max_results)
        +get_channels(ids, for_handle, for_username)
        +list_channel_uploads(channel_id, max)
        +list_liked_videos(max_items)
        +list_subscriptions(max_items)
        +list_playlists(max_items)
        +list_playlist_items(playlist_id, max_items)
        +list_video_categories(region)
        +create_playlist(title, description, privacy)
        +add_playlist_item(playlist_id, video_id)
    }
    class LiveProvider {
        -authorizer
        -_execute(api_method, make_request, write)
    }
    class FixtureProvider {
        +calls
        +write_calls
        +inject_error(method, error, times)
    }
    class CachingProvider {
        -inner: YouTubeProvider
        -cache: Cache
    }
    YouTubeProvider <|-- LiveProvider
    YouTubeProvider <|-- FixtureProvider
    YouTubeProvider <|-- CachingProvider
    CachingProvider o-- YouTubeProvider : wraps
```
*Figure: Provider class diagram.*

Services only see `CachingProvider`, which wraps either `LiveProvider` or `FixtureProvider`, so the offline fixtures
replace the live API without any change to service code. `LiveProvider._execute` checks the scope, charges the active quota
reservation and sends the request; the module function `map_http_error` turns Google errors into `YTIntelError`s. The interface
has no method that could modify or delete existing content or read viewing history.

## 7. MCP interface

| Kind | Name | Writes to YouTube | Purpose |
|---|---|---|---|
| Tool | `find_similar_videos` | no | FR-1 ranked similar videos with scores and explanations; returns seed metadata for the skill's summary |
| Tool | `find_similar_channels` | no | FR-2 ranked similar channels; ambiguous `/c/` URLs return candidates |
| Tool | `recommend_videos` | no | FR-3 recommendations with contributing signals |
| Tool | `analyze_engagement` | no | FR-4 analysis for a period, with an optional comparison period |
| Tool | `propose_playlist` | no | FR-5 plan from a topic or from `candidate_video_ids`; the proposal is valid for 10 minutes |
| Tool | `create_playlist` | **yes** | FR-5 creation of one new playlist after human approval |
| Tool | `start_authorization`, `revoke_authorization`, `clear_cache` | no | FR-7 sign-in, revocation, deletion of cached data |
| Resource | `quota://status`, `config://server`, `proposal://{proposal_id}` | no | Quota per bucket, non-secret configuration, proposal view (never contains codes) |
| Prompt | `video-to-playlist` | no (the prompt itself) | Agent Skill SK-1; returns the steps of `skills/video-to-playlist/SKILL.md` with the validated video ID |

Every tool result has structured content and a short summary text (UI-1). Tool descriptions state whether the tool
writes to YouTube (NFR-19). Errors are returned as `isError` results with `code`, `cause` and `next_step` (UI-3,
section 13). Agent Skills are not registered as tools or resources (FR-8.5); the product skill is served as a prompt.

`create_playlist` returns one of these statuses: `completed`, `partial`, `approval_pending` (the local approval page
is open; the response never contains the code), `declined`, `cancelled`, `timed_out` (nothing written) and
`already_completed` (a repeated call returns the earlier result).

## 8. Key workflows

### 8.1 Read workflow with quota
The similar-videos workflow is shown; the similar-channels, recommendation and engagement workflows follow the same
pattern.

```mermaid
sequenceDiagram
    participant C as MCP client
    participant S as server.py
    participant V as similar_videos
    participant Q as QuotaManager
    participant P as CachingProvider
    participant Y as YouTube API
    C->>S: find_similar_videos(video, limit)
    S->>S: validate input<br/>(pydantic, parse_video_id)
    S->>V: run in worker thread
    V->>Q: reserve(plan, min_plan)
    alt minimum plan does not fit
        Q-->>C: quota_budget_exceeded<br/>(cost, limit, remaining), no API call
    end
    Q-->>V: Reservation
    V->>P: get_videos([seed])
    P->>Y: videos.list<br/>(charged before the call)
    V->>P: search_videos × N,<br/>list_channel_uploads
    Note over V,P: each optional call first<br/>checks Reservation.can_afford
    V->>P: get_videos(candidates)
    V->>V: score_videos<br/>(TF-IDF + weights)
    V->>Q: release_unused()
    V-->>S: result + quota_used
    S-->>C: summary text + structured content
```
*Figure: Read workflow with quota reservation.*

### 8.2 Playlist proposal and approval

```mermaid
sequenceDiagram
    actor U as User
    participant C as MCP client / model
    participant S as Server
    participant Q as Quota ledger
    participant Y as YouTube API
    C->>S: propose_playlist(topic, durations,<br/>language[, candidate_video_ids])
    S->>Q: reserve reads
    S->>Y: search.list, videos.list
    S-->>C: proposal (nothing written)
    C->>U: show proposal
    U->>C: "create it"
    C->>S: create_playlist(proposal_id)
    alt client supports elicitation
        S->>C: elicitation (proposal summary)
        C->>U: dialog
        U-->>C: accept / decline / cancel
        C-->>S: result
    else local approval
        S->>U: approval page on 127.0.0.1<br/>(summary + one-time code)
        S-->>C: approval_pending (no code)
        U->>C: types code
        C->>S: create_playlist(proposal_id,<br/>confirmation_code)
        S->>S: verify salted hash,<br/>single use
    else neither
        S-->>C: approval_unavailable (fail closed)
    end
```
*Figure: Playlist proposal and approval.*

A topic proposal reserves up to three `search.list` and three `videos.list` calls, of which at least one of each
must fit; further result pages are fetched only while the reservation allows. A proposal from `candidate_video_ids`
reserves a single `videos.list` call and makes no search. The proposal lists the items, `constraints_checked`,
`excluded`, `unmet_constraints` and `estimated_write_quota`. With elicitation, only an accept with `approve=true`
approves the proposal; a decline marks it `DECLINED`, and a cancel or timeout writes nothing.

### 8.3 Playlist creation

```mermaid
sequenceDiagram
    participant C as MCP client / model
    participant S as Server
    participant A as auth.py
    participant Q as Quota ledger
    participant Y as YouTube API
    Note over C,S: proposal is APPROVED
    S->>A: ensure write scope<br/>(incremental OAuth, first time only)
    A-->>S: write scope granted
    S->>Q: reserve 50 + 50 × n units<br/>(atomic, all or nothing)
    S->>S: claim proposal<br/>(CREATING, 2-min lease)
    S->>Y: playlists.insert
    S->>S: store playlist_id<br/>immediately
    loop each remaining video
        S->>Y: playlistItems.insert<br/>(never retried automatically)
    end
    S->>Q: release unused quota
    S-->>C: URL, completed / partial,<br/>privacy, quota used
```
*Figure: Playlist creation after approval.*

When a partial creation is resumed, the stored playlist is reused and only the remaining items are reserved
(50 units each), so a retry never creates a second playlist.

### 8.4 Agent Skill `video-to-playlist`

```mermaid
sequenceDiagram
    actor U as User
    participant C as MCP client / model
    participant S as Server
    U->>C: choose prompt<br/>video-to-playlist(video)
    C->>S: prompts/get video-to-playlist
    S-->>C: SKILL.md steps + validated video ID
    C->>S: find_similar_videos(video, 25)
    S-->>C: seed metadata + ranked similar videos
    C->>U: metadata-based summary, similar videos
    C->>S: propose_playlist(...,<br/>candidate_video_ids = similar IDs)
    S-->>C: proposal built only from those videos
    C->>U: proposal, "Create this playlist?"
    U->>C: yes
    C->>S: create_playlist(proposal_id)
    Note over S,U: approval and creation as in 8.2 and 8.3
    S-->>C: playlist URL, status, quota used
    C->>U: created playlist, short analysis
```
*Figure: Agent Skill video-to-playlist.*

The skill has seven steps: take the video, summarise it from metadata (labelled as not a transcript), list similar
videos, propose a playlist from them, obtain explicit confirmation, create the playlist, and analyse the result
(duration and fill, channels, categories, level mix, duration spread, quota used).

### 8.5 Authorisation

```mermaid
sequenceDiagram
    actor U as User
    participant S as Server (auth.py)
    participant B as Browser
    participant G as Google OAuth
    participant K as Keychain
    S->>S: create state +<br/>PKCE verifier/challenge (S256)
    S->>B: open consent URL<br/>(scope youtube.readonly)
    U->>B: sign in, consent
    B->>S: redirect to 127.0.0.1<br/>with code + state
    S->>S: check state
    S->>G: exchange code + verifier
    G-->>S: access + refresh token
    S->>K: store token
    Note over S,G: first create_playlist: same flow with<br/>scope youtube and include_granted_scopes
    Note over S,G: invalid_grant or damaged token store:<br/>reauthorization_required, then start_authorization
```
*Figure: OAuth authorisation.*

## 9. Proposal state machine

```mermaid
stateDiagram-v2
    [*] --> PROPOSED: propose_playlist
    PROPOSED --> APPROVED: elicitation accept / valid code
    PROPOSED --> DECLINED: elicitation decline
    PROPOSED --> EXPIRED: 10 min elapsed
    APPROVED --> EXPIRED: 10 min elapsed before creation
    APPROVED --> CREATING: claim (quota reserved)
    CREATING --> APPROVED: playlists.insert failed (nothing created)
    CREATING --> COMPLETED: all items inserted
    CREATING --> PARTIAL: some items failed / crash after insert
    PARTIAL --> CREATING: retry resumes with stored playlist_id
    COMPLETED --> COMPLETED: repeat returns existing result
    DECLINED --> [*]
    EXPIRED --> [*]
    COMPLETED --> [*]
```
*Figure: Proposal state machine.*

Every transition is a compare-and-set update on the stored state. A cancelled or timed-out approval leaves the
proposal in `PROPOSED`. After three wrong confirmation codes the code is cleared and a new one must be requested; the
state does not change.

## 10. Data model

```mermaid
erDiagram
    CACHE {
        text key PK "sha256(method, args)"
        text method
        text value "JSON"
        real fetched_at
    }
    QUOTA_LEDGER {
        text day PK "Pacific date"
        text bucket PK "search_calls or units"
        int consumed
        int reserved
    }
    RESERVATIONS {
        text id PK
        text day
        text label
        text created_at
        text status "active or closed"
        text remaining "JSON per bucket"
        text consumed "JSON per bucket"
    }
    QUOTA_EVENTS {
        int id PK
        text ts
        text reservation_id FK
        text api_method
        text cost "JSON"
    }
    PROPOSALS {
        text id PK
        text state
        text created_at
        text expires_at
        text updated_at
        text payload "title, privacy, items"
        text playlist_id
        text inserted "JSON list"
        text failed "JSON map"
        text code_hash "PBKDF2, never the code"
        text code_salt
        int code_attempts
        text lease_until
        text quota_used "JSON"
        text result "JSON"
    }
    RESERVATIONS ||--o{ QUOTA_EVENTS : records
    QUOTA_LEDGER ||--o{ RESERVATIONS : "aggregates per day"
```
*Figure: Entity-relationship model of state.db.*

All state is kept in one SQLite file. Cache entries are served for up to 24 hours; entries older than 7 days are
deleted when the server starts and on every cache write. Missing videos are cached as a marker, so they are not
requested again. `clear_cache` and `revoke_authorization` delete all cached entries.

## 11. Similarity and playlist selection
- **Video document:** title (twice), tags and description (first 2,000 characters), with URLs, English stop words and
  domain stop words removed. Documents are compared with TF-IDF (sublinear term frequency) and cosine similarity.
- **Video score** = 0.55 text cosine + 0.15 shared tags (Jaccard) + 0.10 same category + 0.05 same channel + 0.10
  duration closeness + 0.05 language match. The weights are read from `config/similarity.yaml`. Ties are broken by
  video ID, and each result explains its shared terms, tags and matching signals.
- **Channels:** each profile consists of the channel title (twice) and description plus the titles and descriptions
  (first 500 characters) of recent uploads; the seed profile also includes the tags of its uploads. Channels are ranked by content similarity rounded to three decimals;
  subscriber closeness (0.4), upload cadence (0.3) and language (0.3) only break ties, so they never outrank higher
  content similarity.
- **Recommendations:** an interest profile is built from liked videos (titles ×3, tags ×2), playlist items (titles
  ×2) and subscriptions (×1). Candidates are scored by TF-IDF cosine against the profile (0.6) plus liked-channel
  (0.2), subscribed-channel (0.1) and category (0.1) signals.
- **Playlist selection:** greedy fill by relevance, followed by a bounded subset-sum search when the fill is below
  90 % of the target. Durations are rounded up, so the total never exceeds the target. Items are ordered intro,
  intermediate, advanced according to title keywords.

## 12. Quota management

| Method | `search_calls` | `units` |
|---|---|---|
| `search.list` | 1 | 100 |
| `videos.list`, `channels.list`, `playlists.list`, `playlistItems.list`, `subscriptions.list`, `videoCategories.list` | 0 | 1 |
| `playlists.insert`, `playlistItems.insert` | 0 | 50 |

Both buckets reset at midnight Pacific Time. Before its first call, a workflow reserves a worst-case plan in one
`BEGIN IMMEDIATE` transaction across both buckets. Read workflows give a minimum plan that must fit; otherwise the
request fails with `quota_budget_exceeded` and makes no API call (TQ-6). Playlist creation reserves all-or-nothing.
The provider charges the reservation before every HTTP attempt, also when the request fails; unused quota is
released at the end. A `quotaExceeded` response from YouTube is never retried and marks the day as exhausted. Cache
hits cost nothing.

## 13. Error model

| Code | Raised when | Next step for the user |
|---|---|---|
| `invalid_input` | Input fails schema or ID validation (including wrong argument types), or the API rejects a request | Correct the input |
| `not_found` | Video, channel or playlist is private, deleted or unknown | Check the URL or ID |
| `forbidden` | YouTube refuses access to the item for this account | Check the item's privacy settings |
| `quota_budget_exceeded` | The reservation does not fit the remaining budget, or a call would exceed its reservation | Wait for the Pacific-time reset or lower the limit |
| `quota_exceeded` | YouTube reports quota exhaustion | Wait for the reset |
| `rate_limited` | HTTP 429 or a rate-limit reason after the read retries | Retry later |
| `transient_error` | HTTP 5xx or a network failure after the read retries, or Google unreachable during token refresh | Retry later |
| `authorization_required` | No stored authorisation, or the browser sign-in did not complete | Call `start_authorization` |
| `reauthorization_required` | `invalid_grant`, revoked or expired token, or a damaged token store | Call `start_authorization` |
| `write_scope_required` | A write is attempted with a token that lacks the write scope | Approve the playlist permission |
| `youtube_signup_required` | The Google account has no YouTube channel | Create a YouTube channel |
| `proposal_not_found`, `proposal_expired`, `proposal_declined`, `proposal_in_progress` | The proposal state does not allow the action | Propose again, or wait |
| `confirmation_invalid` | Wrong, reused or invalidated confirmation code | Use the code on the approval page |
| `approval_unavailable` | Neither elicitation nor the local approval page is available | Use a client with elicitation, or enable the local page |
| `internal_error` | Anything unexpected | Retry; check the redacted log |

Library messages and stack traces are never returned to the client.

## 14. Security design

| Threat | Control |
|---|---|
| Writes without the user's consent, including prompt injection in titles or descriptions | Only `create_playlist` writes. Approval comes from MCP elicitation or from a code shown outside the chat on a page served at a random path on `127.0.0.1`. Codes are single use, stored only as salted PBKDF2 hashes and invalidated after 3 wrong attempts. Without a safe approval channel the server fails closed |
| Over-broad OAuth access | `youtube.readonly` for all reads; `youtube` requested only at the first playlist creation; PKCE, `state` and a loopback redirect |
| Token or secret leakage | Tokens in the OS keychain, or in a Fernet-encrypted file (mode 0600) when no keychain backend exists; state directory refused inside the repository; redacted logs; no secrets in fixtures |
| Personal data exposure | Cached account data expires and is deleted by `clear_cache` and `revoke_authorization`; fixtures are synthetic |
| Unsafe input | Pydantic validation of every parameter; strict URL and ID parsers; HTML-escaped approval page |
| Destructive API use | The provider interface has no update or delete methods; only `providers/live.py` imports the Google client |
| Quota exhaustion | Atomic per-bucket reservation before the first call; no retry on `quotaExceeded`; writes never retried automatically |

The encrypted-file fallback keeps its key next to the data. It protects against accidental disclosure, not against an
attacker with access to the user's account, which is acceptable for a single-user desktop tool.

## 15. Concurrency and resilience
- Tool handlers run services in worker threads. Each SQLite operation opens its own short-lived connection, and
  updates that must be atomic use `BEGIN IMMEDIATE`.
- Proposal transitions are compare-and-set updates. `CREATING` holds a 2-minute lease, so a run that crashed can be
  resumed and two concurrent runs cannot both write.
- Reads are retried up to 3 times with jittered exponential backoff (at most 8 seconds) on HTTP 429, 5xx, rate-limit
  reasons and network errors. Writes and `quotaExceeded` are never retried.
- The playlist ID is stored immediately after `playlists.insert`, so a retry continues the same playlist instead of
  creating a second one.

## 16. Design decisions

| Decision | Choice | Rationale | Record |
|---|---|---|---|
| Runtime and SDK | Python 3.11+, official MCP Python SDK (`MCPServer`, `mcp>=2.3,<3`), stdio transport only | First-class Google API and scikit-learn libraries; local desktop use needs no network transport | ADR 0001 |
| Playlist confirmation | MCP elicitation, else a local one-time code, else fail closed | Approval must come from the human through a channel the model cannot forge | ADR 0002 |
| Quota | Per-bucket ledger with atomic reservation before the first call | Running out in the middle of a workflow is worse than refusing up front | ADR 0003 |
| Similarity | TF-IDF cosine plus weighted metadata signals | Explainable, deterministic and cheap; uses public metadata only | ADR 0004 |
| Storage | One SQLite file outside the repository; tokens in the OS keychain | No server process to run; tokens never enter the repository | ADR 0005 |
