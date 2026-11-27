"""Regression tests for leaderboard business rules and schema evolution."""

import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.asyncio


async def _create_lb(
    client: AsyncClient,
    headers: dict,
    slug: str,
    *,
    schema: dict | None = None,
    sort_field: str = "score",
    sort_order: str = "desc",
) -> None:
    response = await client.post(
        "/leaderboards/",
        json={
            "slug": slug,
            "name": slug,
            "fields_schema": schema or {"score": {"type": "integer"}},
            "sort_field": sort_field,
            "sort_order": sort_order,
        },
        headers=headers,
    )
    assert response.status_code == 200, response.text


async def _update_lb(
    client: AsyncClient, headers: dict, slug: str, **updates: object
) -> dict:
    response = await client.put(f"/leaderboards/{slug}", json=updates, headers=headers)
    assert response.status_code < 500, response.text
    return {"status_code": response.status_code, "body": response.json()}


async def _submit(
    client: AsyncClient, headers: dict, slug: str, player_id: str, values: dict
) -> dict:
    response = await client.post(
        f"/leaderboards/{slug}/submit",
        json={"player_id": player_id, "values": values},
        headers=headers,
    )
    assert response.status_code < 500, response.text
    return {"status_code": response.status_code, "body": response.json()}


async def _top(client: AsyncClient, slug: str) -> list[dict]:
    response = await client.get(f"/leaderboards/{slug}/top?limit=10&page=1")
    assert response.status_code == 200, response.text
    return response.json()


# --- simultaneous schema / sort field updates (the "stale field" bug) ---


async def test_update_schema_and_sort_field_together(
    client: AsyncClient, auth_headers: dict
):
    """New sort field exists only in the new schema — update must be allowed."""
    await _create_lb(client, auth_headers, "evo-both")

    result = await _update_lb(
        client,
        auth_headers,
        "evo-both",
        fields_schema={"kills": {"type": "integer"}},
        sort_field="kills",
        sort_order="asc",
    )

    assert result["status_code"] == 200
    assert result["body"]["fields_schema"] == {"kills": {"type": "integer"}}
    assert result["body"]["sort_field"] == "kills"
    assert result["body"]["sort_order"] == "asc"


async def test_update_schema_can_drop_old_sort_field(
    client: AsyncClient, auth_headers: dict
):
    """Removing the old sort field is valid when a new one is set in the same request."""
    await _create_lb(
        client,
        auth_headers,
        "evo-drop",
        schema={"score": {"type": "integer"}, "kills": {"type": "integer"}},
    )

    result = await _update_lb(
        client,
        auth_headers,
        "evo-drop",
        fields_schema={"kills": {"type": "integer"}},
        sort_field="kills",
    )

    assert result["status_code"] == 200
    assert result["body"]["fields_schema"] == {"kills": {"type": "integer"}}
    assert result["body"]["sort_field"] == "kills"


async def test_update_rejects_sort_field_outside_effective_schema(
    client: AsyncClient, auth_headers: dict
):
    await _create_lb(client, auth_headers, "evo-invalid")

    result = await _update_lb(
        client,
        auth_headers,
        "evo-invalid",
        fields_schema={"kills": {"type": "integer"}},
        sort_field="score",
    )

    assert result["status_code"] == 400


async def test_update_rejects_schema_without_current_sort_field(
    client: AsyncClient, auth_headers: dict
):
    await _create_lb(client, auth_headers, "evo-no-sort")

    result = await _update_lb(
        client,
        auth_headers,
        "evo-no-sort",
        fields_schema={"kills": {"type": "integer"}},
    )

    assert result["status_code"] == 400


async def test_partial_update(client: AsyncClient, auth_headers: dict):
    """PUT accepts only the fields being changed."""
    await _create_lb(client, auth_headers, "evo-partial")

    result = await _update_lb(client, auth_headers, "evo-partial", name="Renamed")

    assert result["status_code"] == 200
    assert result["body"]["name"] == "Renamed"
    assert result["body"]["sort_field"] == "score"
    assert result["body"]["fields_schema"] == {"score": {"type": "integer"}}


# --- sort field must be numeric (ranking SQL casts to numeric) ---


async def test_create_rejects_non_numeric_sort_field(
    client: AsyncClient, auth_headers: dict
):
    response = await client.post(
        "/leaderboards/",
        json={
            "slug": "bad-sort-type",
            "name": "bad-sort-type",
            "fields_schema": {"score": {"type": "string"}},
            "sort_field": "score",
            "sort_order": "desc",
        },
        headers=auth_headers,
    )
    assert response.status_code == 400

    response = await client.post(
        "/leaderboards/",
        json={
            "slug": "missing-sort-field",
            "name": "missing-sort-field",
            "fields_schema": {"score": {"type": "integer"}},
            "sort_field": "kills",
            "sort_order": "desc",
        },
        headers=auth_headers,
    )
    assert response.status_code == 400


