"""Protected recommendation HTTP over real temporary SQLite, entirely offline."""

import json
import re
import socket
from contextlib import ExitStack, closing
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect

import tasteloop.recommendations as recommendations
from tasteloop.catalog_schema import initialize_schema
from tasteloop.catalog_store import CatalogStore
from tasteloop.database import Database, DatabaseConfig
from tasteloop.fixtures import generate_catalog
from tasteloop.http_security import HttpSettings
from tasteloop.main import create_app
from tasteloop.popularity_fixture import generate_popularity
from tasteloop.recommendations import RecommendationResponse
from tasteloop.sessions import Preferences


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("TASTELOOP_POPULARITY_DIR", raising=False)

    def guard(original):
        def connect(sock, address):
            if sock.family in (socket.AF_INET, socket.AF_INET6):
                assert address[0] in {"127.0.0.1", "::1"}, "External network forbidden"
            return original(sock, address)

        return connect

    monkeypatch.setattr(socket.socket, "connect", guard(socket.socket.connect))
    monkeypatch.setattr(socket.socket, "connect_ex", guard(socket.socket.connect_ex))


@pytest.fixture
def provisioned(tmp_path):
    db = Database(DatabaseConfig(tmp_path / "recommendations.sqlite3"))
    db.initialize_storage()
    initialize_schema(db)
    catalogs = [generate_catalog(seed=seed) for seed in (42, 43)]
    snapshots = [CatalogStore(db).import_catalog(catalog) for catalog in catalogs]
    directory = tmp_path / "popularity"
    directory.mkdir()
    for catalog, snapshot in zip(catalogs, snapshots, strict=True):
        (directory / (snapshot + ".json")).write_text(
            generate_popularity(catalog).model_dump_json(), encoding="utf-8"
        )
    clock = [datetime.now(UTC)]
    settings = HttpSettings("https://testserver", snapshots[0], bytes(range(32)))
    yield SimpleNamespace(
        db=db,
        catalogs=catalogs,
        snapshots=snapshots,
        directory=directory,
        clock=clock,
        settings=settings,
    )
    db.close()


def app_for(p, *, settings=None, directory=True):
    return create_app(
        settings=settings or p.settings,
        database_config=p.db.config,
        clock=lambda: p.clock[0],
        popularity_directory=p.directory if directory else None,
    )


def start_session(client, persona="persona-01"):
    response = client.post(
        "/api/session", headers={"Origin": "https://testserver"}, json={"persona_id": persona}
    )
    assert response.status_code == 201
    return {"Origin": "https://testserver", "X-CSRF-Token": response.json()["csrf_token"]}


@pytest.fixture
def api(provisioned):
    p = provisioned
    app = app_for(p)
    with ExitStack() as stack:
        client = stack.enter_context(TestClient(app, base_url=p.settings.origin))
        headers = start_session(client)

        def visitor(persona="persona-02"):
            other = TestClient(app, base_url=p.settings.origin)
            stack.callback(other.close)
            return other, start_session(other, persona)

        yield SimpleNamespace(p=p, app=app, client=client, headers=headers, visitor=visitor)


def post(api, **body):
    return api.client.post(
        "/api/recommendations", headers=api.headers, json={"policy": "compare"} | body
    )


def private(response):
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["Pragma"] == "no-cache"
    assert response.headers["Vary"] == "Cookie, Origin"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
    assert "set-cookie" not in response.headers
    assert "access-control-allow-origin" not in response.headers


def item_ids(result):
    return tuple(item["offer_id"] for item in result["items"])


def assert_reason_facts(reasons, *, count, total, eta):
    text = "\n".join(reasons)
    for pattern, expected in (
        (r"\bpopularidade\b[^:\n]*:\s*(\d+)\b", count),
        (r"\btotal\b[^:\n]*:\s*(\d+)\s+centavos\b", total),
        (r"\blimite\b[^:\n]*:\s*(\d+)\s+centavos\b", 3000),
        (r"\bETA\b[^:\n]*:\s*(\d+)\s+min\b", eta),
        (r"\blimite\b[^:\n]*:\s*(\d+)\s+min\b", 45),
    ):
        assert re.findall(pattern, text, flags=re.IGNORECASE) == [str(expected)], text
    assert "artificial" in text.lower()
    assert re.findall(r"\bdemo-[a-z0-9-]+\b", text) == ["demo-central"]
    timestamps = re.findall(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?",
        text,
    )
    assert len(timestamps) == 1
    reference = datetime.fromisoformat(timestamps[0])
    assert reference.utcoffset() == timedelta(0)
    assert reference == datetime(2026, 11, 4, 18, tzinfo=UTC)


