"""Tests for xteink_service.paper - logging a physical book by hand.

Nothing here touches Open Library or Tesseract: lookups run against a fake
session, OCR is stubbed, and the background cover fetch is switched off.
"""
import io
import json
import sqlite3
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from xteink_service import paper


class _FakeResponse:
    def __init__(self, payload, status: int = 200):
        self.status = status
        self._payload = payload

    async def json(self, content_type=None):
        return self._payload

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_exc):
        return False


class _FakeSession:
    def __init__(self, *responses):
        self._queue = list(responses)
        self.calls: list[tuple[str, dict]] = []

    def get(self, url, params=None, **_kw):
        self.calls.append((url, params or {}))
        return self._queue.pop(0)


def _image(fmt: str = "JPEG", size=(600, 900), exif=None) -> bytes:
    buf = io.BytesIO()
    kwargs = {"exif": exif} if exif else {}
    Image.new("RGB", size, (235, 230, 215)).save(buf, format=fmt, **kwargs)
    return buf.getvalue()


@pytest.fixture
def env(tmp_path, monkeypatch):
    vault = tmp_path / "vault"
    vault.mkdir()
    monkeypatch.setenv("STATE_DB", str(tmp_path / "state.db"))
    monkeypatch.setenv("KOREADER_DB", str(tmp_path / "koreader.db"))
    monkeypatch.setenv("VAULT_PATH", str(vault))

    covers_asked: list[tuple[str, int | None]] = []

    async def no_cover(title, cover_id):
        covers_asked.append((title, cover_id))

    monkeypatch.setattr(paper, "_ensure_cover", no_cover)
    monkeypatch.setattr(paper, "_ocr_photo", lambda _jpeg: "It was a dark and stormy night.")

    from xteink_service.koreader_sync import app
    return TestClient(app), tmp_path, covers_asked


def _log(client, **body):
    return client.post("/api/paper/log", json=body)


# ------------------------------------------------------------------ #
# Logging pages                                                        #
# ------------------------------------------------------------------ #

def test_a_logged_page_makes_an_ordinary_book(env):
    client, tmp_path, _covers = env

    r = _log(client, title="Middlemarch", author="George Eliot", page=220, total_pages=880)

    assert r.status_code == 200
    assert r.json()["percentage_display"] == 25.0
    book = next(b for b in client.get("/api/books").json() if b["slug"] == "middlemarch")
    assert book["percentage_display"] == 25.0
    entry = client.get("/api/reading-log").json()[0]
    assert (entry["title_resolved"], entry["page"], entry["total_pages"]) == ("Middlemarch", 220, 880)
    assert entry["page_source"] == "paper"
    assert client.get("/api/books/middlemarch/reading-stats").json()["current_page"] == 220
    assert "p.220" in (tmp_path / "vault" / "Books" / "Middlemarch.md").read_text()


def test_the_page_count_is_only_asked_for_once(env):
    client, _tmp, _covers = env

    assert _log(client, title="Middlemarch", page=10).status_code == 400
    assert _log(client, title="Middlemarch", page=10, total_pages=880).status_code == 200
    later = _log(client, title="middlemarch", page=44)

    assert later.status_code == 200
    assert later.json()["total_pages"] == 880
    assert len(client.get("/api/paper/books").json()) == 1


def test_a_page_past_the_end_is_refused(env):
    client, _tmp, _covers = env
    r = _log(client, title="Middlemarch", page=2150, total_pages=880)
    assert r.status_code == 400
    assert "880" in r.json()["detail"]
    assert client.get("/api/paper/entries").json() == []


def test_a_backdated_entry_lands_on_its_own_day(env):
    client, _tmp, _covers = env
    earlier = (date.today() - timedelta(days=3)).isoformat()

    _log(client, title="Middlemarch", page=300, total_pages=880)
    _log(client, title="Middlemarch", page=120, date=earlier)

    log = client.get("/api/reading-log").json()
    # Newest reading first, although the older entry was stored last.
    assert [e["page"] for e in log] == [300, 120]
    assert datetime.fromtimestamp(log[1]["timestamp"]).date().isoformat() == earlier
    days = client.get("/api/books/middlemarch/reading-calendar").json()
    assert [(d["date"], d["end_page"]) for d in days] == [
        (earlier, 120), (date.today().isoformat(), 300),
    ]


