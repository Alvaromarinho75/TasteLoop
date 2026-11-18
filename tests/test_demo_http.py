"""Server-rendered demo shell and cookie recovery over an isolated SQLite database."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from tasteloop.catalog_schema import initialize_schema
from tasteloop.catalog_store import CatalogStore
from tasteloop.database import Database, DatabaseConfig
from tasteloop.fixtures import generate_catalog
from tasteloop.http_security import HttpSettings
from tasteloop.main import create_app

ORIGIN = "https://testserver"
LITERAL_MARKUP = '<img src="local.png" onerror="alert(1)">'


@pytest.fixture
def demo(tmp_path):
    config = DatabaseConfig(tmp_path / "demo.sqlite3")
    database = Database(config)
    database.initialize_storage()
    initialize_schema(database)
    catalog = generate_catalog()
    persona = catalog.personas[0].model_copy(update={"name": LITERAL_MARKUP})
    catalog = catalog.model_copy(update={"personas": (persona, *catalog.personas[1:])})
    alternate = generate_catalog(seed=43)
    area = alternate.areas[0].model_copy(update={"name": "Área do snapshot anterior"})
    alternate = alternate.model_copy(update={"areas": (area, *alternate.areas[1:])})
    store = CatalogStore(database)
    settings = HttpSettings(ORIGIN, store.import_catalog(catalog), bytes(range(32)))
    previous = replace(settings, snapshot_id=store.import_catalog(alternate))
    database.close()
    clock = [datetime.now(UTC)]

    def client(configuration=settings):
        return TestClient(
            create_app(settings=configuration, database_config=config, clock=lambda: clock[0]),
            base_url=ORIGIN,
        )

    return client, previous, clock, settings.cookie_name


def start(client):
    return client.post(
        "/api/session", headers={"Origin": ORIGIN}, json={"persona_id": "persona-01"}
    )


def recover(client, *, headers=None, body=None):
    return client.post(
        "/api/session/recover",
        headers={"Origin": ORIGIN} if headers is None else headers,
        json={"persona_id": "persona-01"} if body is None else body,
    )


def test_shell_escapes_catalog_text_and_serves_only_local_assets(demo):
    client, _, _, _ = demo
    with client() as browser:
        page = browser.get("/")
        assert page.status_code == 200
        assert page.headers["referrer-policy"] == "same-origin"
        assert page.headers["cache-control"] == "no-store"
        assert "set-cookie" not in page.headers
        csp = page.headers["content-security-policy"]
        assert "script-src 'self'" in csp and "connect-src 'self'" in csp
        assert "'unsafe-inline'" not in csp and "frame-ancestors 'none'" in csp
        assert LITERAL_MARKUP not in page.text
        assert "&lt;img src=&#34;local.png&#34; onerror=&#34;alert(1)&#34;&gt;" in page.text
        for attribute, path, media in (
            ("src", "/demo/app.js", "text/javascript"),
            ("href", "/demo/style.css", "text/css"),
        ):
            assert f'{attribute}="{path}"' in page.text
            asset = browser.get(path)
            assert asset.status_code == 200
            assert asset.headers["content-type"].startswith(media)
        assert browser.get("/demo/index.html").status_code == 404


@pytest.mark.parametrize("origin", [None, "null", "https://other.test"])
def test_api_mutations_require_origin_even_with_same_origin_fetch_metadata(demo, origin):
    client, _, _, _ = demo
    headers = {
        "Referer": f"{ORIGIN}/",
        "Sec-Fetch-Site": "same-origin",
        "Sec-Fetch-Mode": "same-origin",
    }
    if origin is not None:
        headers["Origin"] = origin

    def assert_origin_rejected(response):
        assert response.status_code == 403
        assert response.json() == {"detail": "Origin rejected"}
        assert response.headers["referrer-policy"] == "no-referrer"
        assert response.headers["cache-control"] == "no-store"
        assert "set-cookie" not in response.headers

    with client() as browser:
        assert_origin_rejected(
            browser.post("/api/session", headers=headers, json={"persona_id": "persona-01"})
        )
        assert_origin_rejected(recover(browser, headers=headers))
        created = start(browser)
        assert created.status_code == 201
        assert created.headers["referrer-policy"] == "no-referrer"
        headers["X-CSRF-Token"] = created.json()["csrf_token"]
        assert_origin_rejected(
            browser.post("/api/recommendations", headers=headers, json={"policy": "compare"})
        )
        assert_origin_rejected(browser.delete("/api/session", headers=headers))
        recovered = browser.get("/api/session")
        assert recovered.status_code == 200
        assert recovered.headers["referrer-policy"] == "no-referrer"


def test_shell_uses_bound_snapshot_and_preserves_valid_cookie(demo):
    client, previous, _, cookie_name = demo
    with client(previous) as old:
        created = start(old)
        assert created.status_code == 201
        token = old.cookies[cookie_name]
    with client() as current:
        current.cookies.set(cookie_name, token, domain="testserver.local", path="/")
        page = current.get("/")
        assert "Área do snapshot anterior" in page.text
        assert "set-cookie" not in page.headers
        recovered = current.get("/api/session")
        assert recovered.json() == created.json()


@pytest.mark.parametrize("late_navigation", [False, True])
def test_expired_navigation_cannot_discard_a_new_session(demo, late_navigation):
    client, _, clock, cookie_name = demo
    with client() as browser, client() as second_tab:
        assert start(browser).status_code == 201
        old_token = browser.cookies[cookie_name]
        second_tab.cookies.set(cookie_name, old_token, domain="testserver.local", path="/")
        clock[0] += timedelta(hours=24)
        assert browser.get("/api/session").status_code == 401
        assert start(browser).status_code == 401
        wrong_host = browser.get("/", headers={"Host": "other.test"})
        assert wrong_host.status_code == 400 and "set-cookie" not in wrong_host.headers
        first = browser.get("/")
        assert 'data-stale-cookie="true"' in first.text
        assert "set-cookie" not in first.headers
        if not late_navigation:
            second = second_tab.get("/")
        created = recover(browser)
        assert created.status_code == 201
        assert browser.cookies[cookie_name] != old_token
        if late_navigation:
            # The other navigation already sent the old credential.
            second = second_tab.get("/")
        assert 'data-stale-cookie="true"' in second.text
        assert "set-cookie" not in second.headers
        assert "set-cookie" not in browser.get("/").headers
        assert browser.get("/api/session").json() == created.json()


def test_explicit_recovery_replaces_revoked_cookie_but_rejects_valid_session(demo):
    client, _, _, cookie_name = demo
    with client() as browser:
        created = start(browser)
        old_token = browser.cookies[cookie_name]
        headers = {"Origin": ORIGIN, "X-CSRF-Token": created.json()["csrf_token"]}
        assert recover(browser).status_code == 403
        conflict = recover(browser, headers=headers)
        assert conflict.status_code == 409 and "set-cookie" not in conflict.headers
        assert browser.cookies[cookie_name] == old_token
        browser.app.state.store.delete(old_token)
        assert browser.get("/api/session").status_code == 401
        assert "set-cookie" not in browser.get("/").headers
        invalid = recover(browser, body={"persona_id": "persona-01", "session_id": "caller-id"})
        assert invalid.status_code == 422 and "set-cookie" not in invalid.headers
        recovered = recover(browser)
        assert recovered.status_code == 201
        cookie = recovered.headers["set-cookie"].lower()
        assert "httponly" in cookie and "secure" in cookie and "samesite=strict" in cookie
        assert recovered.headers["referrer-policy"] == "no-referrer"
        assert browser.cookies[cookie_name] != old_token
        assert browser.get("/api/session").json() == recovered.json()