def test_compare_is_deterministic_exact_and_only_records_exposure(api):
    with api.p.db.engine.connect() as connection:
        before = "\n".join(connection.connection.driver_connection.iterdump())
    response = post(api)
    assert response.status_code == 200
    private(response)
    data = response.json()
    RecommendationResponse.model_validate_json(response.content)
    assert set(data) == {
        "protocol_version",
        "snapshot_id",
        "catalog_version",
        "profile_version",
        "reference_at",
        "effective_context",
        "eligible_count",
        "eligible_restaurant_count",
        "popularity_fixture_version",
        "results",
    }
    assert data["snapshot_id"] == api.p.snapshots[0]
    assert data["reference_at"] in {"2026-11-04T18:00:00Z", "2026-11-04T18:00:00+00:00"}
    assert data["profile_version"] == 1
    assert data["effective_context"] == {
        "area_id": "demo-central",
        "max_total_cents": 3000,
        "max_eta_minutes": 45,
        "vegetarian_required": False,
        "preferred_categories": ["brasileira"],
    }
    assert data["eligible_count"] == data["eligible_restaurant_count"] == 3
    a, b = data["results"]
    assert (a["requested_policy"], b["requested_policy"]) == ("A", "B")
    assert item_ids(a) == ("offer-059", "offer-005", "offer-017")
    assert item_ids(b) == ("offer-017", "offer-005", "offer-059")
    # Fixed facts from the seed-42 catalog and fixture, independent of the policies.
    facts = {
        "offer-017": (88, 2850, 25),
        "offer-005": (586, 2900, 25),
        "offer-059": (978, 2750, 39),
    }
    assert (
        a["policy_version"] == "popularity-a-v1"
        and b["policy_version"] == "categories-context-b-v1"
    )
    assert a["status"] == b["status"] == "ready"
    for result in data["results"]:
        assert tuple(item["position"] for item in result["items"]) == (1, 2, 3)
        assert len({i["restaurant_id"] for i in result["items"]}) == 3
        for item in result["items"]:
            count, total, eta = facts[item["offer_id"]]
            assert type(item["total_cents"]) is int
            assert item["total_cents"] == item["price_cents"] + item["fee_cents"] == total
            assert item["eta_minutes"] == eta
            assert_reason_facts(item["reasons"], count=count, total=total, eta=eta)
    repeated = post(api)
    assert repeated.content == response.content
    assert repeated.headers["X-TasteLoop-Exposure"] != response.headers["X-TasteLoop-Exposure"]
    assert api.client.get("/api/session").json()["profile"]["version"] == 1
    with api.p.db.engine.connect() as connection:
        dump = list(connection.connection.driver_connection.iterdump())
        assert "recommendations" not in inspect(connection).get_table_names()
    exposure_prefixes = ('INSERT INTO "recommendation_exposures"', 'INSERT INTO "exposed_offers"')
    recorded = [line for line in dump if line.startswith(exposure_prefixes)]
    assert sum(line.startswith(exposure_prefixes[0]) for line in recorded) == 2
    assert sum(line.startswith(exposure_prefixes[1]) for line in recorded) == 12
    assert "\n".join(line for line in dump if not line.startswith(exposure_prefixes)) == before


def test_compare_calls_eligibility_once_and_shares_all_objects_before_projection(api, monkeypatch):
    calls, seen, full = [], [], []
    original_e, original_a, original_b = (
        recommendations.eligible_catalog,
        recommendations.rank_popularity,
        recommendations.rank_personalized,
    )

    def eligibility(*args):
        result = original_e(*args)
        calls.append(result)
        return result

    def a(eligible, popularity):
        seen.append((eligible, popularity))
        result = original_a(eligible, popularity)
        full.append(result)
        return result

    def b(eligible, popularity, vocabulary):
        seen.append((eligible, popularity))
        result = original_b(eligible, popularity, vocabulary)
        full.append(result)
        return result

    monkeypatch.setattr(recommendations, "eligible_catalog", eligibility)
    monkeypatch.setattr(recommendations, "rank_popularity", a)
    monkeypatch.setattr(recommendations, "rank_personalized", b)
    response = post(api, area_id="demo-north", max_total_cents=10000, max_eta_minutes=100)
    assert response.status_code == 200
    assert len(calls) == 1 and len(seen) == 2
    assert seen[0][0] is seen[1][0] is calls[0]
    assert seen[0][1] is seen[1][1]
    expected = {c.offer.id for c in calls[0].candidates}
    assert len(expected) > 5
    for ranking, rendered in zip(full, response.json()["results"], strict=True):
        assert ranking.context is calls[0].context
        assert {item.candidate.offer.id for item in ranking.items} == expected
        assert len(ranking.items) == len(expected)
        assert len(rendered["items"]) == 3
        assert len({item["restaurant_id"] for item in rendered["items"]}) == 3