async def test_update_rejects_non_numeric_sort_field(
    client: AsyncClient, auth_headers: dict
):
    await _create_lb(client, auth_headers, "evo-bad-type")

    changing_type = await _update_lb(
        client,
        auth_headers,
        "evo-bad-type",
        fields_schema={"score": {"type": "string"}},
    )
    changing_field = await _update_lb(
        client,
        auth_headers,
        "evo-bad-type",
        fields_schema={"score": {"type": "integer"}, "label": {"type": "string"}},
        sort_field="label",
    )

    assert changing_type["status_code"] == 400
    assert changing_field["status_code"] == 400


# --- entries across schema evolution ---


async def test_submit_after_sort_field_change(client: AsyncClient, auth_headers: dict):
    """An entry without the new sort field can be updated instead of being stuck."""
    await _create_lb(
        client,
        auth_headers,
        "entries-evo",
        schema={"score": {"type": "integer"}, "kills": {"type": "integer"}},
    )
    first = await _submit(client, auth_headers, "entries-evo", "p1", {"score": 100})
    assert first["status_code"] == 200

    updated = await _update_lb(client, auth_headers, "entries-evo", sort_field="kills")
    assert updated["status_code"] == 200

    second = await _submit(
        client, auth_headers, "entries-evo", "p1", {"score": 100, "kills": 5}
    )
    assert second["status_code"] == 200
    assert second["body"]["values"] == {"score": 100, "kills": 5}
    assert second["body"]["rank"] == 1


async def test_stale_entries_rank_last_after_sort_field_change(
    client: AsyncClient, auth_headers: dict
):
    """Entries missing the new sort field must not outrank scored ones."""
    await _create_lb(
        client,
        auth_headers,
        "entries-nulls",
        schema={"score": {"type": "integer"}, "kills": {"type": "integer"}},
    )
    await _submit(client, auth_headers, "entries-nulls", "old", {"score": 100})
    await _submit(client, auth_headers, "entries-nulls", "new", {"score": 50})
    updated = await _update_lb(client, auth_headers, "entries-nulls", sort_field="kills")
    assert updated["status_code"] == 200

    # Both entries lack "kills" for now; once scored, the scored one leads.
    ranked = await _submit(
        client, auth_headers, "entries-nulls", "new", {"score": 50, "kills": 10}
    )
    assert ranked["status_code"] == 200
    top = await _top(client, "entries-nulls")
    assert [entry["player_id"] for entry in top] == ["new", "old"]
    assert [entry["rank"] for entry in top] == [1, 2]


async def test_recalculate_ranks_on_sort_order_change(
    client: AsyncClient, auth_headers: dict
):
    await _create_lb(client, auth_headers, "entries-order")
    for i, score in enumerate([100, 50, 200]):
        result = await _submit(
            client, auth_headers, "entries-order", f"p{i}", {"score": score}
        )
        assert result["status_code"] == 200

    assert [e["values"]["score"] for e in await _top(client, "entries-order")] == [
        200,
        100,
        50,
    ]

    updated = await _update_lb(
        client, auth_headers, "entries-order", sort_order="asc"
    )
    assert updated["status_code"] == 200

    top = await _top(client, "entries-order")
    assert [e["values"]["score"] for e in top] == [50, 100, 200]
    assert [e["rank"] for e in top] == [1, 2, 3]


# --- submission validation and "only better score wins" ---


@pytest.mark.parametrize(
    ("values", "player_id"),
    [
        ({"score": "100"}, "bad-type"),
        ({"score": True}, "bool-score"),
        ({"score": 1.5}, "float-score"),
        ({"other": 1}, "missing-sort"),
    ],
)
async def test_submit_rejects_invalid_values(
    client: AsyncClient, auth_headers: dict, values: dict, player_id: str
):
    slug = f"entries-invalid-{player_id}"
    await _create_lb(client, auth_headers, slug)

    result = await _submit(client, auth_headers, slug, player_id, values)

    assert result["status_code"] == 400


async def test_submit_number_field_accepts_float(
    client: AsyncClient, auth_headers: dict
):
    await _create_lb(
        client,
        auth_headers,
        "entries-number",
        schema={"score": {"type": "number"}},
    )

    result = await _submit(
        client, auth_headers, "entries-number", "p1", {"score": 1.5}
    )

    assert result["status_code"] == 200
    assert result["body"]["values"]["score"] == 1.5


async def test_worse_score_keeps_existing_entry(
    client: AsyncClient, auth_headers: dict
):
    await _create_lb(client, auth_headers, "entries-worse")
    first = await _submit(client, auth_headers, "entries-worse", "p1", {"score": 100})
    second = await _submit(
        client, auth_headers, "entries-worse", "p1", {"score": 50, "extra": "x"}
    )

    assert second["status_code"] == 200
    assert second["body"]["id"] == first["body"]["id"]
    assert second["body"]["values"] == {"score": 100}


async def test_get_player_entry_not_found(client: AsyncClient, auth_headers: dict):
    await _create_lb(client, auth_headers, "entries-missing-player")

    response = await client.get(
        "/leaderboards/entries-missing-player/player/nobody", headers=auth_headers
    )

    assert response.status_code == 404
