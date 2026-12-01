# Care-Beacon API Documentation

Complete REST API documentation for the Care-Beacon Cancer Information RAG System.

## Table of Contents

- [Base URL](#base-url)
- [Authentication](#authentication)
- [Rate Limiting](#rate-limiting)
- [API Endpoints](#api-endpoints)
  - [Root / Health](#root--health)
  - [Question Answering](#question-answering)
  - [Chat and Threads](#chat-and-threads)
  - [MCP Server](#mcp-server)
  - [System Statistics](#system-statistics)
  - [Cache Management](#cache-management)
- [Data Models](#data-models)
- [Error Handling](#error-handling)
- [Code Examples](#code-examples)

---

## Base URL

**Production**: `http://localhost:8000`
**API Version**: `2.0.0`

All endpoints are prefixed with `/api/v1` unless otherwise specified.

---

## Authentication

Currently, the API does not require authentication. Authentication will be added in a future release.

---

## Rate Limiting

Rate limiting is enforced by the Vercel firewall, before requests reach the API.

- **Limit:** 20 requests per 60 seconds per IP address, counted together across `POST /api/v1/ask` and `POST /api/v1/chat`.
- **When exceeded:** HTTP 429 from the platform edge until the 60-second window resets. The response comes from Vercel, not the API, so it uses Vercel's error shape (with an `x-vercel-mitigated: deny` header):
  ```json
  {"error": {"code": "429", "message": "Too Many Requests", "id": "..."}}
  ```
- **Separate from the daily spend cap,** which returns 429 `DailyLimitReached` on chat only (see [Chat and Threads](#chat-and-threads)).

---

## API Endpoints

### Root / Health

#### GET `/`

Get API information and available endpoints.

**Response** (HTTP 200):
```json
{
  "name": "Care-Beacon Cancer Information RAG API",
  "version": "2.0.0",
  "description": "Retrieval-Augmented Generation API for cancer information",
  "docs": "/docs",
  "health": "/api/health",
  "endpoints": {
    "ask": "/api/v1/ask",
    "health": "/api/health",
    "stats": "/api/v1/stats"
  }
}
```

---

#### GET `/api/health`

Check API health and service status. Performs a real Qdrant collection read and a Postgres `SELECT 1`, and reports whether OpenAI is answering. Returns HTTP 503 (`"status": "degraded"`) if Qdrant, Postgres or OpenAI is unavailable. Search, Chat and MCP all embed the question with OpenAI first, so an OpenAI outage takes all three down. A daily Vercel cron (`vercel.json`) calls it as a keepalive.

**OpenAI status** (`llm_client`, `api/src/observability/provider_status.py`) costs almost nothing:
- Every real embedding or chat call records its outcome in Redis. Health uses that outcome when it is under 10 minutes old.
- Otherwise health makes one 1-token embedding call (about $0.00000002, no retries, 5 s timeout). A Redis lock limits this to one probe per 10 minutes across all instances; without Redis, each instance caches the result for 60 s.
- The probe is a billable call on purpose: free endpoints such as `models.list` still answer when the account has no credits.
- Only failures that mean OpenAI isn't serving count: 401, 403, 429, 5xx, timeouts and connection errors. A 400 for one bad request does not.
- Only the error code is stored and returned, never an error message.

**Response** (HTTP 200):
```json
{
  "status": "healthy",
  "version": "4.0.0",
  "timestamp": "2026-11-30T10:30:00.123456",
  "services": {
    "vector_db": true,
    "redis_cache": true,
    "postgres": true,
    "llm_client": true
  },
  "errors": {},
  "llm_checked_at": "2026-11-30T10:28:41.551000Z"
}
```

**Response when OpenAI refuses calls** (HTTP 503):
```json
{
  "status": "degraded",
  "services": {"vector_db": true, "redis_cache": true, "postgres": true, "llm_client": false},
  "errors": {"llm_client": "insufficient_quota"},
  "llm_checked_at": "2026-11-30T10:28:41.551000Z"
}
```

**Service Status**:
- `true`: Service is healthy and operational
- `false`: Service is unavailable or unhealthy; `errors` gives the code (OpenAI's error code such as `insufficient_quota`, or `http_<status>`, `timeout`, `connection_error`)
- `llm_checked_at`: when OpenAI's status was last observed (a real call or the probe); `null` if unknown

---

### Question Answering

#### POST `/api/v1/ask`

Submit a medical question and receive an AI-generated answer with citations.

**Request Body**:
```json
{
  "question": "What are the symptoms of breast cancer?",
  "cancer_type": "Breast Cancer",
  "source": "BC Cancer",
  "max_results": 5,
  "min_similarity": 0.0
}
```

**Request Parameters**:

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `question` | string | **Yes** | - | Patient's medical question (3-500 characters) |
| `cancer_type` | string | No | null | Filter by specific cancer type (e.g., "Breast Cancer") |
| `source` | string | No | null | Filter by source: "BC Cancer" or "Canadian Cancer Society" |
| `max_results` | integer | No | 5 | Maximum source chunks to retrieve (1-10) |
| `min_similarity` | float | No | 0.0 | Minimum similarity threshold (0.0-1.0) |

**Response** (HTTP 200):
```json
{
  "question": "What are the symptoms of breast cancer?",
  "answer": "Common symptoms of breast cancer include lumps in the breast tissue, changes in breast shape or size, skin dimpling, nipple discharge, and changes in the skin texture. Early detection through regular self-examinations is important. [1][2]",
  "sources": [
    {
      "article_title": "Breast Cancer - Signs and Symptoms",
      "section": "Common Symptoms",
      "url": "https://www.bccancer.bc.ca/health-info/types-of-cancer/breast-cancer",
      "paragraph_index": 2,
      "text_excerpt": "The most common symptom of breast cancer is a new lump or mass in the breast. A lump that is painless, hard, and has irregular edges is more likely to be cancer...",
      "similarity_score": 0.89,
      "source": "BC Cancer"
    },
    {
      "article_title": "Breast Cancer Overview",
      "section": "Warning Signs",
      "url": "https://www.bccancer.bc.ca/health-info/types-of-cancer/breast-cancer",
      "paragraph_index": 5,
      "text_excerpt": "Changes in breast size or shape, skin dimpling, nipple retraction, and unusual discharge are important warning signs that should be evaluated by a healthcare provider...",
      "similarity_score": 0.85,
      "source": "BC Cancer"
    }
  ],
  "disclaimer": "This information is for educational purposes only and does not constitute medical advice. Please consult with a qualified healthcare provider for diagnosis and treatment recommendations.",
  "model": "gpt-4o-mini",
  "metadata": {
    "tokens_used": 523,
    "cost": 0.000261,
    "generation_time_ms": 1245.67,
    "cached": false,
    "sources_count": 2
  }
}
```

**Citation Format in Answer**:
- Citations are referenced as `[1]`, `[2]`, etc.
- Each number corresponds to a source in the `sources` array
- Sources are ordered by relevance (similarity score)

**Filtering Examples**:

1. **By Cancer Type**:
```json
{
  "question": "What are treatment options?",
  "cancer_type": "Lung Cancer"
}
```

2. **By Source**:
```json
{
  "question": "How is chemotherapy given?",
  "source": "BC Cancer"
}
```

3. **Combined Filters**:
```json
{
  "question": "What is immunotherapy?",
  "cancer_type": "Melanoma",
  "source": "Canadian Cancer Society"
}
```

4. **High Confidence Only**:
```json
{
  "question": "What causes cancer?",
  "min_similarity": 0.7
}
```
*Note: When `min_similarity` > 0, `max_results` automatically increases to 50 to return all qualifying sources.*

**Error Responses**:

**Validation Error** (HTTP 422):
```json
{
  "error": "ValidationError",
  "message": "Invalid request data",
  "detail": "Field 'question': String should have at least 3 characters",
  "timestamp": "2024-01-15T10:30:00Z"
}
```

**Server Error** (HTTP 500):
```json
{
  "error": "HTTPException",
  "message": "Failed to generate answer: OpenAI API error",
  "timestamp": "2024-01-15T10:30:00Z"
}
```

---

### Chat and Threads

Multi-turn conversational Q&A. Threads and messages are stored in Postgres (Neon).

**Owner key.** Every chat and thread endpoint requires an `X-Owner-Key` header containing a lowercase UUID (for example `3f2b8c1e-5d4a-4e7b-9a10-2c6d8e0f1a23`), generated by the client. A missing or malformed key returns HTTP 400. A thread belonging to a different owner returns HTTP 404 (it is indistinguishable from a missing thread).

#### POST `/api/v1/chat`

Send one chat turn and stream the answer as Server-Sent Events (`text/event-stream`).

**Request**:
```json
{
  "thread_id": null,
  "message": "What are common side effects of chemotherapy?",
  "settings": { "sources": ["BC Cancer", "Canadian Cancer Society"], "min_similarity": 0.3 },
  "include_full_text": false
}
```

| Field | Type | Notes |
|-------|------|-------|
| `thread_id` | string, optional | Omit to start a new thread. Unknown or foreign id returns 404. |
| `message` | string | 3 to 500 characters. |
| `settings` | object, optional | `sources` (non-empty list of configured sources) and `min_similarity` (0 to 1). Applies only when creating a thread; change it later with the settings endpoint. |
| `include_full_text` | boolean | When true, each citation in the `citations` frame also carries the full chunk text. |

**Response headers**: `X-Thread-Id` (the thread this turn belongs to), `Cache-Control: no-cache`.

**Frame contract.** Each frame is an SSE event; the stream order is `status*` → `citations` → `token*` → `done`, or an `error` frame at any point:

| Event | Data | Notes |
|-------|------|-------|
| `status` | `{"stage": "rewriting"}` | Only on follow-up turns, while the question is rewritten using the conversation. |
| `status` | `{"stage": "searching", "query": "..."}` | `query` is the (possibly rewritten) search query. |
| `status` | `{"stage": "ranking"}` | |
| `citations` | `{"citations": [...]}` | Numbered citations `[1]`, `[2]`, ... retrieved for this turn. |
| `token` | `{"text": "..."}` | A chunk of the answer; concatenate in order. |
| `done` | `{"thread_id", "message_id", "disclaimer"}` | Terminal frame on success. The answer is already saved. |
| `error` | `{"message": "..."}` | Terminal frame on failure. Generic text; internal details are never echoed. Any partial answer is saved with status `interrupted`. |

A title for a new thread is generated after `done` (best effort); fetch it with `GET /api/v1/threads`.

**Daily spend cap** (HTTP 429, returned before any stream starts). The cap counts all of today's UTC LLM and embedding spend across the app (chat **and** Search / `/api/v1/ask`), because every OpenAI call records into the same Redis daily cost counter. It is enforced on `POST /api/v1/chat` only; `/api/v1/ask` is never refused by it. Once that spend reaches `chat.daily_spend_cap_usd` (default $2.00 in `api/config/config.yaml`), chat is refused until midnight UTC:
```json
{
  "error": "DailyLimitReached",
  "message": "Today's chat limit has been reached. It resets at midnight UTC."
}
```

**Other errors**: 400 bad `X-Owner-Key`; 404 unknown thread; 422 invalid body; 503 `ServiceUnavailable` if Postgres is down. Per-IP rate limiting (20 requests / 60 seconds, shared with `/api/v1/ask`) is enforced by the Vercel firewall; see [Rate Limiting](#rate-limiting).

---

#### GET `/api/v1/threads`

List the owner's threads.

**Response** (HTTP 200):
```json
{
  "threads": [
    { "id": "...", "title": "Chemotherapy side effects", "last_activity_at": "2026-11-11T16:00:00Z", "message_count": 4 }
  ]
}
```

#### GET `/api/v1/threads/{id}`

Open a thread.

**Response** (HTTP 200): `{ "id", "title", "settings": {"sources", "min_similarity"}, "messages": [...] }`. Each message has `id`, `thread_id`, `role` (`user`, `assistant` or `settings`), `content`, `citations`, `settings_delta`, `status` (`complete` or `interrupted`), `tokens`, `cost` and `created_at`.

#### PATCH `/api/v1/threads/{id}`

Rename a thread. Body: `{"title": "New title"}` (trimmed, truncated to 200 characters, must not be blank). Response: `{"id", "title"}`.

#### DELETE `/api/v1/threads/{id}`

Delete a thread and its messages. Response: `{"ok": true}`.

#### PATCH `/api/v1/threads/{id}/settings`

Change a thread's retrieval settings. Body: `{"sources": [...], "min_similarity": 0.3}`. Response: `{"settings": {...}, "marker": <message or null>}`, where `marker` is a `settings` role message recorded in the thread when the settings changed.

---

### MCP Server

`POST /api/mcp` is a [Model Context Protocol](https://modelcontextprotocol.io) server, so AI agents (Claude Desktop, claude.ai, Claude Code and other MCP clients) can ask Care Beacon questions. It speaks MCP **2026-07-28** (stateless; `server/discover`, no `initialize` or session id) and still serves older clients that send `initialize`. Transport: Streamable HTTP with plain JSON responses: one POST, one JSON reply, no SSE.

**Status:** live in production since 2026-11-27 at `https://care-beacon-health.vercel.app/api/mcp`, with OAuth sign-in (Phase 3 of `docs/superpowers/plans/2026-11-16-mcp-server-plan.md`).

**Authentication: OAuth 2.1** (MCP 2026-07-28 authorization). [Descope](https://www.descope.com) is the authorization server (the Vercel Marketplace product *Descope MCP Auth*). Clients need only the URL:

1. A request without a token gets `401` with `WWW-Authenticate: Bearer resource_metadata="<origin>/.well-known/oauth-protected-resource/api/mcp", scope="ask"`.
2. The client reads that **Protected Resource Metadata** (RFC 9728, public; also served at `/.well-known/oauth-protected-resource`), which names the Descope MCP server as `authorization_servers`.
3. It signs the user in at Descope with PKCE, identifying itself with a **Client ID Metadata Document** (CIMD; Dynamic Client Registration is off), and sends `resource=<our /api/mcp URL>` (RFC 8707).
4. Every call carries `Authorization: Bearer <access token>`. The server checks the RS256 signature against Descope's JWKS, `iss`, `aud` (must be our `/api/mcp` URL), `exp`, a `sub`, and the `ask` scope (`mcp.oauth.scope` in `config.yaml`).

Configuration: OAuth is on when an issuer (`MCP_OAUTH_ISSUER`, the Descope MCP server's own issuer `https://api.descope.com/v1/apps/agentic/<project>/<server>`; falls back to the Marketplace's `DESCOPE_ISSUER`) and `MCP_RESOURCE_URL` (the canonical `https://<host>/api/mcp`, no trailing slash or query; it must equal the MCP Server URL set in Descope) are both set.

**Static keys** (automation only): `Authorization: Bearer <key>`, created with `make mcp-key NAME=<name>`, which prints the raw key once and a `name:sha256` entry for `MCP_API_KEYS` (comma-separated; only hashes are stored). Once OAuth is on, only the names `smoke` and `eval-harness` are accepted.

| Response | When |
|---|---|
| `401` + `WWW-Authenticate: Bearer resource_metadata=…, scope="ask"` | No token, or a static key that is wrong or (with OAuth on) not `smoke`/`eval-harness` |
| `401` + `WWW-Authenticate: Bearer error="invalid_token", …` | Bad signature, wrong `iss` or `aud`, expired, or no `sub` |
| `403` + `WWW-Authenticate: Bearer error="insufficient_scope", …` | Valid token without the `ask` scope |
| `503 {"error": "auth_unavailable"}` | Descope's discovery or JWKS can't be fetched (retry; the token may be fine) |
| `503 {"error": "mcp_disabled"}` | Neither OAuth nor `MCP_API_KEYS` is configured (fails closed) |
| `403 {"error": "forbidden_origin"}` | An `Origin` header other than `https://care-beacon-health.vercel.app`. Requests without `Origin` (server-to-server, such as Claude's connector) are allowed |
| `405` + `Allow: POST` | Any method other than POST |

#### Tool: `ask_care_beacon`

The same pipeline as `POST /api/v1/ask` (same retrieval, cache and cost accounting), with the Search page's defaults.

| Argument | Type | Default | Notes |
|---|---|---|---|
| `question` | string, 3–500 chars | required | One self-contained question |
| `sources` | array of `BC Cancer`, `Canadian Cancer Society`, `Cleveland Clinic` | all three | |
| `min_similarity` | number 0–1 | `0.5` | As on the Search page (a bare `/api/v1/ask` uses the config's 0.6) |
| `max_results` | integer 1–10 | `5` | A hard cap: the answer is written from, and cites, at most this many passages (the best-ranked ones). Unlike Search and `/api/v1/ask`, which return every passage above `min_similarity` when re-ranking is on |
| `include_source_text` | boolean | `false` | Adds each passage's full text |

Unknown arguments are rejected. Annotations: read-only, idempotent, closed-world.

**Result.** `structuredContent` (schema published as the tool's `outputSchema`):

```json
{
  "answer": "Fatigue is common during chemotherapy [1]. ...",
  "answered": true,
  "citations": [
    {"n": 1, "title": "Managing side effects", "section": "Fatigue", "section_url": null,
     "url": "https://www.bccancer.bc.ca/...", "source": "BC Cancer", "similarity": 0.81,
     "excerpt": "...", "text": null}
  ],
  "disclaimer": "This information is for educational purposes only. ...",
  "settings": {"sources": ["BC Cancer", "Canadian Cancer Society", "Cleveland Clinic"], "min_similarity": 0.5, "max_results": 5},
  "meta": {"model": "gpt-4o-mini", "cached": false, "cost_usd": 0.0005, "duration_ms": 14200, "trace_id": "..."}
}
```

- `[n]` refers to `citations[n-1]`. The number is the source's position in the list, the same numbering as the Search page. Sources that were retrieved but not cited are still listed.
- `section` is plain text. When the stored section was a markdown link, its URL is in `section_url`.
- `answered: false` (not an error) means no source met `min_similarity`.
- `content` has two text blocks: readable Markdown (the answer, a **Sources** list and the disclaimer), then the same JSON as `structuredContent`.

**Errors** come back as tool results with `isError: true`, a readable message and `structuredContent.error`:

| `error.code` | Meaning | Extra fields |
|---|---|---|
| `invalid_arguments` | An argument is outside the schema. No retrieval or LLM call is made | `field` |
| `rate_limited` | Per-caller limit (per signed-in user, or per static key): 10 calls/minute, 50/day (`mcp.rate_limit` in `config.yaml`) | `retry_after_s` |
| `daily_limit_reached` | MCP's own daily spend cap (`mcp.daily_spend_cap_usd`, $2.00), separate from Chat's | `resets_at` |
| `timeout` | No answer within 50 s | |
| `upstream_unavailable` | Qdrant, OpenAI or Redis failed | |

The rate limit and spend cap **fail closed**: if Redis can't be read, the call is refused. MCP spend is counted on its own daily counter and excluded from Chat's cap, so neither can close the other. The WAF rule `api-rate-limit` (20 requests / 60 s per IP, shared with `/api/v1/ask` and `/api/v1/chat`) also covers `/api/mcp`.

**Tracing:** each call is a Langfuse trace named `mcp_ask` (tag `mcp`, `user_id` = the caller: `oauth:<first 32 hex of SHA-256(sub)>` for a signed-in user, or the static key's name; metadata `channel: "mcp"`, client name and version, protocol version, arguments, `unmatched_markers`). The root shape matches `ask`, so the Search evaluators apply: the live rule scores uncached `mcp_ask` roots in production. `mcp_ask` is always the root span, because `build_server()` removes the MCP SDK's own tracing middleware, and each call flushes its trace before returning.

#### MCP privacy (shown at sign-in)

Signing in creates an account at Descope that holds your email address (or the identity you sign in with) and your consent for Claude to use Care Beacon. Care Beacon itself stores only a one-way pseudonym of your Descope user id, never your email. The questions you (or Claude) ask are kept in Care Beacon's Langfuse traces, as Search questions are, for quality review, and cached answers stay in Redis for up to an hour (`cache.ttl_seconds`). Don't include personal health details you wouldn't want stored. To stop access, disconnect the connector in Claude; your Descope account can be deleted on request.

---

### System Statistics

#### GET `/api/v1/stats`

Get system usage statistics including LLM costs, cache performance, and cost savings.

**Response** (HTTP 200):
```json
{
  "llm": {
    "total_calls": 1523,
    "total_tokens": 876543,
    "total_cost": 0.438271,
    "total_input_tokens": 654321,
    "total_output_tokens": 222222,
    "average_tokens_per_call": 575
  },
  "cache": {
    "total_queries": 2156,
    "cache_hits": 633,
    "cache_misses": 1523,
    "hit_rate": 0.2936,
    "total_cost_saved": 0.128691
  },
  "retrieval": {
    "total_cost": 0.002345
  },
  "total_cost": 0.440616,
  "total_cost_saved": 0.128691,
  "cost_reduction_percent": 22.6
}
```

**Metrics Explained**:

| Metric | Description |
|--------|-------------|
| `llm.total_calls` | Number of LLM API calls made |
| `llm.total_tokens` | Total tokens processed (input + output) |
| `llm.total_cost` | Total cost in USD for LLM API calls |
| `cache.hit_rate` | Percentage of queries served from cache (0-1) |
| `cache.total_cost_saved` | Estimated cost savings from cache hits |
| `cost_reduction_percent` | Overall cost reduction percentage |

---

#### POST `/api/v1/stats/reset`

Reset all statistics counters. **Use with caution** - this action cannot be undone.

**Response** (HTTP 200):
```json
{
  "message": "Statistics reset successfully",
  "timestamp": "2024-01-15T10:30:00Z"
}
```

---

### Cache Management

#### POST `/api/v1/cache/clear`

Clear all cached query results. **Use with caution** - this will cause all subsequent queries to hit the LLM API.

**Response** (HTTP 200):
```json
{
  "message": "Cache cleared successfully",
  "timestamp": "2024-01-15T10:30:00Z"
}
```

**Effects**:
- All cached question-answer pairs are deleted
- Next queries will be slower and more expensive
- Cache statistics are preserved
- Useful for testing or after data updates

---

## Data Models

### QuestionRequest

```typescript
{
  question: string;        // 3-500 characters, required
  cancer_type?: string;    // Optional filter
  source?: string;         // "BC Cancer" or "Canadian Cancer Society"
  max_results?: number;    // 1-10, default: 5
  min_similarity?: number; // 0.0-1.0, default: 0.0
}
```

### CitationResponse

```typescript
{
  article_title: string;       // Source article title
  section: string;             // Section within article
  url: string;                 // Full URL to source
  paragraph_index: number;     // 0-indexed paragraph number
  text_excerpt: string;        // Relevant text excerpt
  similarity_score: number;    // 0.0-1.0 relevance score
  source: string;              // "BC Cancer" or "Canadian Cancer Society"
}
```

### QuestionResponse

```typescript
{
  question: string;               // Original question
  answer: string;                 // Generated answer with citations
  sources: CitationResponse[];    // Source citations
  disclaimer: string;             // Medical disclaimer
  model: string;                  // LLM model used (e.g., "gpt-4o-mini")
  metadata: {
    tokens_used: number;          // Total tokens consumed
    cost: number;                 // Cost in USD
    generation_time_ms: number;   // Response time
    cached: boolean;              // Whether from cache
    sources_count: number;        // Number of sources used
  };
}
```

### ErrorResponse

```typescript
{
  error: string;        // Error type
  message: string;      // Human-readable error message
  detail?: string;      // Detailed error information
  timestamp: string;    // ISO 8601 timestamp
}
```

---

## Error Handling

### Error Types

| HTTP Code | Error Type | Description |
|-----------|------------|-------------|
| 400 | BadRequest | Invalid request format |
| 422 | ValidationError | Request validation failed |
| 429 | HTTPException | Rate limit exceeded |
| 500 | HTTPException | Internal server error |
| 500 | InternalServerError | Unexpected error occurred |

### Common Error Scenarios

1. **Question Too Short/Long**:
```json
{
  "error": "ValidationError",
  "message": "Invalid request data",
  "detail": "Field 'question': String should have at least 3 characters"
}
```

2. **Invalid max_results**:
```json
{
  "error": "ValidationError",
  "message": "Invalid request data",
  "detail": "Field 'max_results': Input should be less than or equal to 10"
}
```

3. **LLM API Error**:
```json
{
  "error": "HTTPException",
  "message": "Failed to generate answer: API rate limit exceeded",
  "timestamp": "2024-01-15T10:30:00Z"
}
```

---

## Code Examples

### Python

```python
import requests

# Basic question
response = requests.post(
    "http://localhost:8000/api/v1/ask",
    json={
        "question": "What are the symptoms of breast cancer?",
        "max_results": 5
    }
)

data = response.json()
print(f"Answer: {data['answer']}")
print(f"\nSources ({len(data['sources'])}):")
for i, source in enumerate(data['sources'], 1):
    print(f"[{i}] {source['article_title']} - {source['section']}")
    print(f"    Similarity: {source['similarity_score']:.2f}")
    print(f"    {source['url']}")
```

**With Filters**:
```python
# Filter by cancer type and source
response = requests.post(
    "http://localhost:8000/api/v1/ask",
    json={
        "question": "What are treatment side effects?",
        "cancer_type": "Lung Cancer",
        "source": "BC Cancer",
        "min_similarity": 0.7
    }
)
```

### cURL

```bash
# Basic question
curl -X POST "http://localhost:8000/api/v1/ask" \
  -H "Content-Type: application/json" \
  -d '{
    "question": "What are the symptoms of breast cancer?",
    "max_results": 5
  }'

# With filters
curl -X POST "http://localhost:8000/api/v1/ask" \
  -H "Content-Type: application/json" \
  -d '{
    "question": "What is radiation therapy?",
    "cancer_type": "Prostate Cancer",
    "source": "BC Cancer"
  }'

# Get statistics
curl "http://localhost:8000/api/v1/stats"

# Health check
curl "http://localhost:8000/api/health"
```

### JavaScript / TypeScript

```typescript
// Using fetch API
async function askQuestion(question: string, filters = {}) {
  const response = await fetch('http://localhost:8000/api/v1/ask', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      question,
      max_results: 5,
      ...filters
    })
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(`API Error: ${error.message}`);
  }

  return await response.json();
}

// Usage
try {
  const result = await askQuestion(
    "What are the symptoms of breast cancer?",
    { cancer_type: "Breast Cancer" }
  );

  console.log(result.answer);
  console.log(`Cost: $${result.metadata.cost.toFixed(6)}`);
  console.log(`Sources: ${result.sources.length}`);
} catch (error) {
  console.error('Failed to get answer:', error);
}
```

### React Hook Example

```typescript
import { useState } from 'react';

function useAskQuestion() {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const askQuestion = async (
    question: string,
    options = {}
  ) => {
    setLoading(true);
    setError(null);

    try {
      const response = await fetch('http://localhost:8000/api/v1/ask', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question, ...options })
      });

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.message);
      }

      return await response.json();
    } catch (err) {
      setError(err.message);
      throw err;
    } finally {
      setLoading(false);
    }
  };

  return { askQuestion, loading, error };
}

// Usage in component
function QuestionForm() {
  const { askQuestion, loading, error } = useAskQuestion();
  const [answer, setAnswer] = useState(null);

  const handleSubmit = async (e) => {
    e.preventDefault();
    const question = e.target.question.value;

    try {
      const result = await askQuestion(question);
      setAnswer(result);
    } catch (err) {
      console.error('Error:', err);
    }
  };

  return (
    <form onSubmit={handleSubmit}>
      <input name="question" placeholder="Ask a medical question..." />
      <button disabled={loading}>
        {loading ? 'Asking...' : 'Submit'}
      </button>
      {error && <div className="error">{error}</div>}
      {answer && <div className="answer">{answer.answer}</div>}
    </form>
  );
}
```

---

## Interactive Documentation

### Swagger UI

Access interactive API documentation at:
```
http://localhost:8000/docs
```

Features:
- Try out endpoints directly in the browser
- See request/response schemas
- Test different parameters
- View all available endpoints

### ReDoc

Alternative documentation interface:
```
http://localhost:8000/redoc
```

Features:
- Clean, professional documentation layout
- Detailed schema information
- Code samples in multiple languages
- Searchable endpoint list

---

## Best Practices

### 1. Caching

The API caches responses automatically. Identical questions return cached results:

```python
# First call - generates answer (slower, costs money)
response1 = ask_question("What is chemotherapy?")

# Second call - returns cached result (instant, free)
response2 = ask_question("What is chemotherapy?")

# Check if cached
print(response2['metadata']['cached'])  # True
```

### 2. Error Handling

Always implement proper error handling:

```python
try:
    response = requests.post(url, json=data, timeout=30)
    response.raise_for_status()
    result = response.json()
except requests.exceptions.Timeout:
    print("Request timed out")
except requests.exceptions.HTTPError as e:
    print(f"HTTP error: {e.response.status_code}")
    print(e.response.json())
except Exception as e:
    print(f"Unexpected error: {e}")
```

### 3. Source Filtering

Use filters to narrow down sources and improve response relevance:

```python
# General oncology question - use both sources
ask_question("What is cancer staging?")

# BC-specific programs - use BC Cancer only
ask_question(
    "What support programs are available?",
    source="BC Cancer"
)

# Specific cancer type - filter by type
ask_question(
    "What are treatment options?",
    cancer_type="Breast Cancer"
)
```

### 4. Response Time Optimization

```python
# Use min_similarity for high-confidence sources only
# This returns more sources but filters by quality
response = ask_question(
    "What causes lung cancer?",
    min_similarity=0.7
)

# Use fewer max_results for faster responses
response = ask_question(
    "What is a biopsy?",
    max_results=3
)
```

### 5. Cost Monitoring

```python
# Check statistics regularly
stats = requests.get("http://localhost:8000/api/v1/stats").json()

print(f"Total cost: ${stats['total_cost']:.4f}")
print(f"Cost saved: ${stats['total_cost_saved']:.4f}")
print(f"Cache hit rate: {stats['cache']['hit_rate']:.1%}")
```

---

## Performance

### Response Times

| Operation | Typical Time | Notes |
|-----------|-------------|-------|
| Cache hit | 50-100ms | Instant response from Redis |
| Cache miss | 1-3 seconds | Includes embedding + LLM generation |
| Embedding generation | 100-300ms | OpenAI API call |
| Vector search | 50-150ms | Local Chroma search |
| LLM generation | 1-2 seconds | OpenAI GPT-4o-mini |

### Optimization Tips

1. **Enable caching** - Reduces costs by 30-50%
2. **Use appropriate max_results** - Lower values are faster
3. **Filter by cancer type** - Reduces search space
4. **Batch similar questions** - Take advantage of caching

---

## Limits and Quotas

| Resource | Limit | Notes |
|----------|-------|-------|
| Request rate | 60/minute | Per IP address |
| Question length | 3-500 chars | Validation enforced |
| max_results | 1-10 | Default: 5 |
| min_similarity | 0.0-1.0 | Default: 0.0 |
| Response size | ~50KB avg | Varies by source count |
| Timeout | 30 seconds | Server-side timeout |

---

## Changelog

### Version 2.0.0 (2024-01-15)
- ✅ Migrated to FastAPI lifespan pattern
- ✅ Updated to Pydantic v2 (ConfigDict)
- ✅ Added source filtering (BC Cancer / Canadian Cancer Society)
- ✅ Improved error handling and validation
- ✅ 100% test coverage
- ✅ Zero deprecation warnings

### Version 1.0.0 (2024-01-01)
- Initial release
- Basic question answering
- Citation support
- Redis caching
- Vector search

---

## Support

For issues, questions, or feature requests:
- GitHub Issues: [github.com/care-beacon/issues](https://github.com/care-beacon/issues)
- Documentation: [docs/](../docs/)
- Email: support@care-beacon.example.com

---

**Last Updated**: 2024-01-15
**API Version**: 2.0.0
