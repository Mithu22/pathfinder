# Pathfinder

An LLM-powered job-search pipeline. Pathfinder pulls new postings from company job boards,
turns each one into structured requirements with Claude, and ranks them against a
candidate profile, with a short reason for every top match.

I built it for my own job search: one command each morning gives me a ranked list of the
postings worth my time, and why.

> **Status:** Milestone 1 (Dec 2026). The full pipeline runs end to end and is measured.
> Next: outreach drafts behind a human approval step. See [What's next](#whats-next).

---

## What it does

- **Collects** postings from 16 companies' public job-board APIs (Greenhouse, Lever, Ashby),
  tracking which ones open, change and close.
- **Understands** each engineering posting: Claude extracts 17 fields (required skills,
  kinds of work, years, work mode, locations, visa, pay…) into a validated schema.
- **Ranks** them against your profile, mixing exact checks (visa, location, skills) with
  semantic similarity, and explains the top 20.

A real run (abridged):

```
pathfinder run · 2026-12-01 14:13 · 6m 21s
  ingest        ok       16 companies · 21 new, 126 changed, 25 closed, 4 reopened, 1 failed to fetch
  extract       ok       27 extracted, 0 failed · $0.90
  embed         ok       27 embedded
  match-skills  ok       13 judged, 0 failed · $0.34
  score         ok       244 ranked, 158 left out, reasons for top 20 · $0.07
  total cost             $1.31
needs attention:
  • ingest: lever/metabase not fetched for 6 days

  #  score  skill role  sim   exp  +/-  company      title
  1   97.5  1.00  1.0  0.82  1.00  +3   temporal     Senior Software Engineer, Open Source Server
         ✅ Backend engineering role, a preferred type for the candidate.
         ✅ Strong C# covers the language requirement; Azure and SQL cover most nice-to-haves.
         ⚠️  Kubernetes is only a learning-level match through Docker.
  3   94.9  1.00  1.0  0.83  1.00  +0   temporal     Senior Software Engineer, Cloud Applications
         ✅ Both requirements met: strong C# and strong SQL/relational databases.
         ⚠️  Experience level not stated, so seniority fit is unclear.
  4   94.8  1.00  1.0  0.79  1.00  +1   grafanalabs  Senior Backend Software Engineer - Loki | US | Remote
         ✅ Backend engineering role with the language requirement met via strong C#.
         ⚠️  Kubernetes is only a learning-level match through Docker.
```

(The metabase line is a real timeout on that run: the run carried on, and the next one
fetches it again.)

---

## Results

| What | Result |
|---|---|
| **Extraction accuracy** on 15 held-out, hand-labelled postings | 85% (no examples) → 88% (few-shot) → **90%** (refined field descriptions) |
| **Ranking: good fits in the top 20**, judged by hand (47 labelled postings) | **14 of 20 (70%)**, vs 9 of 20 (45%) ranking by embedding similarity alone |
| **Extraction cost** for a full run | ~$51 estimated → **$11.84** actual: a free title filter halves the postings, and prompt caching cuts each one from ~6.5¢ to ~3.1¢ |
| **Routine runs** | $0.20–0.40 per day since the last run (6 days of changes: 6 minutes, $1.31) |
| **First full pipeline run** (18 days of changes) | 33 minutes, $7.50, 0 failures |
| **Tests** | 180, with no network or API calls (Claude is faked) |

The ranking evaluation also found a real bug that no unit test could: for two identical
requirements, Claude matched the candidate's strong C# on one posting and their past Java
on the other. One sentence in the prompt fixed it ("if several skills meet a requirement,
name the one at the highest level").

---

## How it works

```mermaid
flowchart LR
    ATS["Job-board APIs<br/>Greenhouse · Lever · Ashby"] --> ING["1 · ingest"]
    ING --> DB[("Postgres<br/>postings")]
    DB --> EXT["2 · extract<br/>Claude, structured outputs"]
    EXT --> REQ[("requirements")]
    REQ --> EMB["3 · embed<br/>local model, pgvector"]
    REQ --> SKL["4 · match skills<br/>Claude"]
    PROF["profile.yaml"] --> SKL
    PROF --> SCORE
    EMB --> SCORE["5 · score<br/>filters + fit 0–100"]
    SKL --> SCORE
    SCORE --> TOP["top 20<br/>+ reasons (Claude)"]
```

`pathfinder-run` runs the five steps in order. Every step skips work that is already done
(each stored result carries a hash of its input), so a daily run only pays for what is new.

| Step | What it does | Uses | Cost | Stores |
|---|---|---|---|---|
| **ingest** | fetches every target's board, upserts postings, closes ones that disappeared | httpx | free | `postings` |
| **extract** | engineering postings only (free title filter) → 17 validated fields | Claude, structured outputs, 3 few-shot examples, prompt caching | ~3¢ / posting | `posting_requirements` |
| **embed** | a short summary of each posting (title, role, work, skills, domain) → 384 numbers | `bge-small-en-v1.5`, local | free | `posting_embeddings` (pgvector) |
| **match skills** | for postings that pass the hard filters: which of the candidate's skills meets each requirement, direct or related | Claude, structured outputs | ~2¢ / posting | `posting_skill_matches` |
| **score** | hard filters (visa, location, title), then skills 30 + role 25 + similarity 30 + experience 15, ± adjustments | pure math over stored facts | free (reasons ~7¢ per run) | nothing: always recomputed |

---

## Design decisions

- **Claude records facts; code applies preferences.** Extraction and skill matching ask
  Claude only factual questions ("which of these skills meets this requirement?"). Weights,
  tiers and penalties live in code, so retuning the ranking is free and instant.
- **Structured outputs, validated twice.** Every Claude response must match a JSON schema
  (enforced by the API), then pass Pydantic validation and alignment checks (right number of
  answers, in order, naming only real profile skills). A bad answer is recorded and retried;
  it never reaches the database.
- **Examples to teach, a separate set to grade.** Two different groups of hand-labelled
  postings have two different jobs. Three are sent to Claude in every request as worked
  examples (a posting plus its correct answer), to teach the format and the rules. Fifteen
  others are never shown to Claude; they are only used to grade its answers. Like practice
  problems versus the exam: grading on the practice problems would look perfect, because the
  answers were given.
- **Cheap before expensive.** A free title filter removes non-engineering roles before any
  paid call. The fixed prompt prefix (instructions, schema, examples: ~8.9k tokens) is cached,
  and everything is keyed by a content hash so nothing is paid for twice.
- **Embed a summary, not the posting.** The local model reads 512 tokens; postings average
  ~1,850, mostly company boilerplate. Embedding the extracted summary (median 154 tokens) keeps
  only the job.
- **Exact checks for decisions, meaning for ranking.** Visa, location and title are hard
  filters; embeddings only contribute "does this sound like my kind of work?". Ranking by
  similarity alone found 9 good fits in the top 20; the combined score finds 14.
- **Lenient but honest skill matching.** A close equivalent (Azure for AWS, Docker for
  Kubernetes) counts, and is labelled "related" so the reasons say so.
- **A run never stops for one failure.** Per-posting failures are recorded and retried (up to
  3 times); a whole step failing is reported and the run continues on stored data. A shared
  `--budget` (default $2) postpones paid work rather than overspending, and a
  "needs attention" list shows what won't fix itself.
- **Postings are untrusted input.** The prompts state that a posting is data, not
  instructions; the schema limits what any answer can contain; and nothing is sent anywhere
  automatically.

---

## Running it

Requirements: [uv](https://docs.astral.sh/uv/), Docker, and an Anthropic API key.

```bash
cp .env.example .env                       # then set ANTHROPIC_API_KEY
cp profile.example.yaml profile.yaml       # then describe yourself: skills, roles, location
docker compose up -d                       # Postgres 16 + pgvector
uv run pathfinder-init-db                  # applies the migrations

uv run pathfinder-run --dry-run            # free: what would run, and the estimated cost
uv run pathfinder-run                      # the whole pipeline, default budget $2
```

The first run extracts every engineering posting (~400, about $12 + $5 for skill matching),
so give it room: `uv run pathfinder-run --budget 20`. After that, a run costs about
**$0.20–0.40 per day since the last one**; the default budget covers about a week, and
anything it can't afford is postponed to the next run, not lost.

Each step also runs on its own:

| Command | Does |
|---|---|
| `pathfinder-ingest` | fetch postings |
| `pathfinder-extract [--dry-run] [--limit N] [--all]` | extract requirements |
| `pathfinder-embed [--dry-run] [--all]` | embed summaries |
| `pathfinder-match-skills [--dry-run] [--limit N] [--all]` | judge skill matches |
| `pathfinder-score [--top N] [--reasons]` | rank and print (free without `--reasons`) |
| `pathfinder-run [--dry-run] [--budget N \| --no-budget] [--top N] [--no-reasons]` | all of the above |

Checks: `uv run pytest`, `uv run ruff check src tests`, `uv run mypy src tests`.

---

## Project layout

```
src/pathfinder/
  ingest/        one fetcher per job board, HTML → text, the 16 targets, the upsert runner
  extract/       JobRequirements schema, the Claude call, 3 few-shot examples, the runner
  match/         embeddings, summaries, search, hard filters, skill matching, scoring, reasons
  pipeline.py    pathfinder-run: steps, shared budget, failures, summary, needs attention
  profile.py     the candidate profile (validated) and the title filter
  models.py      SQLAlchemy tables; migrations/ holds the Alembic history
tests/           pytest suite, no network or API calls
profile.example.yaml   a sample profile to copy
SOURCES.md       target companies and their job-board tokens
```

Tech: Python 3.12 · uv · PostgreSQL 16 + pgvector · SQLAlchemy 2 · Alembic · Pydantic ·
httpx · Anthropic SDK (Claude Opus 5) · fastembed · pytest · ruff · mypy (strict)

---

## Limitations

- **It runs when you run it.** There is no schedule yet; you start each run yourself.
- **The pipeline order is fixed in code.** It is a pipeline, not yet an agent: the code, not
  Claude, decides which step runs next.
- **The evaluation is small.** 15 hand-labelled postings measure extraction and 47 measure
  ranking. That is enough to catch real problems (the C#/Java bug above moved a good posting
  from #58 into the top 20) and large differences (14 vs 9 good fits). It is not enough to
  choose between close settings: in a top 20, a single posting is 5%, so a change that adds
  one good posting may be an improvement or just chance.
- **Some reasons for a "no" aren't in the data.** The scorer knows *which* skills a posting
  asks for, not *what the job is mostly about*. Two postings I rejected show the gap: one asked
  only for "a programming language" and "LLMs" but was really database-internals work; another
  listed TypeScript among many skills but was TypeScript-first. Neither shows up in the
  extracted fields.
- **The companies are a fixed list.** 16 companies on Greenhouse, Lever or Ashby, chosen to
  match my target domains (developer tools, AI infrastructure, LLM platforms).

## What's next

**M2: from ranking to action**
- **Outreach drafts with an approval step:** for the best matches, Claude drafts a message;
  nothing is sent until I approve, edit or reject it, and every decision is logged.
- **Scheduling:** a daily run (cron/launchd) with an alert when "needs attention" isn't empty.
- **An agent loop:** Claude decides what to refresh and when a run is done, using the same
  steps as tools, with the budget and approval rules as guardrails.
- **A bigger evaluation:** 100+ labelled postings, with recall@k ("did it surface the jobs I'd
  have wanted?") as well as precision, and one measured improvement loop.
- **What the data can't see yet:** extract each posting's main language and add an
  `avoid_primary_languages` preference; a stronger penalty for experience far above range.
- **Run history:** a `runs` table for cost and failures over time, and cost estimates computed
  from stored token counts instead of constants.

**M3: depth and breadth**
- **More sources:** more companies from my own target list (one line each on a supported
  board), and boards without a simple public API, such as Workday.
- **Duplicate postings:** merge the same role posted once per country or on two boards.
- **A dashboard:** today's top matches, pending approvals and an application tracker.
- **Hardening:** timeouts and structured logs throughout, and a test database for the
  queries the unit tests don't cover.

**After M3: a general tool**
- Move the company list from code into configuration, so anyone can bring their own targets
  alongside their own `profile.yaml`.
- A guided setup that turns a résumé into a starting profile.
- Hosted runs, so it works without a local Postgres and command line.

## Data and ethics

Pathfinder only reads public job-board APIs that companies publish for this purpose
(Greenhouse, Lever, Ashby). It does not scrape LinkedIn or any site that forbids it, stores
only what those APIs return, and never contacts anyone: every outbound message will require
a human to approve it.
