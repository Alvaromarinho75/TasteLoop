"""Fail-closed configuration and bounded in-process HTTP limits."""

from dataclasses import replace

import pytest

from tasteloop.http_security import HttpSettings, RateLimits


def settings(**changes):
    return replace(HttpSettings("https://testserver", "a" * 64, bytes(range(32))), **changes)


@pytest.mark.parametrize(
    "origin",
    [
        "http://testserver",
        "https://testserver/",
        "https://testserver/path",
        "https://testserver?x=1",
        "https://user:password@testserver",
        "null",
        "https://",
        "https://testserver:443",
        "https://testserver:0",
        "https://testserver:65536",
        "https://TESTSERVER",
        "https://foo bar",
        "https://foo\\bar",
        "https://foo..bar",
    ],
)
def test_invalid_or_insecure_origins_are_not_silently_accepted(origin):
    with pytest.raises(ValueError):
        settings(origin=origin)


@pytest.mark.parametrize(
    "origin", ["http://localhost:8000", "http://127.0.0.1:8000", "http://[::1]:8000"]
)
def test_insecure_mode_is_explicit_and_loopback_only(origin):
    with pytest.raises(ValueError):
        settings(origin=origin)
    configured = settings(origin=origin, allow_insecure_localhost=True)
    assert not configured.secure_cookie
    assert configured.cookie_name == "tasteloop_session_dev"
    with pytest.raises(ValueError):
        settings(origin="http://example.com", allow_insecure_localhost=True)
    with pytest.raises(ValueError):
        settings(origin=origin, allow_insecure_localhost="false")


def test_environment_requires_persistent_configuration_without_secret_disclosure(monkeypatch):
    for key in ("TASTELOOP_ORIGIN", "TASTELOOP_CATALOG_SNAPSHOT", "TASTELOOP_CSRF_SECRET"):
        monkeypatch.delenv(key, raising=False)
    with pytest.raises(ValueError):
        HttpSettings.from_environment()
    monkeypatch.setenv("TASTELOOP_ORIGIN", "https://testserver")
    monkeypatch.setenv("TASTELOOP_CATALOG_SNAPSHOT", "a" * 64)
    monkeypatch.setenv("TASTELOOP_CSRF_SECRET", bytes(range(32)).hex())
    actual = HttpSettings.from_environment()
    assert actual == settings()
    assert actual.csrf_secret.hex() not in repr(actual)
    monkeypatch.setenv("TASTELOOP_ALLOW_INSECURE_LOCALHOST", "maybe")
    with pytest.raises(ValueError):
        HttpSettings.from_environment()
    monkeypatch.delenv("TASTELOOP_ALLOW_INSECURE_LOCALHOST")
    monkeypatch.setenv("TASTELOOP_CSRF_SECRET", "not-a-valid-secret")
    with pytest.raises(ValueError, match="64 hex digits"):
        HttpSettings.from_environment()


def test_limits_expire_and_memory_is_bounded(monkeypatch):
    import tasteloop.http_security as module

    now = [100.0]
    monkeypatch.setattr(module.time, "monotonic", lambda: now[0])
    limits = RateLimits()
    assert limits.allow("session:a", 1)
    assert not limits.allow("session:a", 1)
    for i in range(4095):
        assert limits.allow(str(i), 1)
    assert not limits.allow("overflow", 1)
    now[0] += 60
    assert limits.allow("session:a", 1)
    assert len(limits._buckets) == 1
