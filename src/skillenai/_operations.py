"""Fixed operation boundaries shared by the CLI and Python client."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Operation:
    path: str
    summary: str
    query: str = ""
    body: str = ""
    anonymous: bool = False

    @property
    def method(self) -> str:
        return "POST" if self.body else "GET"


DATES = "start_date end_date"
TALENT = (
    "limit offset active company_id company_name dst_company_id dst_role_id dst_skill_id "
    "facet_key facet_type flow_month flow_year move_month move_year period_month period_year "
    "role_id school_id school_name skill_id src_company_id src_role_id src_skill_id"
)
OPERATIONS = {
    "search_catalog": Operation("/api/public/catalog", "Discover public resources", "query", anonymous=True),
    "get_dataset": Operation("/api/public/datasets/{slug}", "Read citation, terms and download links", "edition", anonymous=True),
    "get_health": Operation("/v1/health", "Check API availability", anonymous=True),
    "get_version": Operation("/v1/version", "Read API version"),
    "list_datasets": Operation("/v1/datasets", "List queryable editions and tables"),
    "query_dataset": Operation("/v1/datasets/{slug}", "Filter a published edition",
                               "edition table filter field sort offset limit"),
    "list_projections": Operation("/v1/catalog", "List queryable projections"),
    "get_projection": Operation("/v1/catalog/{projection}", "Inspect a projection schema"),
    "get_counts": Operation("/v1/analytics/counts", "Count documents by source", DATES),
    "get_entity_cooccurrence": Operation("/v1/analytics/entity-cooccurrence", "Find entity pairs", DATES + " limit"),
    "get_topic_trends": Operation("/v1/analytics/topic-trends", "Measure topic frequency", DATES + " limit"),
    "get_skills_by_role": Operation("/v1/analytics/skills-by-role", "Get skill distributions", "role"),
    "list_talent_aggregations": Operation("/v1/talent-graph/endpoints", "Discover talent aggregations"),
    "get_talent_aggregation": Operation("/v1/talent-graph/{endpoint_name}", "Filter a talent aggregation", TALENT),
    "search_jobs": Operation("/v1/jobs/search", "Search job postings", body='{"query":"data scientist","size":5}'),
    "resolve_entities": Operation("/v1/resolution/entities", "Resolve entity names", body='{"names":[{"name":"Python"}]}'),
    "query_sql": Operation("/v1/query/sql", "Query PostgreSQL", body='{"sql":"SELECT 1"}'),
    "query_athena": Operation("/v1/query/athena", "Query Athena", body='{"sql":"SELECT 1"}'),
    "query_graph": Operation("/v1/query/graph", "Query the graph", body='{"cypher":"RETURN 1"}'),
    "query_search": Operation("/v1/query/search", "Run an OpenSearch query", body='{"query":{"size":1,"query":{"match_all":{}}}}'),
}
