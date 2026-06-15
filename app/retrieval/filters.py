"""Metadata filter construction for Qdrant queries."""

from qdrant_client.http import models as qmodels

from app.models.api import SearchFilters


def build_qdrant_filter(filters: SearchFilters | None) -> qmodels.Filter | None:
    """Convert API search filters to a Qdrant Filter object."""
    if filters is None:
        return None

    conditions: list[qmodels.Condition] = []

    field_map = {
        "service": filters.service,
        "environment": filters.environment,
        "component": filters.component,
        "document_type": filters.document_type,
        "source": filters.source,
    }

    for field, value in field_map.items():
        if value is not None:
            conditions.append(
                qmodels.FieldCondition(
                    key=field,
                    match=qmodels.MatchValue(value=value),
                )
            )

    if not conditions:
        return None

    return qmodels.Filter(must=conditions)