def test_a_backdated_day_keeps_the_vault_notes_in_date_order(env):
    """A past day appended last would collect everything written after it."""
    client, tmp_path, _covers = env
    today = date.today()
    earlier = (today - timedelta(days=3)).isoformat()
    _log(client, title="Middlemarch", page=300, total_pages=880)
    _log(client, title="Middlemarch", page=120, date=earlier)

    client.post("/api/paper/photos", params={"book": "Middlemarch"}, content=_image())

    note = (tmp_path / "vault" / "Books" / "Middlemarch.md").read_text()
    sections = note.split("## ")[1:]
    assert [s[:10] for s in sections] == [earlier, today.isoformat()]
    assert "photo-01.jpg" in sections[1] and "photo-01.jpg" not in sections[0]

    log = (tmp_path / "vault" / "Reading Log.md").read_text()
    assert log.index(f"## {today.isoformat()}") < log.index(f"## {earlier}")


def test_paper_is_not_listed_as_a_sync_device(env, monkeypatch):
    from xteink_service import koreader_sync as ks

    client, tmp_path, _covers = env
    # The module-level store is bound to the session's database, not this test's.
    store = ks.ProgressStore(str(tmp_path / "koreader.db"))
    monkeypatch.setattr(ks, "_store", store)
    store.record_device("CrossPoint", "crosspoint-reader")
    _log(client, title="Middlemarch", page=40, total_pages=880)

    # A new store backfills the devices table from the progress rows.
    assert "paper" in {d["device_id"] for d in ks.ProgressStore(store.db_path).devices()}
    assert [d["device_id"] for d in client.get("/api/devices").json()] == ["crosspoint-reader"]


def test_a_future_date_is_refused(env):
    client, _tmp, _covers = env
    ahead = (date.today() + timedelta(days=5)).isoformat()
    assert _log(client, title="Middlemarch", page=5, total_pages=880, date=ahead).status_code == 400


def test_correcting_the_page_count_rescales_earlier_entries(env):
    client, _tmp, _covers = env
    _log(client, title="Middlemarch", page=200, total_pages=800)

    _log(client, title="Middlemarch", page=250, total_pages=1000)

    pages = {e["page"]: e["percentage_display"] for e in client.get("/api/reading-log").json()}
    assert pages == {250: 25.0, 200: 20.0}


def test_logging_the_same_page_twice_in_a_day_stores_it_once(env):
    client, _tmp, _covers = env
    first = _log(client, title="Middlemarch", page=40, total_pages=880).json()
    again = _log(client, title="Middlemarch", page=40).json()
    assert again["id"] == first["id"]
    assert len(client.get("/api/reading-log").json()) == 1


def test_only_a_new_book_asks_for_a_cover(env):
    client, _tmp, covers_asked = env
    _log(client, title="Middlemarch", page=40, total_pages=880, cover_id=9328284)
    _log(client, title="Middlemarch", page=60)
    assert covers_asked == [("Middlemarch", 9328284)]


def test_an_entry_can_be_removed_but_a_device_row_cannot(env):
    client, tmp_path, _covers = env
    entry = _log(client, title="Middlemarch", page=40, total_pages=880).json()
    with sqlite3.connect(tmp_path / "koreader.db") as conn:
        device_row = conn.execute(
            "INSERT INTO progress_updates (document, progress, percentage, device, device_id) "
            "VALUES ('abc', '/body', 0.5, 'CrossPoint', 'crosspoint-reader')"
        ).lastrowid

    assert client.delete(f"/api/paper/log/{device_row}").status_code == 404
    assert client.delete(f"/api/paper/log/{entry['id']}").status_code == 200

    with sqlite3.connect(tmp_path / "koreader.db") as conn:
        left = [r[0] for r in conn.execute("SELECT id FROM progress_updates")]
    assert left == [device_row]


# ------------------------------------------------------------------ #
# Staying out of device sync                                           #
# ------------------------------------------------------------------ #

