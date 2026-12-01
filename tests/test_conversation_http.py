"""Protected conversation transport, including both revocation orderings."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Event

import pytest
from fastapi.testclient import TestClient

from tasteloop.catalog_schema import initialize_schema
from tasteloop.catalog_store import CatalogStore
from tasteloop.database import Database, DatabaseConfig
from tasteloop.fixtures import generate_catalog
from tasteloop.http_security import HttpSettings
from tasteloop.main import ConversationRequest, create_app

ORIGIN = "https://testserver"
PATH = "/api/conversations"


def payload(message=None, *, action="send", previous=None):
    return {
        "action": action,
        "message": message,
        "conversation_id": previous["conversation_id"] if previous else None,
        "revision": previous["revision"] if previous else None,
    }


def app_for(tmp_path, limit=60):
    config = DatabaseConfig(tmp_path / "demo.sqlite3")
    db = Database(config)
    db.initialize_storage()
    initialize_schema(db)
    snapshot = CatalogStore(db).import_catalog(generate_catalog())
    db.close()
    settings = HttpSettings(ORIGIN, snapshot, bytes(range(32)), requests_per_minute=limit)
    return create_app(settings=settings, database_config=config, clock=lambda: datetime.now(UTC))


def visitor(client):
    response = client.post(
        "/api/session", headers={"Origin": ORIGIN}, json={"persona_id": "persona-03"}
    )
    assert response.status_code == 201
    return {
        "Origin": ORIGIN,
        "X-CSRF-Token": response.json()["csrf_token"],
        "Cookie": response.headers["set-cookie"].split(";")[0],
    }


@pytest.mark.parametrize(
    "change",
    [
        {"message": None},
        {"message": " "},
        {"message": "x" * 501},
        {"message": "\ud800"},
        {"message": 10},
        {"action": "reset"},
        {"action": "search"},
        {"revision": True, "conversation_id": "a" * 32},
        {"revision": 2.0, "conversation_id": "a" * 32},
        {"revision": 21, "conversation_id": "a" * 32},
        {"revision": 1, "conversation_id": "A" * 32},
        {"revision": 1},
        {"policy": "A"},
    ],
)
def test_conversation_request_rejects_wrong_types_and_shapes(change):
    with pytest.raises(ValueError):
        ConversationRequest.model_validate(payload("30 min") | change)


def test_transport_security_shared_rate_and_body_bounds(tmp_path):
    with TestClient(app_for(tmp_path, limit=6), base_url=ORIGIN) as client:
        body = payload("Até 30")
        assert client.post(PATH, headers={"Origin": ORIGIN}, json=body).status_code == 401
        headers = visitor(client)
        assert (
            client.post(
                PATH, headers=headers | {"Origin": "https://other.test"}, json=body
            ).status_code
            == 403
        )
        assert (
            client.post(PATH, headers=headers | {"Host": "other.test"}, json=body).status_code
            == 400
        )
        assert (
            client.post(PATH, headers=headers | {"X-CSRF-Token": "0" * 64}, json=body).status_code
            == 403
        )
        assert client.post(PATH + "?debug=1", headers=headers, json=body).status_code == 422
        json_headers = headers | {"Content-Type": "application/json"}
        duplicate = (
            r'{"action":"send","message":"30 min","m\u0065ssage":"R$ 30",'
            '"conversation_id":null,"revision":null}'
        )
        assert client.post(PATH, headers=json_headers, content=duplicate).status_code == 422
        valid = b'{"action":"send","message":"30 min","conversation_id":null,"revision":null}'
        assert client.post(PATH, headers=json_headers, content=valid.ljust(4096)).status_code == 200
        assert client.post(PATH, headers=json_headers, content=valid.ljust(4097)).status_code == 413
        assert client.post(PATH, headers=headers, content=valid).status_code == 415
        limited = client.post("/api/recommendations", headers=headers, json={"policy": "B"})
        assert limited.status_code == 429
        assert limited.headers["Retry-After"] == "60"


def test_conversation_projection_reset_and_visitor_isolation(tmp_path):
    with TestClient(app_for(tmp_path), base_url=ORIGIN) as client:
        first_headers = visitor(client)
        client.cookies.clear()
        second_headers = visitor(client)
        question = client.post(PATH, headers=first_headers, json=payload("Até 30, no Norte"))
        assert question.status_code == 200
        assert question.headers["Cache-Control"] == "no-store"
        assert "set-cookie" not in question.headers
        first = question.json()
        assert first["mode"] == "rules_offline"
        assert first["outcome"]["clarification"] == "budget_or_eta"
        assert first["recommendation"] is None
        assert (
            client.post(
                PATH,
                headers=second_headers | {"X-CSRF-Token": first_headers["X-CSRF-Token"]},
                json=payload("30 min", previous=first),
            ).status_code
            == 403
        )
        foreign = client.post(PATH, headers=second_headers, json=payload("30 min", previous=first))
        missing = client.post(
            PATH,
            headers=second_headers,
            json=payload("30 min", previous=first | {"conversation_id": "0" * 32}),
        )
        assert foreign.status_code == missing.status_code == 404
        assert foreign.json() == missing.json()
        ready = client.post(
            PATH, headers=first_headers, json=payload("30 min", previous=first)
        ).json()
        direct = client.post(
            "/api/recommendations",
            headers=first_headers,
            json={"policy": "B", "area_id": "demo-north", "max_eta_minutes": 30},
        ).json()
        assert ready["recommendation"] == direct
        assert ready["revision"] == 2
        assert ready["outcome"]["offer_ids"] == [
            x["offer_id"] for x in direct["results"][0]["items"]
        ]
        stale = client.post(
            PATH, headers=first_headers, json=payload(action="reset", previous=first)
        )
        assert stale.status_code == 409
        assert stale.json()["detail"] == "Conversation revision conflict"
        reset = client.post(
            PATH, headers=first_headers, json=payload(action="reset", previous=ready)
        )
        assert reset.status_code == 204 and reset.content == b""
        assert "set-cookie" not in reset.headers
        assert (
            client.post(
                PATH, headers=first_headers, json=payload("30 min", previous=ready)
            ).status_code
            == 404
        )


@pytest.mark.parametrize("delete_first", [True, False])
def test_delete_and_publication_are_ordered(tmp_path, monkeypatch, delete_first):
    app = app_for(tmp_path)
    with TestClient(app, base_url=ORIGIN) as client:
        headers = visitor(client)
        client.cookies.clear()
        other_headers = visitor(client)
        first = client.post(PATH, headers=headers, json=payload("Até 30, no Norte")).json()
        other = client.post(PATH, headers=other_headers, json=payload("Até 30")).json()
        service = app.state.conversations
        reached, proceed, delete_entered = Event(), Event(), Event()

        if delete_first:
            load = service.recommendations.popularity.load

            def held_load(catalog):
                reached.set()
                assert proceed.wait(10)
                return load(catalog)

            monkeypatch.setattr(service.recommendations.popularity, "load", held_load)
        else:
            publish = service._publish
            delete = service.delete_session

            def held_publish(*args):
                reached.set()
                assert proceed.wait(10)
                publish(*args)

            def observed_delete(token):
                gate = service.store.coordinate(token)
                acquired = gate.acquire(blocking=False)
                if acquired:
                    gate.release()
                assert not acquired, "publication must still own the session lock"
                delete_entered.set()
                delete(token)

            monkeypatch.setattr(service, "_publish", held_publish)
            monkeypatch.setattr(service, "delete_session", observed_delete)

        with ThreadPoolExecutor(max_workers=2) as pool:
            turn = pool.submit(
                client.post, PATH, headers=headers, json=payload("30 min", previous=first)
            )
            try:
                assert reached.wait(10)
                deletion = pool.submit(client.delete, "/api/session", headers=headers)
                if delete_first:
                    assert deletion.result(timeout=10).status_code == 204
                    assert set(service._slots) == {other["conversation_id"]}
                else:
                    assert delete_entered.wait(10)
                    assert not deletion.done()
            finally:
                proceed.set()
            response = turn.result(timeout=10)
            assert deletion.result(timeout=10).status_code == 204
        if delete_first:
            assert response.status_code == 401
            assert response.json() == {"detail": "Session unavailable"}
        else:
            assert response.status_code == 200
            assert response.json()["outcome"]["status"] == "ready"
        assert set(service._slots) == {other["conversation_id"]}
        assert (
            client.post(
                PATH, headers=other_headers, json=payload("30 min", previous=other)
            ).status_code
            == 200
        )


def test_capacity_error_and_session_restart_release_slots(tmp_path):
    app = app_for(tmp_path)
    with TestClient(app, base_url=ORIGIN) as client:
        headers = visitor(client)
        created = [client.post(PATH, headers=headers, json=payload("Até 30")) for _ in range(4)]
        assert all(response.status_code == 200 for response in created)
        full = client.post(PATH, headers=headers, json=payload("Até 30"))
        assert full.status_code == 429
        assert full.json() == {"detail": "Conversation capacity exceeded"}
        assert client.delete("/api/session", headers=headers).status_code == 204
        assert not app.state.conversations._slots
        replacement = visitor(client)
        assert client.post(PATH, headers=replacement, json=payload("Até 30")).status_code == 200


def test_http_feedback_receipt_parity_and_stale_conversation(tmp_path):
    with TestClient(app_for(tmp_path), base_url=ORIGIN) as client:
        owner = visitor(client)
        client.cookies.clear()
        other = visitor(client)
        start = client.post(PATH, headers=owner, json=payload("Até 30, no Norte"))
        assert "X-TasteLoop-Exposure" not in start.headers
        turn = client.post(PATH, headers=owner, json=payload("30 min", previous=start.json()))
        filters = {"policy": "B", "area_id": "demo-north", "max_eta_minutes": 30}
        direct = client.post("/api/recommendations", headers=owner, json=filters)
        assert turn.json()["recommendation"] == direct.json()
        assert turn.headers["X-TasteLoop-Exposure"] != direct.headers["X-TasteLoop-Exposure"]
        interaction = {
            "event_id": "f" * 32,
            "exposure_id": turn.headers["X-TasteLoop-Exposure"],
            "offer_id": turn.json()["outcome"]["offer_ids"][0],
            "policy": "B",
            "kind": "dislike",
        }
        path = "/api/feedback"
        assert client.post(path, headers=other, json=interaction).status_code == 404
        assert (
            client.post(
                path, headers=owner | {"X-CSRF-Token": other["X-CSRF-Token"]}, json=interaction
            ).status_code
            == 403
        )
        assert (
            client.post(path, headers=owner, json=interaction | {"value": 999}).status_code == 422
        )
        receipt = client.post(path, headers=owner, json=interaction)
        assert receipt.status_code == 200 and receipt.headers["Cache-Control"] == "no-store"
        assert receipt.json()["weight_delta"] == -1
        assert client.post(path, headers=owner, json=interaction).json() == receipt.json()
        conflict = client.post(path, headers=owner, json=interaction | {"kind": "like"})
        assert conflict.status_code == 409
        assert conflict.json() == {"detail": "Feedback event conflict"}
        stale = client.post(PATH, headers=owner, json=payload("30 min", previous=turn.json()))
        assert stale.status_code == 409 and stale.json()["detail"] == "Conversation context changed"
        assert (
            client.post(
                PATH, headers=owner, json=payload(action="reset", previous=turn.json())
            ).status_code
            == 204
        )
        fresh = client.post(PATH, headers=owner, json=payload("No Norte, 30 min"))
        b = client.post("/api/recommendations", headers=owner, json=filters)
        assert fresh.json()["recommendation"] == b.json()
        assert b.json()["profile_version"] == direct.json()["profile_version"] + 1
