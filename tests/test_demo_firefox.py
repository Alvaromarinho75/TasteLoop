"""Opt-in real-browser demo test using the installed Firefox's Marionette protocol."""

import asyncio
import json
import os
import secrets
import socket
import subprocess
import time
from datetime import UTC, datetime, timedelta
from threading import Event, Thread
from urllib.parse import urlsplit

import pytest
import uvicorn
from fastapi.responses import JSONResponse

from tasteloop.catalog_schema import initialize_schema
from tasteloop.catalog_store import CatalogStore
from tasteloop.database import Database, DatabaseConfig
from tasteloop.fixtures import generate_catalog
from tasteloop.http_security import HttpSettings
from tasteloop.main import create_app

FIREFOX = os.environ.get("TASTELOOP_TEST_FIREFOX")


def wait_for(check, describe=None):
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if result := check():
            return result
        time.sleep(0.05)
    pytest.fail(f"Timed out waiting for {describe() if describe else check}")


class Marionette:
    def __init__(self, connection):
        self.connection = connection
        self.reader = connection.makefile("rb")
        self.serial = 0
        self.websocket_url = None
        assert self.read()["applicationType"] == "gecko"

    def read(self):
        length = bytearray()
        while (character := self.reader.read(1)) != b":":
            if not character:
                raise EOFError("Firefox closed the connection")
            length.extend(character)
        return json.loads(self.reader.read(int(length)))

    def command(self, name, **params):
        self.serial += 1
        payload = json.dumps([0, self.serial, name, params]).encode()
        self.connection.sendall(str(len(payload)).encode() + b":" + payload)
        event, serial, error, result = self.read()
        assert (event, serial) == (1, self.serial)
        assert error is None, error
        return result

    def js(self, script):
        return self.command("WebDriver:ExecuteScript", script=script, args=[])["value"]

    def switch(self, handle):
        self.command("WebDriver:SwitchToWindow", handle=handle)

    def navigate(self, url):
        self.command("WebDriver:Navigate", url=url)

    def set_viewport(self, width, height):
        assert self.websocket_url, "Firefox did not return a WebDriver BiDi URL"
        endpoint = urlsplit(self.websocket_url)
        assert endpoint.scheme == "ws" and endpoint.hostname in {"localhost", "127.0.0.1", "::1"}
        context = self.command("WebDriver:GetWindowHandle")["value"]
        message = json.dumps(
            {
                "id": 1,
                "method": "browsingContext.setViewport",
                "params": {"context": context, "viewport": {"width": width, "height": height}},
            }
        )
        subprocess.run(
            [
                "node",
                "-e",
                """
                const socket = new WebSocket(process.argv[1]);
                let received = false;
                socket.addEventListener("open", () => socket.send(process.argv[2]));
                socket.addEventListener("message", ({data}) => {
                    const response = JSON.parse(data);
                    if (response.id !== 1) return;
                    received = true;
                    if (response.type !== "success") {
                        console.error("Firefox BiDi:", response.error, response.message);
                        process.exitCode = 1;
                    }
                    socket.close();
                });
                socket.addEventListener("error", () => process.exit(1));
                socket.addEventListener("close", () => {
                    if (!received) process.exitCode = 1;
                });
                """,
                self.websocket_url,
                message,
            ],
            timeout=15,
            check=True,
        )

    def marker(self, selector):
        wait_for(
            lambda: self.js(f"return !!document.querySelector({json.dumps(selector)})"),
            lambda: (
                f"{selector}. Page: "
                + self.js("return `${location.href} ${document.body?.innerText}`")
            ),
        )

    def submit(self, selector):
        self.js(
            f"const button = document.querySelector({json.dumps(selector)});"
            "button.focus(); button.click();"
        )

    def keys(self, keys, modifier=None):
        actions = [
            {"type": action, "value": key} for key in keys for action in ("keyDown", "keyUp")
        ]
        if modifier is not None:
            actions.insert(0, {"type": "keyDown", "value": modifier})
            actions.append({"type": "keyUp", "value": modifier})
        self.command(
            "WebDriver:PerformActions",
            actions=[
                {
                    "type": "key",
                    "id": "keyboard",
                    "actions": actions,
                }
            ],
        )

    def focus_is(self, selector):
        return self.js(f"return document.activeElement.matches({json.dumps(selector)})")

    def tab_to(self, selector, *, reverse=False):
        for _ in range(40):
            if self.focus_is(selector):
                return
            self.keys("\ue004", modifier="\ue008" if reverse else None)
        pytest.fail(f"Tab did not reach {selector}")


