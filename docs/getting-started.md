# Getting started

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run these commands from a trusted checkout. The first run needs internet access to fetch the pinned client.

```sh
uv run --no-config --script scripts/agent.py describe
uv run --no-config --script scripts/agent.py search-catalog --query salary
```

Choose a dataset slug and inspect its terms and citation with `uv run --no-config --script scripts/agent.py get-dataset SLUG`. See the [Python and CLI guide](https://github.com/skillenai/skillenai-python/blob/main/docs/python-client.md) for full downloads, editions and filtered reads.

For keyed requests, complete [account setup](authentication.md), review account access, and confirm the operation and budget with the owner. After approval, try `uv run --no-config --script scripts/agent.py call getCounts --approve` to read document counts. The [operation guide](agent-operations.md) covers Next, alerts, content, app spending and handling errors.

## Topics vs Skills

One distinction that trips people up:

- **Topics** are coarse taxonomy tags (~33 categories like `machine-learning`, `nlp`, `agents`) attached to documents. Good for broad filtering and trend analysis.
- **Skills** are fine-grained entities extracted via NER (e.g., "PyTorch", "SQL", "Kubernetes") and linked to jobs in the knowledge graph. Use the `/v1/analytics/skills-by-role` endpoint for skill analysis.

When asking "What skills does a Data Scientist need?" — use the skills-by-role endpoint, not topic aggregation.
