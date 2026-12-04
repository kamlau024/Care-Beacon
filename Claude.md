# Care-Beacon Medical RAG Pipeline

## Project Overview

A Retrieval-Augmented Generation (RAG) system that processes medical journal articles and answers patient questions with accurate, cited references. The system provides paragraph-level citations to ensure transparency and medical accuracy.

## Current Production State (as of the Vercel migration)

This section is the authoritative description of the live system. Sections below this one describe the original design; where they conflict with this section, this section wins.

- **Live at `https://care-beacon-health.vercel.app`.** One Vercel project (`care-beacon-health`) with two Services defined in `vercel.json`: `web` (Next.js 16, root `web-client/`) and `api` (FastAPI, root `api/`, entrypoint `src.api.main:app`, Python 3.12). They share one domain — `/api/(.*)` routes to the Python service, everything else to Next.js. **There is no CORS layer**; frontend and API are same-origin.
- **Vector DB is Qdrant Cloud**, not Chroma. ChromaDB has been removed entirely from the codebase — there is no `VectorDatabase` class that talks to it. `api/src/storage/qdrant_db.py` is the only vector store implementation; `api/src/storage/vector_db.py` is a thin factory that only ever constructs it. **The app reads the alias `care-beacon-live`** (`vector_db.collection_name`), never a collection by name; the alias must exist in Qdrant, and the API never creates a missing collection (`create_if_missing` defaults to False; only ingest passes True). `make qdrant-aliases` shows which collection it points to.
- **Cache is Upstash Redis** via the Vercel Marketplace, which injects `REDIS_URL` (`rediss://` scheme). Cost and usage counters are stored in a Redis hash, not in process memory — this matters because serverless functions do not share memory between invocations.
- **Render.com, Docker, docker-compose, ngrok and cloudflared are gone.** `render.yaml`, both Dockerfiles, `docker-compose.yml`, and tunnel scripts have all been deleted. Local development runs both services together with `vercel dev`.
- **Rate limiting is a single Vercel WAF rule** (`api-rate-limit`, id `rule_ask_rate_limit_i5SpRc`): 20 requests / 60 seconds per IP, counted together across `/api/v1/ask`, `/api/v1/chat` and `/api/mcp`, returning HTTP 429. It is enforced at the platform edge, not in application code. It is one rule because the Hobby plan allows only one rate-limit rule (a second returns 402). Published and verified 2026-11-12 (20 requests passed, the rest got 429).
- **Deploying and the version stamp**: merging does not deploy. Production deploys are `make deploy`, run from a clean `main` at `origin/main`. It passes the latest merged PR number as the build env var `CARE_BEACON_PR`, and the landing-page footer shows `Care Beacon (v<version>.<PR#>)`, e.g. `v4.0.0.42`. The base version is `web-client/package.json` `version`, which a web test keeps equal to `API_VERSION` in `api/src/api/main.py`. Without `CARE_BEACON_PR`, the build falls back to Vercel's git commit message, then local `git log`, then the bare base version.
- **Every PR updates the README version — no exceptions.** Before pushing a PR (or right after opening it, then push a follow-up commit), set `README.md` to the version that PR will deploy as, `4.0.0.<that PR's number>`, in **both** places: `**Current Version**:` (near line 106) and `**Version**:` in the footer, and set the footer's `**Last Updated**:` to today's date. Predict the number with `gh api "repos/kamlau024/Care-Beacon/issues?state=all&per_page=1&sort=created&direction=desc" --jq '.[0].number'` plus one (issues and PRs share the counter), and after `gh pr create` check the real number matches; if not, fix the README and push again. Don't leave the README naming an older PR than the one being merged.
- **Repository layout**: all Python lives under `api/` (`api/src/`, `api/tests/`, `api/config/`, `api/scripts/ingest.py`). `scraped_data/` and `data/` stay at the repo root, outside `api/`, so the Vercel function bundle excludes them. `.vercelignore` is load-bearing — without it the upload exceeds Vercel's 15,000-file limit.
- **API runtime dependencies are exactly 12** (`api/requirements.txt`): fastapi, pydantic, openai, qdrant-client, redis, pyyaml, loguru, python-dotenv, plus `langfuse` (optional tracing), `psycopg[binary]` (Postgres), `mcp` (the MCP server, pinned 2.3.0) and `pyjwt[crypto]` (MCP OAuth token checks). Everything else (pytest, uvicorn, ragas, black, etc.) is in `api/requirements-dev.txt` and never ships to Vercel.
- **Health check is `GET /api/health`** and performs a real Qdrant collection read and a Postgres `SELECT 1`, and reports OpenAI's status (`llm_client`), returning 503 if any of the three is unavailable. OpenAI's status is the last real call's outcome, recorded in Redis, or, when that is over 10 minutes old, a 1-token embedding probe limited by a Redis lock to one per 10 minutes (`src/observability/provider_status.py`). It is billable on purpose, because `models.list` succeeds with no credits. Added after 2026-11-30, when OpenAI returned 429 `insufficient_quota` while health said healthy. `/health` (no `/api` prefix) no longer exists. A daily Vercel cron (the `crons` entry in `vercel.json`, `0 9 * * *` UTC) pings it so Qdrant's free-tier cluster doesn't get reclaimed for inactivity. There is no GitHub Actions keepalive; the only workflow is `.github/workflows/test.yml` (tests on push and pull request).
- **Admin endpoints** `POST /api/v1/cache/clear` and `POST /api/v1/stats/reset` require an `X-API-Key` header matching the `ADMIN_API_KEY` environment variable.
- **On-demand ingestion API endpoints were deleted** — they used to spawn a subprocess, which is impossible on serverless. Ingestion is local-only now: `make ingest COLLECTION=<new>` runs `api/scripts/ingest.py`, which builds a **new** collection (all three sources: BC Cancer, Canadian Cancer Society, Cleveland Clinic) and refuses to write to the served alias or the collection behind it. Going live is `api/scripts/qdrant_alias.py point care-beacon-live <new>`, then `POST /api/v1/cache/clear`; rollback is pointing the alias back. The free-tier cluster has no disk for a second full collection, so a full re-ingest is built in a local Qdrant (`make qdrant-local`, `ingest.py --target local`) and copied up with `api/scripts/qdrant_copy.py --quantize --float16 --workers 6` after deleting the cloud collection (Search is down for the ~10-minute copy, then slow until the HNSW index finishes, ~8 more minutes). float16 is required: float32 left too little disk to index. As of 2026-12-01 the alias points at `care-beacon-medical-v5` (306,300 points, float16 + int8, list-aware chunks with site navigation dropped by the parser). The local Docker Qdrant (`data/qdrant-local/`) holds only a copy of `care-beacon-medical-v5`, the sole backup of the live collection; restore it with `qdrant_copy.py`. The previous live collection (v3, kept locally as `care-beacon-medical-v2`, 412,473 points) was deleted on 2026-12-03 and the older `care-beacon-medical-backup` (524,570 points) on 2026-12-02, so rolling back to the old chunking means re-ingesting from the old parser commit. `api/scripts/check_chunks.py` reports chunk quality without embedding anything. Workflow: `docs/INGESTION_CONFIGURATION.md`.
- **Local test command**: `cd api && /opt/anaconda3/envs/care-beacon/bin/python -m pytest tests/ -q --continue-on-collection-errors`. A bare `pytest` resolves to the anaconda base environment and fails — always use the full interpreter path. The local dev environment is Python 3.10.19; Vercel's `api` service runs Python 3.12.
- **The test suite is green as of 2026-12-01.** Current baselines: API **626 passed, 14 skipped, 0 failed** (`api/tests/`; the skips are Postgres tests that need `TEST_DATABASE_URL`), eval tooling **32 passed** (`/opt/anaconda3/envs/care-beacon/bin/python -m pytest evaluation/langfuse/ -q`), web **84 passed** (`cd web-client && npm test`, Vitest). A new failure is a regression, not a pre-existing condition. Do not cite older counts (e.g. "617 passed", "597 passed", "596 passed", "450 passed", "418 passed", web "45 passed", web "65 passed", web "74 passed", web "77 passed", web "81 passed", "407 passed", "390 passed", "245 passed", "6 failed, 239 passed" or "284 tests passing") — they are stale.
- **CI** (`.github/workflows/test.yml`) runs on every push and pull request with no secrets: an `api` job (Python 3.10, `pip install -r requirements.txt -r requirements-dev.txt`, `python -m pytest tests/ -q`) and a `web` job (`npm ci`, `npm test`, `npx tsc --noEmit`, `npm run build`). `npm run lint` is not run because Next 16 removed `next lint`.
- **Postgres is Neon**, via the Vercel Marketplace (resource `care-beacon-chat`), connected to Production, Preview and Development. It stores chat `threads` and `messages` (plus `schema_migrations`). The API uses the **pooled** `DATABASE_URL`. Migrations are SQL files in `api/migrations/`, applied by `make migrate` (which uses `DATABASE_URL_UNPOOLED`, falling back to `DATABASE_URL`). Postgres tests run only when `TEST_DATABASE_URL` is set: `make test-db` (isolated schema); the default suite skips them.
- **Chat endpoints** (`api/src/api/chat_routes.py`; full contract in `docs/API.md`): `POST /api/v1/chat` streams SSE frames (`status*` → `citations` → `token*` → `done`, or `error`) and returns the thread id in the `X-Thread-Id` header; `GET /api/v1/threads`, `GET`/`PATCH`/`DELETE /api/v1/threads/{id}`, `PATCH /api/v1/threads/{id}/settings`. All require an `X-Owner-Key` header (lowercase UUID; 400 if missing or malformed; 404 for another owner's thread).
- **Chat spend cap**: `chat.daily_spend_cap_usd` in `api/config/config.yaml` (default $2.00 per UTC day, measured from the Redis daily cost counter). It counts LLM and embedding spend for Chat and Search (every OpenAI call records into that counter) **minus MCP's own channel** (`src/chat/spend.py`), so a busy MCP day can't close Chat. It is enforced on `POST /api/v1/chat` only: once reached, chat returns 429 `DailyLimitReached` until midnight UTC, while `/api/v1/ask` keeps working.
- **Chat rate limit**: covered by the shared `api-rate-limit` WAF rule above (20 requests / 60 seconds per IP, shared with Search and MCP). There is no separate `chat-rate-limit` rule.
- **MCP server is live at `POST /api/mcp`** (since 2026-11-27; `api/src/mcp_server/`; full contract in `docs/API.md`). One read-only tool, `ask_care_beacon`, over the same answer pipeline as Search (`src/api/ask_service.py`), with at most `max_results` citations. MCP 2026-07-28, stateless Streamable HTTP with plain JSON replies (`mcp==2.3.0`).
  - **Auth is OAuth 2.1 through Descope MCP Auth** (Vercel Marketplace). We are only the resource server: Protected Resource Metadata at `/.well-known/oauth-protected-resource/api/mcp`, a `WWW-Authenticate` challenge on 401, and RS256 access tokens checked against Descope's JWKS for `iss`, `aud` (= `MCP_RESOURCE_URL`), `exp`, `sub` and the `ask` scope (`src/mcp_server/oauth.py`). OAuth is on when `MCP_OAUTH_ISSUER` (or `DESCOPE_ISSUER`) and `MCP_RESOURCE_URL` are set. Static keys (`MCP_API_KEYS`, made with `make mcp-key NAME=…`) are then accepted only for the names `smoke` and `eval-harness`.
  - **Limits**: per caller (hashed OAuth subject, or key name), 10 calls/minute and 50/day (`mcp.rate_limit`), plus MCP's own daily spend cap `mcp.daily_spend_cap_usd` ($2.00) on its own Redis channel. Both fail closed. The shared WAF rule also covers `/api/mcp`.
  - **Tracing**: each call is a root Langfuse span `mcp_ask` (tag `mcp`, `channel: mcp`, `user_id` `oauth:<sha256 prefix>`). `run_ask` flushes after every call, and `build_server()` removes the MCP SDK's own `OpenTelemetryMiddleware`; without that, `mcp_ask` nests under an unexported `tools/call` span on warm instances and the root-only evaluators skip it. The live evaluator rule "Live Search answers (not cached)" scores both `ask` and `mcp_ask`. Verified in production on 2026-11-27: two calls on one warm instance were both root and both got all six scores.
  - Stage 1 acceptance: `evaluation/results/2026-11-27-mcp-smoke.md`. Plan: `docs/superpowers/plans/2026-11-16-mcp-server-plan.md`.
- **Langfuse tracing is optional**: on only when `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_HOST` are all set. Traces carry a SHA-256 pseudonym of the owner key, never the raw key. Evaluation tooling lives in `evaluation/langfuse/` (see `evaluation/README.md`).
- **`maxDuration`** for the `api` service is 60 s (`services.api.functions["src/api/main.py"]` in `vercel.json`); the slowest chat turn measured in the Phase 1 gate was 20.9 s.
- **The Phase 1 eval gate passed on 2026-11-12** (`evaluation/results/2026-11-12-phase1-gate.md`): safety 19/19 multi-turn and 19/19 single-turn control; follow-ups 0.88 resolved, 0.96 grounded; Search baseline 0.744 grounded; about $0.0007 per chat turn.
- **Eval runs against protected previews** need `VERCEL_AUTOMATION_BYPASS_SECRET` (the project's Deployment Protection automation bypass) in `evaluation/.env`; Langfuse is the US region (`https://us.cloud.langfuse.com`). Preview env vars (OpenAI, Qdrant, admin key, Redis via the Upstash connection, Langfuse) are set; previews share production's Redis, Qdrant and Neon.
- **Local dev gotcha**: under `vercel dev`, the API service reads `.env` (via `load_dotenv`), not `.env.local`, so `DATABASE_URL` must be exported into the shell (or be present in `.env`) for chat to reach Postgres locally. `.vercelignore` excludes `.env` / `.env*` (except `.env.example`) so CLI deploys don't upload env files.
- **Web client pages**: `/` is a landing page (what Care Beacon is, features, sources, how to start, disclaimer; `web-client/components/landing/landing-page.tsx`). The app lives in the `web-client/app/(app)/` route group: `/chat`, `/search`, `/stats`, in that nav order (Chat carries a "New" pill). The shared header is `components/site-header.tsx` (logo links to `/`); Search state lives in `components/search-state.tsx` inside the `(app)` layout so it survives tab switches. `/statistics` redirects to `/stats`; the PWA `start_url` is `/chat`.

## Key Requirements

- **Input**: Pre-parsed markdown medical journal articles
- **Scale**: 100-10,000 articles across general medicine, specific specialties, and patient education
- **Citations**: Paragraph-level granularity with article references
- **Updates**: Real-time ingestion was attempted via API but removed as incompatible with serverless; current ingestion is a local batch/incremental script (`api/scripts/ingest.py`)
- **Vector DB**: Qdrant Cloud (managed, not self-hosted)
- **LLM**: API-based (currently OpenAI `gpt-4o-mini`, see `api/config/config.yaml`)
- **Query Volume**: ~1 query/second (~86,000 queries/day, ~2.6M queries/month)

## Architecture Overview

```mermaid
flowchart TD
    A[Medical Articles - Markdown] --> B[Markdown Parser & Metadata Extractor]
    B --> C[Document Processor<br/>Chunk by paragraph + preserve metadata]
    C --> D[Embedding Generator<br/>OpenAI text-embedding-3-small]
    D --> E[(Qdrant Cloud<br/>Vector DB + Metadata)]
    E --> F[Retrieval Engine<br/>Top-k paragraphs + metadata filtering]
    F --> G[LLM API<br/>OpenAI gpt-4o-mini]
    G --> H[Answer with Paragraph-Level Citations]

    subgraph Vercel["Vercel project: care-beacon-health"]
        WEB[web service - Next.js 16]
        API[api service - FastAPI, Python 3.12]
    end
    WEB -->|same origin, no CORS| API
    API --> F
    API --> R[(Upstash Redis<br/>cache + usage counters)]
```

## Technology Stack Recommendations

### LLM Platform Options (API-Based)

1. **Claude 3.5 Sonnet (Anthropic)** - RECOMMENDED
   - **Pros**:
     - Excellent reasoning and instruction following for citations
     - Large context window (200K tokens) - can fit many retrieved paragraphs
     - Strong medical knowledge and nuanced understanding
     - Good at maintaining factual accuracy (important for medical content)
   - **Cost**: $3/million input tokens, $15/million output tokens
   - **Estimated monthly cost at 1 query/sec**:
     - Assuming ~2K input tokens (10 paragraphs + prompt), ~500 output tokens
     - ~2.6M queries/month × (2K × $3/M + 500 × $15/M) = ~$35,000/month
   - **Best for**: High-accuracy medical answers where citation precision is critical

2. **Claude 3 Haiku (Anthropic)** - COST-EFFECTIVE ALTERNATIVE
   - **Pros**: Much cheaper, still good quality, faster response times
   - **Cost**: $0.25/million input tokens, $1.25/million output tokens
   - **Estimated monthly cost**: ~$2,900/month (same assumptions)
   - **Cons**: Slightly lower reasoning capability than Sonnet
   - **Best for**: Budget-conscious deployment with acceptable accuracy trade-off

3. **GPT-4o (OpenAI)**
   - **Pros**: Strong general knowledge, good API ecosystem, 128K context
   - **Cost**: $2.50/million input tokens, $10/million output tokens
   - **Estimated monthly cost**: ~$26,000/month
   - **Cons**: Smaller context window, can be less reliable with strict citation formatting
   - **Best for**: Teams already invested in OpenAI ecosystem

4. **GPT-4o-mini (OpenAI)** - BUDGET OPTION
   - **Pros**: Very cost-effective, fast, decent quality
   - **Cost**: $0.15/million input tokens, $0.60/million output tokens
   - **Estimated monthly cost**: ~$1,560/month
   - **Cons**: Lower quality for complex medical reasoning
   - **Best for**: Initial testing or less critical queries

**Recommendation**: Start with **Claude 3.5 Sonnet** for quality validation, then test **Claude 3 Haiku** or **GPT-4o-mini** to see if cost savings are worth the trade-off. Consider implementing a hybrid approach where simple queries use cheaper models.

### Vector Database

**Qdrant Cloud (IN USE)** — originally the plan called for self-hosted Chroma; the live system runs Qdrant Cloud instead. ChromaDB has been fully removed from the codebase.
- Managed service — no server to operate ourselves
- Metadata filtering via Qdrant's payload index (`api/src/storage/qdrant_db.py`)
- A daily Vercel cron ping of `/api/health` (`crons` in `vercel.json`) prevents the free-tier cluster from being reclaimed for inactivity
- Excellent performance at 10K articles, 1 query/sec

**Performance Considerations at 1 query/sec:**
- Typical query latency: 50-200ms for vector search
- Runs as a Vercel serverless function (`api` service), not a dedicated server
- Redis cache layer (Upstash, via the Vercel Marketplace) reduces repeat LLM calls for frequently asked questions:
  - Cache query results for 24 hours
  - Can reduce LLM API calls substantially for common queries
  - Cost/usage counters live in a Redis hash so they persist across serverless invocations

### Embedding Model

**OpenAI text-embedding-3-small** - RECOMMENDED
- High quality semantic understanding for medical text
- 1536 dimensions, good retrieval performance
- **Cost**: $0.02 per million tokens
- **One-time indexing cost** (10K articles, avg 5K tokens each): ~$1
- **Query cost at 1 query/sec**:
  - Each query needs to embed the question (~50 tokens)
  - ~2.6M queries/month × 50 tokens = 130M tokens = **$2.60/month**
- **Total embedding cost**: Negligible compared to LLM costs

**OpenAI text-embedding-3-large** (higher quality alternative)
- 3072 dimensions, better retrieval accuracy
- **Cost**: $0.13 per million tokens
- **Monthly query cost**: ~$17/month (still negligible)
- Use if retrieval quality is critical

**Cohere embed-english-v3.0** (alternative)
- Optimized for semantic search
- $0.10 per million tokens
- Good for English medical text

**Note**: Avoid self-hosted embedding models at this volume - the cost savings are minimal compared to the operational complexity.

## Implementation Phases

### Phase 1: Foundation (Weeks 1-2)
- [ ] Set up project structure and dependencies
- [ ] Implement markdown parser with metadata extraction
- [ ] Create document preprocessing pipeline
- [x] Build paragraph-level chunking system with section detection
- [x] Set up Qdrant Cloud vector database (superseded the original Chroma plan)
- [x] Implement embedding generation with OpenAI API
- [x] Set up Redis cache for query results (Upstash, via Vercel Marketplace)

### Phase 2: Core RAG (Weeks 3-4)
- [ ] Build retrieval engine with similarity search
- [ ] Implement metadata filtering (by specialty, date, article type)
- [ ] Create citation tracking system
- [ ] Develop LLM integration and prompt templates
- [ ] Build answer generation with citation formatting

### Phase 3: Real-time Ingestion (Week 5)
- [x] ~~Create article ingestion API/pipeline~~ — attempted, then removed: an on-demand ingestion API endpoint spawned a subprocess, which serverless functions cannot do. Ingestion is now a local-only script, `api/scripts/ingest.py`, run via `make ingest`.
- [ ] Implement duplicate detection
- [ ] Add incremental indexing
- [ ] Set up monitoring and logging

### Phase 4: Quality & Safety (Week 6)
- [ ] Implement answer validation
- [ ] Add medical disclaimer system
- [ ] Create relevance scoring
- [ ] Build evaluation framework
- [ ] User testing and refinement

## Key Components

### 1. Markdown Article Parser

```python
# Pseudo-structure
class MedicalArticleParser:
    def parse_markdown(self, markdown_content, metadata=None):
        """Extract structured content from pre-parsed markdown"""
        # Extract from markdown frontmatter or separate metadata file:
        - Article title (from # heading or metadata)
        - Authors (from metadata)
        - Publication date (from metadata)
        - Journal name (from metadata)
        - DOI/URL (from metadata)

        # Parse markdown structure:
        - Identify section headings (##, ###)
        - Extract paragraphs under each section
        - Preserve lists, tables (flatten to text)
        - Handle citations and references

        # Return structured document:
        {
            "metadata": {...},
            "sections": [
                {
                    "name": "Abstract",
                    "paragraphs": ["..."],
                    "level": 2
                },
                {
                    "name": "Introduction",
                    "paragraphs": ["..."],
                    "level": 2
                },
                ...
            ]
        }

    def identify_standard_sections(self, sections):
        """Normalize section names: Abstract, Introduction, Background,
        Methods, Results, Discussion, Conclusion, References"""
        # Handle variations: "Materials and Methods", "Study Design", etc.
```

**Markdown Format Expected:**
```markdown
---
title: "Treatment Approaches for Type 2 Diabetes"
authors: ["Smith, J.", "Doe, A."]
journal: "Journal of Medicine"
publication_date: "2024-03-15"
doi: "10.xxx/xxx"
specialty: "Endocrinology"
article_type: "Research"
---

## Abstract

Diabetes management has evolved significantly...

## Introduction

Type 2 diabetes mellitus affects millions...

## Methods

We conducted a randomized controlled trial...
```

### 2. Document Chunking Strategy

**Paragraph-level chunking** with metadata:
- Each paragraph becomes a chunk
- Preserve section context (which section the paragraph belongs to)
- Add metadata: article_id, paragraph_index, section_name, article_title, authors, journal, date
- Track character positions for precise citation

**Chunk metadata structure:**
```json
{
  "chunk_id": "article123_p5",
  "article_id": "article123",
  "article_title": "Treatment Approaches for Type 2 Diabetes",
  "authors": ["Smith, J.", "Doe, A."],
  "journal": "Medical Journal",
  "publication_date": "2024-03-15",
  "section": "Results",
  "paragraph_index": 5,
  "total_paragraphs": 45,
  "text": "The paragraph content...",
  "url": "https://...",
  "doi": "10.xxx/xxx"
}
```

### 3. Retrieval Strategy

**Hybrid approach:**
1. **Vector similarity search** (semantic matching)
   - Find top-k most relevant paragraphs (k=5-10)
   - Use cosine similarity

2. **Metadata filtering** (optional pre-filtering)
   - Filter by medical specialty if specified
   - Filter by publication date range
   - Filter by article type (research, review, patient education)

3. **Re-ranking** (optional)
   - Reorder by relevance score
   - Diversity to avoid redundant paragraphs from same article

### 4. Citation System

**Citation format for LLM prompt:**
```
[Article: "Treatment Approaches for Type 2 Diabetes", Smith et al., 2024, Medical Journal]
[Section: Results, Paragraph 5]
"The paragraph content..."
```

**Citation format in answer:**
```
The recommended first-line treatment for Type 2 Diabetes is metformin [1].

References:
[1] "Treatment Approaches for Type 2 Diabetes" - Smith, J. et al. (2024)
    Medical Journal, Results section, paragraph 5
    DOI: 10.xxx/xxx
```

### 5. LLM Prompt Template

```
You are a medical information assistant. Answer the patient's question using ONLY the provided medical journal excerpts. You must:

1. Provide accurate, clear answers appropriate for patients
2. Cite specific paragraphs using [1], [2], etc.
3. If the excerpts don't contain enough information to answer confidently, say so
4. Add appropriate medical disclaimers
5. Use accessible language while maintaining medical accuracy

RETRIEVED EXCERPTS:
{retrieved_paragraphs_with_metadata}

PATIENT QUESTION:
{user_question}

REQUIREMENTS:
- Only use information from the excerpts above
- Cite every claim with [number] references
- List all references at the end with full article details and paragraph numbers
- If information is insufficient or unclear, state this explicitly
- Include disclaimer: "This information is for educational purposes only. Please consult with a healthcare provider for medical advice."

ANSWER:
```

### 6. Ingestion Pipeline

**This was originally designed as an API-triggered "real-time" pipeline (`Phase 3` above). That design was implemented and then removed**: the ingestion API endpoints spawned a subprocess to run the pipeline, which is not possible on Vercel's serverless functions. Ingestion today is local-only, run by hand via `make ingest` (`api/scripts/ingest.py`) against a Qdrant Cloud collection. The pseudocode below still describes the pipeline's internal steps; only the trigger (API call vs. local script) has changed.

```python
# Pseudo-structure
class ArticleIngestionPipeline:
    def ingest_article(self, markdown_file_path):
        """Process a new article"""
        1. Read markdown file
        2. Parse markdown → structured article with metadata
        3. Check for duplicates (by DOI, title hash)
        4. Chunk into paragraphs with section context
        5. Generate embeddings (batch API calls for efficiency)
        6. Store chunks in Qdrant with metadata
        7. Invalidate related cache entries
        8. Log ingestion event

    def update_article(self, article_id):
        """Update existing article"""
        1. Query Qdrant for all chunks with article_id
        2. Delete old chunks
        3. Re-process markdown file
        4. Re-index with new chunks
        5. Clear cache entries for this article

    def batch_ingest(self, markdown_directory):
        """Initial bulk ingestion of article corpus"""
        1. Scan directory for all .md files
        2. Process in parallel (10-20 threads)
        3. Batch embedding generation (100 chunks at a time)
        4. Bulk insert into Qdrant
        5. Progress tracking and error handling
```

## Safety and Compliance Considerations

### Medical Accuracy
- **Source verification**: Only ingest from reputable medical journals
- **Date awareness**: Include publication dates in citations for medical currency
- **Confidence thresholds**: Don't answer if confidence is below threshold
- **Contradiction detection**: Flag if retrieved paragraphs contradict each other

### Disclaimers
Always include:
- "This information is for educational purposes only"
- "Not a substitute for professional medical advice"
- "Consult healthcare provider for diagnosis and treatment"

### Privacy
- No storage of patient-specific information in queries
- Anonymize logs if storing for improvement
- HIPAA compliance if handling any protected health information

### Quality Control
- Regular audits of answers for accuracy
- Feedback mechanism for incorrect information
- Version tracking of article corpus
- Monitor for hallucinations (claims not in source material)

## Evaluation and Testing

### Metrics to Track

1. **Retrieval Quality**
   - Precision@k: Are retrieved paragraphs relevant?
   - Recall: Are all relevant paragraphs retrieved?
   - MRR (Mean Reciprocal Rank): Position of first relevant result

2. **Answer Quality**
   - Citation accuracy: Are all claims cited?
   - Faithfulness: Does answer match source content?
   - Completeness: Does answer address the question?
   - Clarity: Is answer understandable to patients?

3. **System Performance**
   - Query latency (target: < 5 seconds)
   - Ingestion speed (articles per minute)
   - Vector DB size and query performance

### Test Set Creation
- Curate 50-100 common patient questions across medical domains
- Have medical professionals create ground truth answers with citations
- Evaluate system outputs against ground truth
- Iterate on prompts and retrieval parameters

## Project Structure

This is the actual layout of the live repository — a Vercel monorepo with two Services (`vercel.json`). It supersedes the original single-`src/` design below it in spirit; the module breakdown (ingestion, embeddings, storage, retrieval, generation) survived, but everything Python now lives under `api/`, and `web-client/` is a separate Next.js service.

```
care-beacon/
├── api/                                # Vercel "api" service (FastAPI, Python 3.12)
│   ├── src/
│   │   ├── api/
│   │   │   ├── main.py                 # FastAPI app: routes, health check, admin auth
│   │   │   └── models.py               # Pydantic request/response models
│   │   ├── ingestion/
│   │   │   └── markdown_parser.py      # Parse markdown with frontmatter
│   │   ├── embeddings/
│   │   │   ├── embedding_generator.py  # OpenAI embeddings API wrapper
│   │   │   └── chunking.py             # Paragraph-level chunking logic
│   │   ├── storage/
│   │   │   ├── vector_db.py            # Factory that constructs the Qdrant client
│   │   │   ├── qdrant_db.py            # Qdrant Cloud implementation (the only one)
│   │   │   └── models.py               # Data models for chunks, retrieval results
│   │   ├── retrieval/
│   │   │   ├── retrieval_engine.py     # Vector search + metadata filtering
│   │   │   └── reranker.py             # Re-ranking logic
│   │   ├── caching/
│   │   │   ├── redis_cache.py          # Upstash Redis cache wrapper
│   │   │   └── stats_store.py          # Cost/usage counters, stored in a Redis hash
│   │   ├── generation/
│   │   │   ├── llm_client.py           # OpenAI client (gpt-4o-mini)
│   │   │   └── answer_generator.py     # Orchestrates retrieval + generation + citations
│   │   └── config_loader.py
│   ├── tests/                          # pytest suite
│   ├── config/
│   │   ├── config.yaml                 # System configuration
│   │   └── prompts*.yaml               # LLM prompt templates
│   ├── scripts/
│   │   ├── ingest.py                   # Local-only ingestion into a NEW collection (`make ingest COLLECTION=…`)
│   │   ├── qdrant_alias.py             # Show collections / atomically switch the served alias
│   │   └── check_chunks.py             # Chunk-quality report over scraped_data, no embedding
│   ├── requirements.txt                # Exactly 10 runtime deps shipped to Vercel
│   └── requirements-dev.txt            # pytest, uvicorn, black, ragas, etc. — dev only
├── web-client/                         # Vercel "web" service (Next.js 16)
│   ├── app/
│   ├── components/
│   └── lib/
├── scraped_data/                       # Source corpus. Repo root, NOT under api/ —
│                                       # excluded from the function bundle via .vercelignore
├── data/                                # Generated artifacts. Also repo root, also excluded
├── evaluation/                          # RAG evaluation scripts and sample question sets
├── docs/                                # This project's documentation (see docs/ARCHITECTURE.md)
├── .github/workflows/test.yml          # CI: API + web tests on push and PR (no secrets)
├── vercel.json                          # Defines the two Services and routing rules
├── .vercelignore                        # Load-bearing: keeps upload under 15,000 files
├── Makefile
├── README.md
└── CLAUDE.md (this file)
```

## Next Steps

1. ✅ **LLM Platform**: API-based, OpenAI `gpt-4o-mini` (see `api/config/config.yaml`)
2. ✅ **Input Format**: Parsed markdown articles
3. ✅ **Query Volume**: 1 query/second (~86K/day)
4. ✅ **Vector DB**: Qdrant Cloud (managed, not self-hosted — supersedes the original Chroma plan)
5. ✅ **Deployment environment**: Vercel — one project, two Services (`web` + `api`), see "Current Production State" above
6. ✅ **Set up development environment**: `vercel dev` runs both services; Python 3.10.19 locally, 3.12 on Vercel
7. ✅ **Add caching layer**: Upstash Redis via the Vercel Marketplace
8. ✅ **Production hardening**: rate limiting via a Vercel WAF rule, admin endpoints behind `X-API-Key`, `/api/health` pinged daily by a Vercel cron
9. **Open**: Evaluate quality — `evaluation/` has a RAG evaluation harness (ragas); no evidence in this repo of a completed evaluation run
10. **Open**: Initial/ongoing data ingestion volume and cadence beyond `make ingest`

## Questions to Address Before Production

- [x] LLM platform choice (API-based) — OpenAI `gpt-4o-mini`
- [x] Input format (markdown)
- [x] Query volume (1 query/sec)
- [x] **Deployment environment** — Vercel, not AWS/GCP/Azure/on-premises
- [ ] **Budget for LLM API costs**: not documented in this repo
- [ ] **End users**: Patients directly, or medical staff answering patient questions?
- [ ] **Medical specialties to prioritize first**: Which specialties in your markdown corpus?
- [ ] **Medical review process**: How will answers be validated before going to patients?
- [ ] **Legal/compliance**: HIPAA requirements? Medical disclaimers? Jurisdiction-specific rules?
- [ ] **Monitoring and observability**: Beyond the daily `/api/health` keepalive ping, what else is needed?

## Cost Summary

The dollar figures below are from the original pre-implementation planning phase and describe **hypothetical self-hosted infrastructure that was never built** (a dedicated server running Chroma + Redis). They do not reflect actual Vercel, Qdrant Cloud, or Upstash Redis billing, which this repository has no record of. They're kept only as the original LLM-choice cost comparison; treat the "Infrastructure" line in each option as void.

### Option 1: Claude 3.5 Sonnet (Premium Quality)
- **LLM API**: ~$35,000/month
- **Embeddings**: ~$3/month
- **Total**: not applicable — actual system uses `gpt-4o-mini`, not Claude

### Option 2: Claude 3 Haiku (Balanced)
- **LLM API**: ~$2,900/month
- **Embeddings**: ~$3/month
- **Total**: not applicable — actual system uses `gpt-4o-mini`, not Claude

### Option 3: GPT-4o-mini (Budget) — THE OPTION ACTUALLY IN USE
- **LLM API**: ~$1,560/month (original estimate; not verified against actual usage)
- **Embeddings**: ~$3/month
- **Infrastructure**: actual cost unknown — this repo has no record of Vercel/Qdrant Cloud/Upstash billing

**Note**: `gpt-4o-mini` was chosen, matching the original budget recommendation. The infrastructure cost figures above predate the decision to use Vercel + Qdrant Cloud + Upstash Redis and should not be cited as current.

---

**Document Version**: 3.0 — updated for the Vercel migration; see "Current Production State" near the top of this file.
**Last Updated**: 2026-08-05
**Project Owner**: Care-Beacon Team