def test_a_paper_position_is_never_offered_to_a_device(tmp_path, monkeypatch):
    """kosync links documents by title. Without the exclusion the X4 would be
    told to jump to wherever the paperback is."""
    from xteink_service import koreader_sync as ks

    from xteink_service.state import SyncState

    state_db = str(tmp_path / "state.db")
    monkeypatch.setenv("STATE_DB", state_db)
    monkeypatch.setenv("KOREADER_DB", str(tmp_path / "koreader.db"))
    state = SyncState(state_db)
    state.set_title("x4hash", "Middlemarch - George Eliot", resolved_by="auto", kind="book")
    state.set_title("kindlehash", "Middlemarch", resolved_by="metadata", kind="book")
    state.set_title("paper:middlemarch", "Middlemarch", resolved_by="paper", kind="book")

    assert sorted(ks._linked_documents("x4hash")) == ["kindlehash", "x4hash"]
    assert ks._linked_documents("paper:middlemarch") == []

    aliases = {a["hash"]: a["linked"] for a in TestClient(ks.app).get("/api/aliases").json()}
    assert aliases == {"x4hash": True, "kindlehash": True, "paper:middlemarch": False}


# ------------------------------------------------------------------ #
# TBR hand-off                                                         #
# ------------------------------------------------------------------ #

def test_logging_moves_a_tbr_book_to_reading_then_done(env):
    client, _tmp, _covers = env
    tbr = client.post("/api/tbr", json={"title": "Middlemarch", "author": "George Eliot"}).json()

    started = _log(client, title="Middlemarch", page=12, total_pages=880, tbr_id=tbr["id"]).json()
    assert started["tbr"] == {"id": tbr["id"], "title": "Middlemarch", "status": "reading",
                              "previous": "queued", "changed": True}

    # Found by title when the form did not start from the TBR row.
    middle = _log(client, title="Middlemarch", page=400).json()
    assert middle["tbr"]["status"] == "reading" and middle["tbr"]["changed"] is False

    finished = _log(client, title="Middlemarch", page=880).json()
    assert finished["finished"] is True
    assert (finished["tbr"]["previous"], finished["tbr"]["status"]) == ("reading", "done")
    assert client.get("/api/tbr").json()[0]["status"] == "done"


def test_a_book_that_is_not_on_the_list_is_not_added_to_it(env):
    client, _tmp, _covers = env
    assert _log(client, title="Middlemarch", page=12, total_pages=880).json()["tbr"] is None
    assert client.get("/api/tbr").json() == []


# ------------------------------------------------------------------ #
# Finding the book                                                     #
# ------------------------------------------------------------------ #

async def test_isbn_lookup_returns_the_scanned_edition():
    session = _FakeSession(_FakeResponse({"ISBN:9780141439549": {
        "title": "Middlemarch", "authors": [{"name": "George Eliot"}],
        "number_of_pages": 810, "publish_date": "March 2003",
        "cover": {"medium": "https://covers.openlibrary.org/b/id/9328284-M.jpg"},
    }}))

    found = await paper.lookup_isbn("978-0-14-143954-9", session=session)

    assert found == {
        "title": "Middlemarch", "author": "George Eliot", "year": 2003,
        "total_pages": 810, "isbn": "9780141439549", "cover_id": 9328284,
    }
    assert session.calls[0][1]["bibkeys"] == "ISBN:9780141439549"


async def test_isbn_lookup_of_an_unknown_book_is_none():
    assert await paper.lookup_isbn("9780141439549", session=_FakeSession(_FakeResponse({}))) is None


async def test_isbn_lookup_refuses_anything_else_without_requesting():
    session = _FakeSession()
    with pytest.raises(paper.PaperError):
        await paper.lookup_isbn("Middlemarch", session=session)
    assert session.calls == []


def test_lookup_endpoint_searches_by_title_when_there_is_no_isbn(env, monkeypatch):
    client, _tmp, _covers = env

    async def fake_search(q, session=None):
        return [{"title": q, "author": "", "year": None, "total_pages": 880,
                 "isbn": None, "cover_id": None}]

    monkeypatch.setattr(paper, "search_titles", fake_search)
    assert client.get("/api/paper/lookup", params={"q": "middlemarch"}).json()[0]["title"] == "middlemarch"
    assert client.get("/api/paper/lookup", params={"isbn": "nope"}).status_code == 400