@pytest.mark.parametrize("policy", ["A", "B"])
def test_single_policy_and_empty(api, policy):
    response = post(api, policy=policy)
    assert response.status_code == 200
    assert tuple(r["requested_policy"] for r in response.json()["results"]) == (policy,)
    empty = post(api, policy=policy, max_total_cents=0)
    assert empty.status_code == 200
    assert empty.json()["eligible_count"] == 0
    assert empty.json()["results"][0]["status"] == "empty"
    assert empty.json()["results"][0]["items"] == []
    assert empty.json()["effective_context"]["max_total_cents"] == 0


def test_fallback_preserves_exact_a_and_private_profile_version(api):
    token = api.client.cookies.get(api.p.settings.cookie_name)
    store = api.app.state.store
    p = store.read_profile(token)
    store.replace_preferences(
        token,
        Preferences.model_validate(
            p.model_dump(exclude={"version", "derived_weights"}) | {"preferred_categories": ()}
        ),
    )
    response = post(api)
    assert response.status_code == 200
    assert response.json()["profile_version"] == 2
    a, b = response.json()["results"]
    assert (b["requested_policy"], b["applied_policy"], b["status"], b["fallback_reason"]) == (
        "B",
        "A",
        "fallback",
        "no_usable_preferences",
    )
    assert b["policy_version"] == a["policy_version"]
    assert b["items"] == a["items"]


def test_known_vegetarian_requirement_cannot_be_removed_and_boundaries(api, monkeypatch):
    captured = []
    original = recommendations.eligible_catalog

    def capture(*args):
        result = original(*args)
        captured.append({c.offer.id for c in result.candidates})
        return result

    monkeypatch.setattr(recommendations, "eligible_catalog", capture)
    other, headers = api.visitor()
    response = other.post(
        "/api/recommendations",
        headers=headers,
        json={
            "policy": "compare",
            "vegetarian_required": False,
            "max_total_cents": 4000,
            "max_eta_minutes": 35,
        },
    )
    assert response.status_code == 200
    assert response.json()["effective_context"]["vegetarian_required"] is True
    for result in response.json()["results"]:
        for item in result["items"]:
            assert item["vegetarian_status"] == "yes"
            assert item["total_cents"] <= 4000 and item["eta_minutes"] <= 35
        assert not set(item_ids(result)) & {
            "offer-002",
            "offer-003",
            "offer-004",
            "offer-005",
            "offer-006",
        }
    assert captured[0] >= {"offer-001"}
    assert response.json()["eligible_count"] == len(captured[0])
    assert not captured[0] & {"offer-002", "offer-003", "offer-004", "offer-005", "offer-006"}
    tightened = other.post(
        "/api/recommendations",
        headers=headers,
        json={
            "policy": "compare",
            "max_total_cents": 3999,
        },
    )
    assert tightened.status_code == 200
    assert len(captured) == 2 and "offer-001" not in captured[1]
    assert all("offer-001" not in item_ids(r) for r in tightened.json()["results"])


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"policy": "C"},
        {"policy": True},
        {"policy": "A", "max_total_cents": True},
        {"policy": "A", "max_total_cents": "4000"},
        {"policy": "A", "max_total_cents": 4000.0},
        {"policy": "A", "max_total_cents": -1},
        {"policy": "A", "max_total_cents": 2**63},
        {"policy": "A", "max_eta_minutes": False},
        {"policy": "A", "max_eta_minutes": 0},
        {"policy": "A", "max_eta_minutes": 2**63},
        {"policy": "A", "vegetarian_required": 1},
        {"policy": "A", "area_id": "other-area"},
        {"policy": "A", "prefer_variety": True},
        {"policy": "A", "user_id": "victim"},
        {"policy": "A", "snapshot_id": "victim"},
        {"policy": "A", "reference_at": "2026-01-01T00:00:00Z"},
        {"policy": "A", "offer_ids": []},
    ],
)
def test_strict_input_is_sanitized(api, body):
    response = api.client.post("/api/recommendations", headers=api.headers, json=body)
    assert response.status_code == 422
    assert response.json() in (
        {"detail": "Invalid recommendation request"},
        {"detail": "Unknown catalog area"},
    )
    private(response)