@pytest.fixture
def local_browser_app(tmp_path):
    db = Database(DatabaseConfig(tmp_path / "demo.sqlite3"))
    db.initialize_storage()
    initialize_schema(db)
    snapshot = CatalogStore(db).import_catalog(generate_catalog())
    db.close()
    clock = [datetime.now(UTC)]
    tracked = []
    navigation_started, resume_navigation = Event(), Event()
    recovery_started, resume_recovery = Event(), Event()
    fail_comparison = Event()
    hold_chat, chat_started, resume_chat = Event(), Event(), Event()
    with socket.socket() as bound:
        bound.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{bound.getsockname()[1]}"
        app = create_app(
            settings=HttpSettings(origin, snapshot, secrets.token_bytes(32), True),
            database_config=db.config,
            clock=lambda: clock[0],
        )

        async def observe(scope, receive, send):
            if scope["type"] != "http":
                await app(scope, receive, send)
                return
            path = scope["path"]
            delayed_navigation = path == "/" and scope["query_string"] == b"late=1"
            if path == "/api/session/recover" and not resume_recovery.is_set():
                recovery_started.set()
                await asyncio.to_thread(resume_recovery.wait, 20)

            async def capture(message):
                if message["type"] == "http.response.start":
                    if delayed_navigation:
                        navigation_started.set()
                        await asyncio.to_thread(resume_navigation.wait, 20)
                    if path == "/api/conversations" and hold_chat.is_set():
                        chat_started.set()
                        await asyncio.to_thread(resume_chat.wait, 20)
                    if scope["method"] == "POST":
                        tracked.append((path, message["status"]))
                await send(message)

            if path == "/api/recommendations" and fail_comparison.is_set():
                await JSONResponse({}, status_code=500)(scope, receive, capture)
            else:
                await app(scope, receive, capture)

        server = uvicorn.Server(uvicorn.Config(observe, access_log=False, log_level="error"))
        thread = Thread(target=server.run, kwargs={"sockets": [bound]}, daemon=True)
        thread.start()
        wait_for(lambda: server.started)
        try:
            yield (
                origin,
                clock,
                tracked,
                {
                    "navigation_started": navigation_started,
                    "resume_navigation": resume_navigation,
                    "recovery_started": recovery_started,
                    "resume_recovery": resume_recovery,
                    "fail_comparison": fail_comparison,
                    "hold_chat": hold_chat,
                    "chat_started": chat_started,
                    "resume_chat": resume_chat,
                },
            )
        finally:
            resume_navigation.set()
            resume_recovery.set()
            resume_chat.set()
            server.should_exit = True
            thread.join(10)


@pytest.fixture
def firefox(tmp_path, request):
    use_bidi = getattr(request, "param", False)
    with socket.socket() as available:
        available.bind(("127.0.0.1", 0))
        port = available.getsockname()[1]
    profile = tmp_path / "firefox"
    profile.mkdir()
    preferences = {
        "marionette.port": port,
        "network.proxy.type": 1,
        "network.proxy.http": "127.0.0.1",
        "network.proxy.http_port": 1,
        "network.proxy.ssl": "127.0.0.1",
        "network.proxy.ssl_port": 1,
        "network.proxy.no_proxies_on": "localhost,127.0.0.1",
        "network.dns.disablePrefetch": True,
        "network.trr.mode": 5,
        "browser.startup.page": 0,
    }
    (profile / "user.js").write_text(
        "\n".join(
            f"user_pref({json.dumps(key)}, {json.dumps(value)});"
            for key, value in preferences.items()
        ),
        encoding="utf-8",
    )
    log = tmp_path / "firefox.log"
    with log.open("wb") as output:
        process = subprocess.Popen(
            [
                FIREFOX,
                "-headless",
                "-no-remote",
                "-profile",
                str(profile),
                "-marionette",
                *(["--remote-debugging-port", "0"] if use_bidi else []),
                "about:blank",
            ],
            stdout=output,
            stderr=subprocess.STDOUT,
        )

    def connect():
        try:
            return socket.create_connection(("127.0.0.1", port), timeout=1)
        except OSError:
            assert process.poll() is None, (
                f"Firefox exited with {process.returncode}: "
                f"{log.read_text(encoding='utf-8', errors='replace')}"
            )
            return None

    try:
        with wait_for(connect) as connection:
            connection.settimeout(15)
            driver = Marionette(connection)
            if use_bidi:
                session = driver.command("WebDriver:NewSession", webSocketUrl=True)
                driver.websocket_url = session["capabilities"].get("webSocketUrl")
            else:
                driver.command("WebDriver:NewSession", capabilities={"alwaysMatch": {}})
            try:
                yield driver
            finally:
                try:
                    driver.command("Marionette:Quit")
                except (EOFError, OSError):
                    pass
                driver.reader.close()
    finally:
        try:
            process.wait(timeout=6)
        except subprocess.TimeoutExpired:
            process.terminate()
            process.wait(timeout=6)


