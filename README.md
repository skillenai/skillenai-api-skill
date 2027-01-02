# Skillenai API Skill

A Claude Code plugin and Python toolkit for public research, Data Products and Next workflows including resume analysis, job fit, career planning and mock interviews.

## Python client and command line

The [Python SDK and CLI](https://github.com/skillenai/skillenai-python) ship together in a separate repository. Follow its installation guide and run `skillenai --help` for the command list. The Claude Code plugin uses [uv](https://docs.astral.sh/uv/getting-started/installation/) to fetch the pinned SDK from PyPI on first use and cache it separately from your project. Public catalog search, dataset metadata and full Open Data downloads require no key.

## Portable agent skills

Use these standalone instructions in clients that load a directory containing `SKILL.md`. The existing Claude Code plugin and its commands stay separate. Choose either installation for overlapping workflows.

| Skill | Use | Access |
| --- | --- | --- |
| [skillenai-research](portable/skillenai-research/SKILL.md) | Compare dated labor market evidence | Public |
| [skillenai-open-data](portable/skillenai-open-data/SKILL.md) | Retrieve a whole public edition | Public |
| [skillenai-job-search](portable/skillenai-job-search/SKILL.md) | Match individual openings | Key and credits |
| [skillenai-api](portable/skillenai-api/SKILL.md) | Query filtered pages and analytics | Key and credits |
| [skillenai-employer-research](portable/skillenai-employer-research/SKILL.md) | Verify dated company signals | Public |
| [skillenai-talent-graph](portable/skillenai-talent-graph/SKILL.md) | Trace aggregate career flows | Key and credits |
| [skillenai-resume](portable/skillenai-resume/SKILL.md) | Analyze experience and score a Studio variant | App, paid scoring optional |
| [skillenai-job-fit](portable/skillenai-job-fit/SKILL.md) | Review prior results or estimate a job match | App, paid analysis optional |
| [skillenai-interview](portable/skillenai-interview/SKILL.md) | Practice text questions and request feedback | App, metered turns |
| [skillenai-salary](portable/skillenai-salary/SKILL.md) | Compare two first-year compensation packages | App |
| [skillenai-career-planning](portable/skillenai-career-planning/SKILL.md) | Draft and revise job preferences | App |
| [skillenai-applications](portable/skillenai-applications/SKILL.md) | Record the status of external applications | App |

The 12 skills work independently. Manifest access values are `anonymous` for public reads, `key` for Data Products and `app` for a regular API key or app OAuth connection. [Review access](docs/authentication.md) and [confirm costs](docs/agent-operations.md) before running an example. Installing instructions grants no permissions.

With the skills CLI, run `skills add ./portable --list` from the checkout to see the 12 standalone skills. A repository-wide scan also lists the three Claude Code commands. Those commands rely on the plugin’s bundled scripts. Use the [Claude Code installation](#use-with-claude-code) for them.

Install the [standalone client](https://github.com/skillenai/skillenai-python) for the CLI and Python examples. Review the skill instructions before copying them. The helper works offline and copies only the selected Markdown files. Replace `./agent-skills` with your client's skill directory, then reload the client. Omit the names to install the entire library.

```sh
python scripts/portable_skills.py check
python scripts/portable_skills.py install ./agent-skills skillenai-research skillenai-open-data
```

Try “Save the latest occupation demand edition as Parquet and give me its citation.” If a destination already exists, compare the installed copy with the new version and back up edits before upgrading. Installation refuses to overwrite files. The Python wheel and source distribution provide the client only. Keep a checkout for the skill installer.

The [manifest](portable/manifest.json) records per-skill versions, access, prompts and SHA-256 digests of the exact files. Paths are relative to the manifest. Pin the repository revision when consuming these files. Digests detect drift within the checkout and do not authenticate its publisher. Maintainers should bump the changed skill's version, run `python scripts/portable_skills.py build` and verify the examples with `uv run --no-project --with skillenai==0.3.0 --with pytest python -m pytest tests/test_portable_skills.py` before release.

## What Skillenai Provides

Skillenai indexes and enriches content from across the AI/ML landscape — job postings, blog posts, research papers, news, and social media — then extracts entities, resolves them to a canonical knowledge graph, and exposes the results through a structured API.

## Key Capabilities

- **Job Search** — Multi-signal ranking combining text relevance, skill matching, seniority, salary, location, and recency
- **Skill Analysis** — What skills does a given role require? Compare skill profiles across roles with fuzzy role name resolution
- **Topic Trends** — Track how topics rise and fall in the AI/ML discourse over time
- **Entity Resolution** — Map free-text names ("PyTorch", "pytorch", "Py Torch") to canonical entity IDs
- **Knowledge Graph** — Traverse relationships between jobs, skills, companies, people, and products via Cypher queries

## Quick Start

Start with [operation discovery](docs/agent-operations.md). Run these examples with uv from a trusted plugin checkout. They need no key.

```sh
uv run --no-config --script scripts/agent.py describe analyzeJobFit
uv run --no-config --script scripts/agent.py search-catalog --query occupation
printf '%s' '{"params":{"kind":"skill","query":"Python"}}' | uv run --no-config --script scripts/agent.py call searchResearch --stdin
```

The [account guide](docs/authentication.md) covers hosted registration and plan selection, the plugin device flow, manual keys and app OAuth. Account access includes private data and credit use. Confirm each consequential action with the owner.

See [docs/getting-started.md](docs/getting-started.md) for the full walkthrough.

If you're using the Claude Code plugin, you don't need to copy a key by hand — run `/skillenai:api setup` and authorize in the browser. The Credentials section below explains both paths.

## Connect an MCP client

Add `https://skillenai.com/mcp` as a remote Streamable HTTP server. Try public research without a key. For account tools, sign in through the client’s browser flow and review the client identity and credit implications. See [authentication](docs/authentication.md) for renewal and disconnection.

## Use with Claude Code

This repo is packaged as a Claude Code plugin. The recommended install is through the plugin marketplace:

```
/plugin marketplace add skillenai/skillenai-api-skill
```

```
/plugin install skillenai@skillenai-api
```

Run these as two separate commands — Claude Code slash commands are one per line. Restart Claude Code (or `/reload-plugins`) after installing. The plugin registers three skills:

- **`/skillenai:api`** — query the data products API (skills, jobs, trends, entity analytics)
- **`/skillenai:job-finder`** — match a resume against the live job index
- **`/skillenai:blog`** — author and manage Skillenai blog posts from inside Claude

Note the colon — standard namespacing for plugin skills.

### Credentials

The recommended path is the in-skill OAuth flow:

```
/skillenai:api setup
```

This opens the Skillenai activation page in your browser, you sign in (or sign up) and click **Allow**, and the issued key is written to `~/.skillenai/.env` with mode 0600. The key is never printed to the terminal or to the conversation transcript — the agent only sees a `✓ Authorized` confirmation.

Use `scripts/agent.py` for reviewed operation IDs. It loads `SKILLENAI_API_KEY` or the saved plugin key when needed. Legacy analysis scripts and the raw `scripts/api.py` wrapper can also read `API_KEY`, local configuration and custom hosts. Run them only in trusted environments.

Get an API key by registering at [skillenai.com](https://skillenai.com).

### Asking questions

Once installed, try things like:
- "What skills do Data Scientists need?"
- "Search for remote ML engineer jobs paying over $200k"
- "Show me topic trends for the last 6 months"
- "Run a full EDA report"

### Alternative: clone directly as a directory skill

If you prefer not to use the plugin system, you can register the skill manually by cloning the inner `skills/api/` directory into a skills folder Claude Code scans:

```bash
git clone https://github.com/skillenai/skillenai-api-skill.git
ln -s "$(pwd)/skillenai-api-skill/skills/api" ~/.claude/skills/skillenai-api
```

Invocation in that layout is `/skillenai-api` (bare — directory skills aren't namespaced). The same `~/.skillenai/.env` credentials work.

### Alternative: use the repo standalone

Everything in this repo — [skills/api/SKILL.md](skills/api/SKILL.md), [scripts/](scripts/), and [docs/](docs/) — is just files. Clone it anywhere and point your own agent at the SKILL.md or run the Python scripts directly with `python scripts/eda_report.py` etc.

## Helper Scripts

Python scripts in `scripts/` provide CLI access to common workflows. Install dependencies:

```bash
pip install requests python-dotenv
```

| Script | Purpose |
|--------|---------|
| `scripts/oauth_setup.py` | Browser-based OAuth setup that writes `~/.skillenai/.env` |
| `scripts/api.py` | Authenticated request wrapper used by the skill (keeps the key out of the agent's shell) |
| `scripts/eda_report.py` | Generate a comprehensive EDA markdown report |
| `scripts/skill_analysis.py` | Analyze skill demand by role, compare roles |
| `scripts/trend_analysis.py` | Topic trend time series and growth analysis |
| `scripts/job_search.py` | Multi-signal job search with formatted output |
| `scripts/blog_upload.py` | Upload a cover image for a blog post (presign + PUT) |
| `scripts/scholarly_blog_phrase_ratio.py` | Per-skill academic-depth ratio (scholarly / scholarly+blog match_phrase counts) — 9s-throttled, resumable |
| `scripts/phrase_prevalence.py` | Document-prevalence of a long concept list across one or more indices, batched via a `filters` aggregation (one request per ~10 concepts); supports multi-spelling OR-groups |

Run any script with `--help` for usage.

## Documentation

- [Getting Started](docs/getting-started.md) — Register, get a key, make your first request
- [Authentication](docs/authentication.md) — API key format, headers, .env setup
- [Rate Limits](docs/rate-limits.md) — Tiers, credits, billing headers, error codes
- **Endpoints:**
  - [Analytics](docs/endpoints/analytics.md) — Counts, topic trends, entity co-occurrence, skills by role
  - [Jobs](docs/endpoints/jobs.md) — Multi-signal job search
  - [Resolution](docs/endpoints/resolution.md) — Entity resolution (free-text to canonical)
  - [Catalog](docs/endpoints/catalog.md) — Schema introspection
  - [Query](docs/endpoints/query.md) — SQL, OpenSearch DSL, Cypher graph queries
  - [Content](docs/endpoints/content.md) — Blog post authoring (used by the `/skillenai:blog` skill)