@pytest.mark.parametrize(
    "body",
    [
        b'{"policy":"private-value","policy":"A"}',
        rb'{"policy":"A","max_eta_minutes":30,"max_\u0065ta_minutes":40}',
        b'{"policy":"A","nested":{"x":1,"x":2}}',
        b'{"policy":"A","nested":[{"x":1,"x":2}]}',
    ],
)
def test_duplicate_json_members_are_rejected_before_schema_validation(api, monkeypatch, body):
    validate = Mock(wraps=recommendations.RecommendationRequest.model_validate)
    monkeypatch.setattr(recommendations.RecommendationRequest, "model_validate", validate)
    response = api.client.post(
        "/api/recommendations",
        headers=api.headers | {"Content-Type": "application/json"},
        content=body,
    )
    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid recommendation request"}
    # The closed schema would also reject nested fields. Verify rejection by the parser.
    validate.assert_not_called()
    private(response)


def test_unique_raw_json_members_apply_overrides(api):
    response = api.client.post(
        "/api/recommendations",
        headers=api.headers | {"Content-Type": "application/json"},
        content=rb'{"policy":"B","max_\u0065ta_minutes":40,"max_total_cents":2900}',
    )
    assert response.status_code == 200
    data = response.json()
    assert data["effective_context"]["max_eta_minutes"] == 40
    assert data["effective_context"]["max_total_cents"] == 2900
    assert data["results"][0]["applied_policy"] == "B"
    private(response)


@pytest.mark.parametrize("size,status", [(4096, 200), (4097, 413)])
def test_body_byte_limits_with_valid_json_and_streamed_content(api, size, status):
    base = b'{"policy":"A"}'
    body = base + b" " * (size - len(base))
    assert len(body) == size and json.loads(body) == {"policy": "A"}
    response = api.client.post(
        "/api/recommendations",
        headers=api.headers | {"Content-Type": "application/json"},
        content=iter((body[:2000], body[2000:])),
    )
    assert response.status_code == status
    private(response)


@pytest.mark.parametrize("origin", [None, "null", "https://evil.test", "https://testserver/"])
def test_origin_precedes_body_authentication_and_other_errors(api, origin):
    headers = {} if origin is None else {"Origin": origin}
    response = api.client.post("/api/recommendations", headers=headers, content=b"x" * 5000)
    assert response.status_code == 403
    assert response.json() == {"detail": "Origin rejected"}
    private(response)


def test_auth_csrf_duplicates_and_cross_visitor_tokens(api):
    other, other_headers = api.visitor()
    for headers in (
        {"Origin": "https://testserver"},
        other_headers,
        api.headers | {"X-CSRF-Token": "x" * 64},
    ):
        response = api.client.post("/api/recommendations", headers=headers, json={"policy": "A"})
        assert response.status_code == 403
        private(response)
    duplicate_csrf = list(api.headers.items()) + [("X-CSRF-Token", api.headers["X-CSRF-Token"])]
    assert (
        api.client.post(
            "/api/recommendations", headers=duplicate_csrf, json={"policy": "A"}
        ).status_code
        == 403
    )
    duplicate_origin = list(api.headers.items()) + [("Origin", "https://testserver")]
    assert (
        api.client.post(
            "/api/recommendations", headers=duplicate_origin, json={"policy": "A"}
        ).status_code
        == 403
    )
    assert post(api).status_code == 200
    assert (
        other.post("/api/recommendations", headers=other_headers, json={"policy": "A"}).status_code
        == 200
    )
    token = api.client.cookies.get(api.p.settings.cookie_name)
    duplicate_cookie = api.headers | {
        "Cookie": f"{api.p.settings.cookie_name}={token}; {api.p.settings.cookie_name}={token}"
    }
    assert (
        api.client.post(
            "/api/recommendations", headers=duplicate_cookie, json={"policy": "A"}
        ).status_code
        == 401
    )
    api.client.cookies.clear()
    assert post(api).status_code == 401
    api.client.cookies.set(api.p.settings.cookie_name, "invalid")
    assert post(api).status_code == 401