@pytest.mark.skipif(not FIREFOX, reason="Set TASTELOOP_TEST_FIREFOX to a Firefox executable")
def test_demo_firefox_compares_and_recovers_across_tabs(local_browser_app, firefox):
    origin, clock, tracked, events = local_browser_app
    events["resume_recovery"].set()
    first = firefox.command("WebDriver:GetWindowHandle")["value"]
    firefox.navigate(origin + "/")
    firefox.marker("#new-session:not([hidden]) fieldset:not([disabled])")
    firefox.submit("#session-form button")
    firefox.marker("#recommendations:not([hidden]) fieldset:not([disabled])")
    second = firefox.command("WebDriver:NewWindow", type="tab")["handle"]

    for late in (False, True):
        clock[0] += timedelta(hours=24)
        before = len(tracked)
        firefox.switch(first)
        firefox.navigate(f"{origin}/?first={int(late)}")
        firefox.marker("#new-session:not([hidden]) fieldset:not([disabled])")
        firefox.switch(second)
        if late:
            events["resume_navigation"].clear()
            # Schedule navigation without making Marionette wait for the held response.
            url = json.dumps(f"{origin}/?late=1")
            firefox.js(f"setTimeout(() => {{ location.href = {url}; }}, 0);")
            assert events["navigation_started"].wait(10)
        else:
            firefox.navigate(f"{origin}/?late=0")
            firefox.marker("#new-session:not([hidden]) fieldset:not([disabled])")
            events["resume_recovery"].clear()

        firefox.switch(first)
        firefox.submit("#session-form button")
        if not late:
            assert events["recovery_started"].wait(10)
            firefox.switch(second)
            firefox.js('document.querySelector("#persona").selectedIndex = 1;')
            firefox.submit("#session-form button")
            firefox.marker("#session-fields[disabled]")
            events["resume_recovery"].set()

        firefox.switch(first)
        firefox.marker("#recommendations:not([hidden]) fieldset:not([disabled])")
        if late:
            events["resume_navigation"].set()
        firefox.switch(second)
        firefox.marker("#recommendations:not([hidden]) fieldset:not([disabled])")
        assert tracked[before:] == [("/api/session/recover", 201)]
        assert "brasileira" in firefox.js('return document.querySelector("#profile").textContent')
        firefox.navigate(f"{origin}/?reopened={int(late)}")
        firefox.marker("#recommendations:not([hidden]) fieldset:not([disabled])")

    firefox.command("WebDriver:CloseWindow")
    firefox.switch(first)
    reopened = firefox.command("WebDriver:NewWindow", type="tab")["handle"]
    firefox.switch(reopened)
    firefox.navigate(origin + "/")
    firefox.marker("#recommendations:not([hidden]) fieldset:not([disabled])")

    before = len(tracked)
    firefox.submit("#query-form button")
    firefox.marker("#results:not([hidden]) .policy:nth-child(2)")
    assert tracked[before:] == [("/api/recommendations", 200)]
    assert firefox.js("return document.activeElement.id") == "results-title"
    assert firefox.js(
        'return [...document.querySelectorAll(".policy:nth-child(2) h4")].map(h => h.textContent)'
    ) == [f"Refeicao individual ficticia {number}" for number in (17, "05", 59)]
    events["fail_comparison"].set()
    firefox.submit("#query-form button")
    firefox.marker("#error:not([hidden])")
    assert firefox.js('return document.activeElement.matches("#query-form button")')


