# Sources

Target companies and their ATS tokens, for `ingest/{greenhouse,lever,ashby}.py`.
Verified live (curl'd directly, 200 + real jobs) on 2026-09-15; last 7 rows on 2026-09-22.

| Company | ATS | Token | Endpoint | Notes |
|---|---|---|---|---|
| METR | Lever | `metr` | `api.lever.co/v0/postings/metr` | No literal "backend" title yet; closest is Member of Technical Staff, Security Engineering. |
| Metabase | Lever | `metabase` | `api.lever.co/v0/postings/metabase` | Has "Software Engineer (Backend)" — Global Remote. |
| Vercel | Greenhouse | `vercel` | `boards-api.greenhouse.io/v1/boards/vercel/jobs` | Also has an Ashby board under the same token (`vercel`) but it's **dead — 0 open jobs**. Use Greenhouse, not Ashby. |
| Together AI | Greenhouse | `togetherai` | `boards-api.greenhouse.io/v1/boards/togetherai/jobs` | Has "Senior Backend Engineer, Inference Platform." |
| PlanetScale | Greenhouse | `planetscale` | `boards-api.greenhouse.io/v1/boards/planetscale/jobs` | Multiple "Software Engineer - PlanetScale {Postgres,Vitess}" roles. |
| Chalk | Ashby | `chalk` | `api.ashbyhq.com/posting-api/job-board/chalk` | Also has a Greenhouse board (`chalkinc`) but it's **dead — 0 open jobs**. Use Ashby, not Greenhouse. |
| Luma AI | Ashby | `lumaai` | `api.ashbyhq.com/posting-api/job-board/lumaai` | Not to be confused with Luma Health, a different company on Greenhouse (`lumahealth`). |
| Pinecone | Ashby | `pinecone` | `api.ashbyhq.com/posting-api/job-board/pinecone` | "Senior/Staff SWE, Search & Retrieval Infrastructure" — good RAG/pgvector-adjacent posting. |
| LlamaIndex | Ashby | `llamaindex` | `api.ashbyhq.com/posting-api/job-board/llamaindex` | Has "Member of Technical Staff, Backend" — exact title match. |
| Tailscale | Greenhouse | `tailscale` | `boards-api.greenhouse.io/v1/boards/tailscale/jobs` | "Backend Engineer, Control Plane" (several locations). No Ashby board. |
| Grafana Labs | Greenhouse | `grafanalabs` | `boards-api.greenhouse.io/v1/boards/grafanalabs/jobs` | "Senior Backend Engineer - Databases - Analytics", posted once per country — expect near-duplicate titles. |
| Modal | Ashby | `modal` | `api.ashbyhq.com/posting-api/job-board/modal` | "Member of Technical Staff - Product (Backend)". |
| Supabase | Ashby | `supabase` | `api.ashbyhq.com/posting-api/job-board/supabase` | Postgres-platform SWE roles ("Software Engineer - Auth", "- Branching"). |
| Baseten | Ashby | `baseten` | `api.ashbyhq.com/posting-api/job-board/baseten` | "Software Engineer - Infrastructure", "- Dedicated Inference". ~100 postings. |
| Temporal | Ashby | `temporal` | `api.ashbyhq.com/posting-api/job-board/temporal` | "Staff SWE, Open Source Server", "Senior SWE, Cloud Data Storage". Greenhouse token 404s. |
| Render | Ashby | `render` | `api.ashbyhq.com/posting-api/job-board/render` | "Software Engineer, Infrastructure (all levels)". Greenhouse token 404s. |

Mix: 2 Lever, 5 Greenhouse, 9 Ashby (16 total).

## Cross-ATS field mapping (for `RawPosting`)

Each ATS names things differently — map all three into one shape in the parsers,
don't special-case downstream:

| Field | Greenhouse | Lever | Ashby |
|---|---|---|---|
| id | `id` | `id` | `id` |
| title | `title` | `text` | `title` |
| location | `location.name` (string) | `categories.location` (string) | `location` (string) + structured `address.postalAddress` |
| description | `content` (HTML; request with `?content=true`) | `descriptionPlain` / `description` (HTML) | `descriptionPlain` and `descriptionHtml` (both given) |
| canonical URL | `absolute_url` | `hostedUrl` | `jobUrl` |
| remote flag | none — inferred from `location.name` text | none — inferred from location text | explicit `isRemote` boolean + `workplaceType` enum |
| posted date | `first_published` (ISO) | `createdAt` (**epoch milliseconds**, not ISO) | `publishedAt` (ISO) |

Decision: store `location` and `remote_policy` as raw text in `Posting` for Week 1;
defer parsing a real `remote_policy` enum out of free text to Week 2 extraction.
Don't forget to convert Lever's `createdAt` from epoch-ms — it's the one field
that will silently produce garbage timestamps if copied over as-is.

## Candidates checked on 2026-09-22 but not added

- `runpod` (Ashby): live, but the only infra/backend role was a Director.
- `anyscale` (Lever): down to 1 posting.
- `neon` (Lever): **wrong company**. That token is Neon the Brazilian bank, not the Postgres company (Ashby `neon` has 4 unrelated postings).
- 404 / dead: `replicate`, `qdrant`, `fireworksai`, `sourcegraph` (Ashby); `fly`, `clickhouse`, `temporal`, `render` (Greenhouse); `mistral` (Lever, 0 jobs).
- Live but not added: `clickhouse` (Ashby, 196), `langchain` (Ashby, mostly fullstack/frontend), `cohere` (Ashby, mostly FDE),
  `palantir` / `zoox` / `spotify` (Lever, large companies). If Lever coverage matters, add one of these Lever boards.

Replace this hand-picked set with the real 40-company target list once it
exists (see `sweprepplan/08-resume-prep.md`, Block 3).