def test_content_type_query_transport_and_malformed_json(api):
    response = api.client.post("/api/recommendations", headers=api.headers, content="{}")
    assert response.status_code == 415
    assert (
        api.client.post(
            "/api/recommendations?session_id=victim", headers=api.headers, json={"policy": "A"}
        ).status_code
        == 422
    )
    assert (
        api.client.post(
            "/api/recommendations",
            headers=api.headers | {"Host": "evil.test"},
            json={"policy": "A"},
        ).status_code
        == 400
    )
    assert (
        api.client.post(
            "http://testserver/api/recommendations", headers=api.headers, json={"policy": "A"}
        ).status_code
        == 400
    )
    response = api.client.post(
        "/api/recommendations",
        headers=api.headers | {"Content-Type": "application/json"},
        content="{malformed",
    )
    assert response.status_code == 422
    private(response)


def test_expiry_and_revocation_are_not_renewed(api):
    token = api.client.cookies.get(api.p.settings.cookie_name)
    session = api.app.state.store.authenticate(token)
    assert post(api).status_code == 200
    assert api.app.state.store.authenticate(token) == session
    assert api.client.delete("/api/session", headers=api.headers).status_code == 204
    api.client.cookies.set(api.p.settings.cookie_name, token)
    assert post(api).status_code == 401
    other, headers = api.visitor()
    token = other.cookies.get(api.p.settings.cookie_name)
    session = api.app.state.store.authenticate(token)
    api.p.clock[0] = session.expires_at
    assert (
        other.post("/api/recommendations", headers=headers, json={"policy": "A"}).status_code == 401
    )


def test_rate_limit_is_shared_with_session_reads_and_isolated_per_visitor(provisioned):
    p = provisioned
    with TestClient(
        app_for(p, settings=replace(p.settings, requests_per_minute=2)), base_url=p.settings.origin
    ) as client:
        headers = start_session(client)
        assert (
            client.post("/api/recommendations", headers=headers, json={"policy": "A"}).status_code
            == 200
        )
        assert client.get("/api/session").status_code == 200
        response = client.post("/api/recommendations", headers=headers, json={"policy": "A"})
        assert response.status_code == 429 and response.headers["Retry-After"] == "60"
        private(response)
        limits = client.app.state.limits
        with closing(TestClient(client.app, base_url=p.settings.origin)) as other:
            other_headers = start_session(other)
            assert (
                other.post(
                    "/api/recommendations", headers=other_headers, json={"policy": "A"}
                ).status_code
                == 200
            )
            assert client.app.state.limits is limits
            assert (
                client.post(
                    "/api/recommendations", headers=headers, json={"policy": "A"}
                ).status_code
                == 429
            )


@pytest.mark.parametrize("broken", ["missing", "corrupt", "other-snapshot"])
def test_missing_or_incompatible_fixture_fails_without_regeneration(api, broken, caplog):
    path = api.p.directory / (api.p.snapshots[0] + ".json")
    if broken == "missing":
        path.unlink()
    elif broken == "corrupt":
        path.write_text('{"private":"not-for-response"}', encoding="utf-8")
    else:
        path.write_text(generate_popularity(api.p.catalogs[1]).model_dump_json(), encoding="utf-8")
    response = post(api, max_total_cents=0)
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    assert "not-for-response" not in response.text + caplog.text
    if broken == "missing":
        assert not path.exists()
    private(response)


