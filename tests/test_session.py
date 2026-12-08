"""Tests for the shared start-up helpers in session.py."""

import pytest

from x_migrate import session


class _Locator:
    def __init__(self, href=None, exc=None):
        self.href, self.exc = href, exc

    async def get_attribute(self, name, timeout=None):
        if self.exc:
            raise self.exc
        return self.href


class _Page:
    def __init__(self, locator):
        self._locator = locator

    def locator(self, selector):
        assert selector == session.PROFILE_LINK
        return self._locator


async def test_detect_handle_reads_profile_link():
    assert await session.detect_handle(_Page(_Locator(href="/alice"))) == "alice"


async def test_detect_handle_none_when_link_missing():
    assert await session.detect_handle(_Page(_Locator(exc=TimeoutError()))) is None


async def test_detect_handle_none_when_href_empty():
    assert await session.detect_handle(_Page(_Locator(href=None))) is None


def test_load_active_job_returns_config_and_job(monkeypatch):
    monkeypatch.setattr(session.config, "load", lambda: {"active_job": "abc123"})
    cfg, job = session.load_active_job()
    assert job == "abc123"
    assert cfg["active_job"] == "abc123"


def test_load_active_job_exits_without_job(monkeypatch, capsys):
    monkeypatch.setattr(session.config, "load", lambda: {"active_job": ""})
    with pytest.raises(SystemExit) as exc:
        session.load_active_job()
    assert exc.value.code == 1
    assert "Run 'x-migrate extract' first" in capsys.readouterr().out


async def test_detect_handle_none_when_href_is_root():
    """An href of '/' has no handle in it."""
    assert await session.detect_handle(_Page(_Locator(href="/"))) is None


async def test_scroll_until_stalled_stops_after_max_stall(monkeypatch, capsys):
    """Scrolling stops once the count stops growing for max_stall cycles."""
    async def no_sleep(*a, **kw):
        pass
    monkeypatch.setattr(session.asyncio, "sleep", no_sleep)

    scrolls = []

    class Page:
        async def evaluate(self, js):
            scrolls.append(js)

    counts = iter([0, 5, 5, 10, 10] + [10] * 20)
    current = {"n": 0}

    def count():
        return current["n"]

    async def fake_scroll_down(page):
        scrolls.append(1)
        if len(scrolls) % 2 == 0:
            current["n"] = next(counts)

    monkeypatch.setattr(session, "scroll_down", fake_scroll_down)
    await session.scroll_until_stalled(Page(), count, "entries", max_stall=3)
    out = capsys.readouterr().out
    assert "Found 10 entries so far" in out
    assert "no new entries for 3 cycles" in out