@pytest.mark.skipif(not FIREFOX, reason="Set TASTELOOP_TEST_FIREFOX to a Firefox executable")
def test_demo_firefox_chat_parity_reset_and_stale_response(local_browser_app, firefox):
    origin, clock, tracked, events = local_browser_app
    events["resume_recovery"].set()
    firefox.navigate(origin + "/")
    firefox.marker("#new-session:not([hidden]) fieldset:not([disabled])")
    firefox.js('document.querySelector("#persona").value = "persona-03";')
    firefox.submit("#session-form button")
    firefox.marker("#recommendations:not([hidden]) fieldset:not([disabled])")
    firefox.submit("#open-chat")
    assert firefox.js("return document.activeElement.id") == "chat-message"

    def say(message):
        firefox.js(
            f'document.querySelector("#chat-message").value = {json.dumps(message)};'
            'document.querySelector("#chat-form").requestSubmit();'
        )

    say("Até 30, no Norte")
    wait_for(
        lambda: (
            "orçamento em reais"
            in firefox.js('return document.querySelector("#chat-log").textContent')
        )
    )
    assert firefox.js('return document.querySelectorAll("#chat-results .offer").length') == 0
    say("30 min")
    firefox.marker("#chat-results .offer")
    facts = firefox.js(
        'return [...document.querySelectorAll("#chat-results .offer")].map(x => x.textContent)'
    )
    applied = firefox.js('return document.querySelector("#chat-results > p").textContent')
    assert "Norte" in applied and "30 min" in applied and "R$ 50,00" in applied
    assert firefox.focus_is("#chat-results-title")

    firefox.submit("#open-form")
    assert firefox.js("return document.activeElement.id") == "area"
    firefox.js(
        'document.querySelector("#area").value = "demo-north";'
        'document.querySelector("#eta").value = "30";'
        'document.querySelector("#policy").value = "B";'
    )
    firefox.submit("#query-form button")
    firefox.marker("#results:not([hidden]) .offer")
    assert (
        firefox.js(
            'return [...document.querySelectorAll("#results .offer")].map(x => x.textContent)'
        )
        == facts
    )
    assert firefox.js('return document.querySelector("#applied").textContent') == applied
    before = firefox.js(
        'return [...document.querySelectorAll("#results .offer h4")].map(x => x.textContent)'
    )
    firefox.js(
        'const offer = document.querySelector("#results .offer:last-child");'
        'Array.from(offer.querySelectorAll(".feedback-actions button")).find('
        'button => button.textContent === "Gostei").click();'
    )
    wait_for(
        lambda: (
            "Peso por categoria: +1"
            in firefox.js(
                'return document.querySelector("#results .offer:last-child .feedback-receipt")'
                ".textContent"
            )
        )
    )
    firefox.submit("#query-form button")
    firefox.marker("#results:not([hidden]) .offer")
    assert (
        firefox.js(
            'return [...document.querySelectorAll("#results .offer h4")].map(x => x.textContent)'
        )
        != before
    )
    firefox.submit("#open-chat")
    say("30 min")
    wait_for(
        lambda: (
            "precisa ser reiniciada"
            in firefox.js('return document.querySelector("#error").textContent')
        )
    )
    firefox.submit("#chat-reset")
    wait_for(lambda: tracked[-1] == ("/api/conversations", 204))
    wait_for(
        lambda: firefox.js(
            'return !document.querySelector("#chat-log").hasChildNodes()'
            ' && !document.querySelector("#chat-fields").disabled'
        )
    )

    say("Até R$ 0, no Norte")
    wait_for(
        lambda: (
            "Nenhuma oferta"
            in firefox.js('return document.querySelector("#chat-results").textContent')
        )
    )
    say("Até R$ 92.233.720.368.547.758,07")
    wait_for(
        lambda: (
            "92.233.720.368.547.758,07"
            in firefox.js('return document.querySelector("#chat-results").textContent')
        )
    )

    clock[0] += timedelta(minutes=15)
    say("30 min")
    firefox.marker("#error:not([hidden])")
    assert firefox.js('return document.querySelector("#chat-log").textContent') == ""
    say("Até 30")
    wait_for(
        lambda: (
            "orçamento em reais"
            in firefox.js('return document.querySelector("#chat-log").textContent')
        )
    )

    events["hold_chat"].set()
    say("30 min")
    assert events["chat_started"].wait(10)
    firefox.marker("#chat-fields[disabled]")
    say("R$ 20")
    firefox.submit("#open-form")
    firefox.submit("#open-chat")
    before = len(tracked)
    events["resume_chat"].set()
    firefox.marker("#chat-fields:not([disabled])")
    assert tracked[before:] == [("/api/conversations", 200)]
    assert firefox.js('return document.querySelector("#chat-log").textContent') == ""
    assert firefox.js('return document.querySelector("#chat-results").textContent') == ""

    say("<img src=x>")
    wait_for(
        lambda: (
            "<img src=x>" in firefox.js('return document.querySelector("#chat-log").textContent')
        )
    )
    assert not firefox.js('return !!document.querySelector("#chat-log img")')
    firefox.marker("#chat-fields:not([disabled])")

    # Let the older session publish, but hold its HTTP response while a second
    # tab revokes it and creates a new session in the browser's shared cookie jar.
    events["chat_started"].clear()
    events["resume_chat"].clear()
    say("Até R$ 50, no Norte")
    assert events["chat_started"].wait(10)
    old_tab = firefox.command("WebDriver:GetWindowHandle")["value"]
    new_tab = firefox.command("WebDriver:NewWindow", type="tab")["handle"]
    firefox.switch(new_tab)
    firefox.navigate(origin + "/")
    firefox.marker("#recommendations:not([hidden])")
    firefox.js(
        'fetch("/api/session").then(r => r.json()).then(session => fetch("/api/session", {'
        'method: "DELETE", headers: {"X-CSRF-Token": session.csrf_token}'
        "})).then(r => { document.body.dataset.deleted = r.status; });"
    )
    firefox.marker('body[data-deleted="204"]')
    firefox.navigate(origin + "/")
    firefox.marker("#new-session:not([hidden]) fieldset:not([disabled])")
    firefox.submit("#session-form button")
    firefox.marker("#recommendations:not([hidden])")
    firefox.switch(old_tab)
    firefox.marker("#reload:not([hidden])")
    events["resume_chat"].set()
    wait_for(lambda: tracked[-1] == ("/api/conversations", 200))
    assert firefox.js('return document.querySelector("#chat").hidden')
    assert firefox.js('return document.querySelector("#chat-results").textContent') == ""
    firefox.navigate(origin + "/")
    firefox.marker("#recommendations:not([hidden])")
    firefox.submit("#open-chat")
    firefox.submit("#open-form")
    firefox.marker("#recommendations:not([hidden])")