def test_restart_default_snapshot_change_preserves_own_snapshot_and_csrf(provisioned):
    p = provisioned
    with TestClient(app_for(p), base_url=p.settings.origin) as first:
        a_headers = start_session(first)
        a_token = first.cookies.get(p.settings.cookie_name)
        a_response = first.post(
            "/api/recommendations", headers=a_headers, json={"policy": "compare"}
        )
        assert a_response.status_code == 200
    with TestClient(
        app_for(p, settings=replace(p.settings, snapshot_id=p.snapshots[1])),
        base_url=p.settings.origin,
    ) as second:
        b_headers = start_session(second)
        b_response = second.post(
            "/api/recommendations", headers=b_headers, json={"policy": "compare"}
        )
        assert b_response.status_code == 200 and b_response.json()["snapshot_id"] == p.snapshots[1]
        store = second.app.state.store
        with closing(TestClient(second.app, base_url=p.settings.origin)) as returning:
            returning.cookies.set(p.settings.cookie_name, a_token)
            again = returning.post(
                "/api/recommendations", headers=a_headers, json={"policy": "compare"}
            )
            assert again.status_code == 200 and again.content == a_response.content
            assert again.json()["snapshot_id"] == p.snapshots[0]
            assert second.app.state.store is store
            assert (
                returning.post(
                    "/api/recommendations", headers=b_headers, json={"policy": "A"}
                ).status_code
                == 403
            )
        for response, catalog in ((a_response, p.catalogs[0]), (b_response, p.catalogs[1])):
            offers = {offer.id: offer for offer in catalog.offers}
            quotes = {(q.offer_id, q.area_id): q for q in catalog.quotes}
            for result in response.json()["results"]:
                for item in result["items"]:
                    quote = quotes[
                        item["offer_id"], response.json()["effective_context"]["area_id"]
                    ]
                    assert item["price_cents"] == offers[item["offer_id"]].price_cents
                    assert item["fee_cents"] == quote.fee_cents


@pytest.mark.parametrize("change,expected", [("expire", 401), ("revoke", 401), ("profile", 500)])
def test_reauthorizes_after_ranking_and_rejects_changed_private_state(
    api, monkeypatch, change, expected
):
    original = recommendations.rank_popularity
    token = api.client.cookies.get(api.p.settings.cookie_name)
    store = api.app.state.store

    def during_rank(*args):
        result = original(*args)
        if change == "expire":
            api.p.clock[0] += timedelta(hours=24)
        elif change == "revoke":
            store.delete(token)
        else:
            p = store.read_profile(token)
            store.replace_preferences(
                token,
                Preferences.model_validate(
                    p.model_dump(exclude={"version", "derived_weights"}) | {"max_total_cents": 3001}
                ),
            )
        return result

    monkeypatch.setattr(recommendations, "rank_popularity", during_rank)
    response = post(api, policy="A")
    assert response.status_code == expected
    assert response.json() == {
        "detail": "Session unavailable" if expected == 401 else "Internal server error"
    }
    private(response)


def test_rejects_altered_candidate_and_strict_output_before_rendering(api, monkeypatch, caplog):
    original = recommendations.rank_popularity

    def bad_rank(*args):
        ranking = original(*args)
        first = ranking.items[0]
        altered = replace(
            first.candidate, offer=first.candidate.offer.model_copy(update={"id": "offer-injected"})
        )
        return replace(ranking, items=(replace(first, candidate=altered),) + ranking.items[1:])

    monkeypatch.setattr(recommendations, "rank_popularity", bad_rank)
    response = post(api, policy="A")
    assert response.status_code == 500 and "offer-injected" not in response.text + caplog.text
    monkeypatch.setattr(recommendations, "rank_popularity", original)
    service = api.app.state.recommendations
    valid = service.recommend(
        api.client.cookies.get(api.p.settings.cookie_name),
        recommendations.RecommendationRequest(policy="A"),
    )
    monkeypatch.setattr(
        service, "recommend", lambda *_: valid.model_copy(update={"eligible_count": True})
    )
    response = post(api, policy="A")
    assert response.status_code == 500 and response.json() == {"detail": "Internal server error"}


def test_default_bundled_asset_and_server_environment_configuration(provisioned, monkeypatch):
    p = provisioned
    for directory in (None, str(p.directory)):
        if directory:
            monkeypatch.setenv("TASTELOOP_POPULARITY_DIR", directory)
        with TestClient(app_for(p, directory=False), base_url=p.settings.origin) as client:
            headers = start_session(client)
            assert (
                client.post(
                    "/api/recommendations", headers=headers, json={"policy": "A"}
                ).status_code
                == 200
            )
    schema = app_for(p).openapi()
    body = schema["paths"]["/api/recommendations"]["post"]["requestBody"]["content"][
        "application/json"
    ]["schema"]
    assert body["additionalProperties"] is False and "policy" in body["required"]
    monkeypatch.setenv("TASTELOOP_POPULARITY_DIR", "relative")
    with pytest.raises(ValueError, match="absolute"):
        with TestClient(app_for(p, directory=False)):
            pass