# ------------------------------------------------------------------ #
# Photographed pages                                                   #
# ------------------------------------------------------------------ #

def test_a_photo_becomes_a_passage_of_the_book(env):
    client, tmp_path, _covers = env

    r = client.post("/api/paper/photos", params={"book": "Middlemarch", "date": "2026-12-20"},
                    content=_image())

    assert r.status_code == 200
    shot = r.json()
    assert shot["book_title"] == "Middlemarch"
    assert shot["sync_date"] == "2026-12-20"
    assert shot["ocr_text"] == "It was a dark and stormy night."
    assert shot["vault_png_path"] == "Middlemarch/2026-12-20-photo-01.jpg"

    listed = client.get("/api/books/middlemarch/screenshots").json()
    assert [s["id"] for s in listed] == [shot["id"]]
    served = client.get(f"/api/screenshots/{shot['id']}/image")
    assert served.headers["content-type"] == "image/jpeg"

    folder = tmp_path / "vault" / "Books" / "Middlemarch"
    assert sorted(p.name for p in folder.iterdir()) == [
        "2026-12-20-photo-01.jpg", "2026-12-20-photo-01.json",
    ]
    assert json.loads((folder / "2026-12-20-photo-01.json").read_text())["ocr_text"]
    note = (tmp_path / "vault" / "Books" / "Middlemarch.md").read_text()
    assert "![[Middlemarch/2026-12-20-photo-01.jpg]]" in note
    found = client.get("/api/search", params={"q": "stormy"}).json()
    assert shot["id"] in [h.get("screenshot_id") or h.get("id") for h in found["results"]]


def test_a_photo_is_stored_upright(env):
    client, tmp_path, _covers = env
    exif = Image.Exif()
    exif[0x0112] = 6  # the phone was held sideways
    client.post("/api/paper/photos", params={"book": "Middlemarch", "date": "2026-12-20"},
                content=_image(size=(900, 600), exif=exif))

    stored = Image.open(tmp_path / "vault" / "Books" / "Middlemarch" / "2026-12-20-photo-01.jpg")
    assert stored.size == (600, 900)


def test_a_photo_joins_the_folder_the_book_already_has(env):
    """A book with device screenshots keeps one image folder, named after them."""
    client, tmp_path, _covers = env
    from xteink_service.state import SyncState
    SyncState(str(tmp_path / "state.db")).mark_synced(
        "/screenshots/The-Hidden-Keys/a.bmp", "h1", "The-Hidden-Keys", "2026-07-04",
        vault_png_path="The-Hidden-Keys/2026-07-04-01.png",
    )

    shot = client.post("/api/paper/photos", params={"book": "The Hidden Keys"},
                       content=_image(fmt="PNG")).json()

    assert shot["book_title"] == "The-Hidden-Keys"
    assert shot["vault_png_path"].startswith("The-Hidden-Keys/")


def test_the_same_photo_twice_is_stored_once(env):
    client, _tmp, _covers = env
    raw = _image()
    first = client.post("/api/paper/photos", params={"book": "Middlemarch"}, content=raw).json()
    again = client.post("/api/paper/photos", params={"book": "Middlemarch"}, content=raw).json()
    assert again["id"] == first["id"] and again["duplicate"] is True
    assert len(client.get("/api/books/middlemarch/screenshots").json()) == 1


def test_a_photo_needs_a_book_and_a_real_image(env, monkeypatch):
    client, tmp_path, _covers = env
    assert client.post("/api/paper/photos", content=_image()).status_code == 400
    bad = client.post("/api/paper/photos", params={"book": "Middlemarch"}, content=b"<html>")
    assert bad.status_code == 400

    monkeypatch.setattr(paper, "MAX_PHOTO_BYTES", 1024)
    big = client.post("/api/paper/photos", params={"book": "Middlemarch"}, content=b"x" * 4096)
    assert big.status_code == 413
    assert not (tmp_path / "vault" / "Books").exists()