@pytest.mark.skipif(not FIREFOX, reason="Set TASTELOOP_TEST_FIREFOX to a Firefox executable")
@pytest.mark.parametrize(
    "width,height,firefox",
    [(1280, 900, False), (390, 844, True)],
    indirect=["firefox"],
    ids=["1280-900", "390-844"],
)
def test_demo_firefox_keyboard_and_feedback(local_browser_app, firefox, width, height):
    origin, _, tracked, events = local_browser_app
    events["resume_recovery"].set()
    mobile = width == 390
    if not mobile:
        firefox.command("WebDriver:SetWindowRect", width=width, height=height)

    def start_session():
        firefox.navigate(origin + "/")
        if mobile:
            # Windows can clamp the outer browser window above the requested viewport width.
            firefox.set_viewport(width, height)
        measured_width, measured_height = firefox.js("return [innerWidth, innerHeight]")
        print(f"Firefox viewport: {measured_width} × {measured_height} CSS px")
        assert measured_width == width
        if mobile:
            assert measured_height == height
        firefox.marker("#session-fields:not([disabled])")
        firefox.tab_to("#persona")
        firefox.keys(["\ue011", "\ue015", "\ue015"])
        assert firefox.js('return document.querySelector("#persona").value') == "persona-03"
        firefox.keys(["\ue004", "\ue007"])
        firefox.marker("#query-fields:not([disabled])")
        assert firefox.focus_is("#open-chat")

    def consult_north():
        firefox.tab_to("#area")
        firefox.keys(["\ue010", "\ue004", "\ue004"])
        assert firefox.focus_is("#eta")
        firefox.keys("30")
        firefox.tab_to("#query-form button")
        firefox.keys("\ue007")
        firefox.marker("#results:not([hidden]) .policy:nth-child(2)")
        assert firefox.focus_is("#results-title")

    def offers(policy):
        return firefox.js(
            f'return [...document.querySelectorAll("#policies .policy:{policy}-child h4")]'
            ".map(h => h.textContent)"
        )

    start_session()
    assert firefox.js(
        'return document.activeElement.matches(":focus-visible") && '
        'getComputedStyle(document.activeElement).outlineStyle === "solid"'
    )
    firefox.keys("\ue007")
    assert firefox.focus_is("#chat-message")
    firefox.keys("Até 30, no Norte\ue007")
    wait_for(
        lambda: firefox.js(
            'return document.querySelector("#chat-log").textContent.includes("orçamento em reais")'
        )
    )
    assert firefox.focus_is("#chat-message")
    firefox.keys("30 min\ue007")
    firefox.marker("#chat-results .offer")
    assert firefox.focus_is("#chat-results-title")
    firefox.keys("\ue004")
    assert firefox.focus_is("#chat-results .offer:first-child summary")
    firefox.keys("\ue007")
    assert firefox.js('return document.activeElement.closest("details").open')
    chat_offers = firefox.js(
        'return [...document.querySelectorAll("#chat-results h4")].map(h => h.textContent)'
    )
    assert [name.split()[-1] for name in chat_offers] == ["05", "20", "51"]
    context = firefox.js('return document.querySelector("#chat-results > p").textContent')
    assert "Norte" in context and "R$ 50,00" in context and "30 min" in context
    firefox.tab_to("#chat-reset", reverse=True)
    firefox.keys("\ue007")
    wait_for(lambda: tracked[-1] == ("/api/conversations", 204))
    wait_for(lambda: firefox.focus_is("#chat-message"))
    assert firefox.js('return document.querySelector("#chat-log").textContent') == ""
    firefox.tab_to("#open-form", reverse=True)
    firefox.keys("\ue007")
    assert firefox.focus_is("#area")
    consult_north()
    assert offers("last") == chat_offers
    assert firefox.js('return document.querySelector("#applied").textContent') == context

    firefox.command("WebDriver:DeleteAllCookies")
    start_session()
    consult_north()
    if mobile:
        assert firefox.js(
            'const [a, b] = document.querySelectorAll("#policies .policy");'
            "return a.getBoundingClientRect().bottom < b.getBoundingClientRect().top "
            "&& document.documentElement.scrollWidth <= document.documentElement.clientWidth"
        )

    before_a = offers("first")
    assert offers("last") == chat_offers
    target = "#policies .policy:last-child .offer:last-child"
    assert (
        firefox.js(f'return document.querySelector("{target} .offer-position").textContent')
        == "B · 3º lugar"
    )
    firefox.tab_to(f"{target} .feedback-actions button")
    firefox.keys("\ue007")
    wait_for(lambda: firefox.focus_is(f"{target} .feedback-receipt"))
    assert "Gostei" in firefox.js("return document.activeElement.textContent")
    assert chat_offers[-1] in firefox.js("return document.activeElement.textContent")
    firefox.keys("\ue004")
    assert firefox.focus_is(f"{target} .feedback-refresh")
    firefox.keys("\ue007")
    wait_for(lambda: firefox.js('return !document.querySelector("#ranking-change").hidden'))
    assert "3º para o 2º lugar" in firefox.js(
        'return document.querySelector("#ranking-change").textContent'
    )
    assert offers("first") == before_a
    assert [name.split()[-1] for name in offers("last")] == ["05", "51", "22"]
    assert tracked.count(("/api/feedback", 200)) == 1

    firefox.tab_to("#budget", reverse=True)
    firefox.keys("92233720368547758,07")
    firefox.tab_to("#query-form button")
    firefox.keys("\ue007")
    wait_for(lambda: firefox.focus_is("#results-title"))
    assert "92.233.720.368.547.758,07" in firefox.js(
        'return document.querySelector("#applied").textContent'
    )
    assert firefox.js('return document.querySelector("#ranking-change").hidden')
