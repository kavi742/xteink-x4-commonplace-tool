"""Tests for xteink_service.covers - cover lookup, download safety, caching.

Every network call is faked. Nothing here touches Open Library.
"""
import hashlib
import io
import json
import sqlite3

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from xteink_service import covers


# ------------------------------------------------------------------ #
# Fake aiohttp session                                                 #
# ------------------------------------------------------------------ #

class _FakeContent:
    def __init__(self, data: bytes, chunk: int = 64 * 1024):
        self._data = data
        self._chunk = chunk

    def iter_chunked(self, _n):
        data, chunk = self._data, self._chunk

        async def gen():
            for i in range(0, len(data), chunk):
                yield data[i:i + chunk]

        return gen()


class _FakeResponse:
    def __init__(self, data: bytes = b"", status: int = 200, headers: dict | None = None):
        self.status = status
        self.headers = headers or {}
        self.content = _FakeContent(data)
        self._data = data

    async def json(self, content_type=None):
        return json.loads(self._data)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_exc):
        return False


class _FakeSession:
    """Returns queued responses in order and records the URLs asked for."""

    def __init__(self, *responses):
        self._queue = list(responses)
        self.urls: list[str] = []
        self.params: list[dict | None] = []

    def get(self, url, **kw):
        self.urls.append(url)
        self.params.append(kw.get("params"))
        return self._queue.pop(0)


def _search_response(cover_id):
    docs = [{"cover_i": cover_id}] if cover_id else [{}]
    return _FakeResponse(json.dumps({"docs": docs}).encode())


def _png(width: int, height: int) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), (120, 90, 60)).save(buf, format="PNG")
    return buf.getvalue()


# ------------------------------------------------------------------ #
# Cache table                                                          #
# ------------------------------------------------------------------ #

def test_init_db_is_idempotent(tmp_path):
    state_db = str(tmp_path / "state.db")
    covers.init_db(state_db)
    covers.init_db(state_db)
    with sqlite3.connect(state_db) as conn:
        cols = [r[1] for r in conn.execute("PRAGMA table_info(book_covers)")]
    assert cols == ["title", "cover_path", "version", "status", "updated_at", "source"]
    assert covers.get_covers(state_db) == {}


def test_source_column_is_added_to_an_existing_table(tmp_path):
    """A deployment that already has book_covers must gain source in place."""
    state_db = str(tmp_path / "state.db")
    with sqlite3.connect(state_db) as conn:
        conn.execute("""
            CREATE TABLE book_covers (
                title TEXT PRIMARY KEY, cover_path TEXT NOT NULL DEFAULT '',
                version TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'none',
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("INSERT INTO book_covers (title, status) VALUES ('Pastoral','ok')")

    covers.init_db(state_db)

    assert covers.get_covers(state_db)["Pastoral"]["source"] == covers.SOURCE_AUTO


# ------------------------------------------------------------------ #
# URL allowlist                                                        #
# ------------------------------------------------------------------ #

def test_allowed_url_accepts_only_the_cover_host():
    assert covers._allowed_url("https://covers.openlibrary.org/b/id/42-L.jpg")
    assert not covers._allowed_url("https://evil.example.com/b/id/42-L.jpg")
    assert not covers._allowed_url("https://covers.openlibrary.org.evil.com/x.jpg")
    assert not covers._allowed_url("https://openlibrary.org/b/id/42-L.jpg")


def test_allowed_url_rejects_non_https():
    assert not covers._allowed_url("http://covers.openlibrary.org/b/id/42-L.jpg")
    assert not covers._allowed_url("file:///etc/passwd")
    assert not covers._allowed_url("ftp://covers.openlibrary.org/42.jpg")


async def test_download_refuses_foreign_host_without_requesting():
    session = _FakeSession()
    out = await covers._download_image(session, "https://evil.example.com/42.jpg")
    assert out is None
    assert session.urls == []


async def test_download_refuses_plain_http_without_requesting():
    session = _FakeSession()
    out = await covers._download_image(session, "http://covers.openlibrary.org/42.jpg")
    assert out is None
    assert session.urls == []


# ------------------------------------------------------------------ #
# Download limits                                                      #
# ------------------------------------------------------------------ #

async def test_download_rejects_oversize_body():
    oversize = b"x" * (covers._MAX_BYTES + 1024)
    session = _FakeSession(_FakeResponse(oversize))
    out = await covers._download_image(
        session, "https://covers.openlibrary.org/b/id/1-L.jpg"
    )
    assert out is None


async def test_download_rejects_oversize_content_length():
    session = _FakeSession(
        _FakeResponse(b"tiny", headers={"Content-Length": str(covers._MAX_BYTES + 1)})
    )
    out = await covers._download_image(
        session, "https://covers.openlibrary.org/b/id/1-L.jpg"
    )
    assert out is None


async def test_download_accepts_a_normal_body():
    png = _png(400, 600)
    session = _FakeSession(_FakeResponse(png))
    out = await covers._download_image(
        session, "https://covers.openlibrary.org/b/id/1-L.jpg"
    )
    assert out == png


# ------------------------------------------------------------------ #
# Image validation                                                     #
# ------------------------------------------------------------------ #

def test_encode_rejects_html_served_as_200():
    html = b"<!DOCTYPE html><html><body>Not found</body></html>"
    assert covers._encode_cover(html) is None


def test_encode_rejects_tiny_placeholder_pixel():
    assert covers._encode_cover(_png(1, 1)) is None
    assert covers._encode_cover(_png(99, 99)) is None


def test_encode_downscales_and_reencodes_to_jpeg():
    out = covers._encode_cover(_png(1200, 1800))
    assert out is not None
    img = Image.open(io.BytesIO(out))
    assert img.format == "JPEG"
    assert max(img.size) == covers._MAX_EDGE


# ------------------------------------------------------------------ #
# fetch_cover                                                          #
# ------------------------------------------------------------------ #

async def test_fetch_cover_stores_image_and_version(tmp_path):
    state_db = str(tmp_path / "state.db")
    vault = str(tmp_path / "vault")
    png = _png(600, 900)
    session = _FakeSession(_search_response(7777), _FakeResponse(png))

    info = await covers.fetch_cover(state_db, vault, "Pastoral", session=session)

    assert info["status"] == "ok"
    assert info["cover_path"] == "Pastoral/cover.jpg"
    written = tmp_path / "vault" / "Books" / "Pastoral" / "cover.jpg"
    assert written.is_file()

    assert info["version"] == hashlib.sha256(written.read_bytes()).hexdigest()[:12]
    assert len(info["version"]) == 12

    assert session.urls[1] == "https://covers.openlibrary.org/b/id/7777-L.jpg"
    assert covers.get_covers(state_db)["Pastoral"]["status"] == "ok"


async def test_fetch_cover_leaves_no_tmp_file(tmp_path):
    state_db = str(tmp_path / "state.db")
    vault = str(tmp_path / "vault")
    session = _FakeSession(_search_response(1), _FakeResponse(_png(400, 600)))

    await covers.fetch_cover(state_db, vault, "Pastoral", session=session)

    book_dir = tmp_path / "vault" / "Books" / "Pastoral"
    assert [p.name for p in book_dir.iterdir()] == ["cover.jpg"]
    assert not (book_dir / "cover.jpg.tmp").exists()


async def test_fetch_cover_records_none_for_tiny_placeholder(tmp_path):
    state_db = str(tmp_path / "state.db")
    vault = str(tmp_path / "vault")
    session = _FakeSession(_search_response(1), _FakeResponse(_png(1, 1)))

    info = await covers.fetch_cover(state_db, vault, "Pastoral", session=session)

    assert info["status"] == "none"
    assert info["cover_path"] == ""
    assert not (tmp_path / "vault" / "Books" / "Pastoral").exists()
    assert covers.get_covers(state_db)["Pastoral"]["status"] == "none"


async def test_fetch_cover_records_none_when_search_has_no_cover(tmp_path):
    state_db = str(tmp_path / "state.db")
    session = _FakeSession(_search_response(None))

    info = await covers.fetch_cover(
        state_db, str(tmp_path / "vault"), "Obscure Book", session=session
    )

    assert info["status"] == "none"
    assert len(session.urls) == 1  # no download attempted


async def test_fetch_cover_records_none_for_html_body(tmp_path):
    state_db = str(tmp_path / "state.db")
    html = b"<!DOCTYPE html><html><body>oops</body></html>"
    session = _FakeSession(_search_response(5), _FakeResponse(html))

    info = await covers.fetch_cover(
        state_db, str(tmp_path / "vault"), "Pastoral", session=session
    )

    assert info["status"] == "none"
    assert covers.get_covers(state_db)["Pastoral"]["status"] == "none"


# ------------------------------------------------------------------ #
# Candidate selection + staleness                                      #
# ------------------------------------------------------------------ #

def _seed_library(tmp_path):
    """State + koreader DBs holding one read book, one article, one unread book."""
    state_db = str(tmp_path / "state.db")
    koreader_db = str(tmp_path / "koreader.db")

    with sqlite3.connect(state_db) as conn:
        conn.execute("""
            CREATE TABLE document_aliases (
                hash TEXT PRIMARY KEY, title TEXT NOT NULL,
                filename TEXT DEFAULT '', resolved_by TEXT DEFAULT 'manual',
                kind TEXT DEFAULT 'book'
            )
        """)
        conn.execute("""
            CREATE TABLE synced_screenshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_path TEXT NOT NULL, content_hash TEXT NOT NULL,
                synced_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                book_title TEXT DEFAULT '', sync_date TEXT DEFAULT '2026-07-04',
                vault_png_path TEXT DEFAULT '',
                vault_root TEXT DEFAULT 'Books'
            )
        """)
        conn.executemany(
            "INSERT INTO document_aliases (hash, title, kind) VALUES (?,?,?)",
            [
                ("h_book", "Pastoral", "book"),
                ("h_article", "Some Long Read", "article"),
                ("h_unread", "Never Opened", "book"),
            ],
        )
        conn.executemany(
            "INSERT INTO synced_screenshots "
            "(device_path, content_hash, book_title, vault_root) VALUES (?,?,?,?)",
            [
                ("/screenshots/Fifteen-Dogs/a.bmp", "c1", "Fifteen-Dogs", "Books"),
                ("/screenshots/Some-Long-Read/a.bmp", "c2", "Some Long Read", "Articles"),
            ],
        )

    with sqlite3.connect(koreader_db) as conn:
        conn.execute("""
            CREATE TABLE progress_updates (
                id INTEGER PRIMARY KEY, document TEXT, percentage REAL DEFAULT 0.5,
                timestamp INTEGER DEFAULT (strftime('%s','now'))
            )
        """)
        conn.executemany(
            "INSERT INTO progress_updates (document) VALUES (?)",
            [("h_book",), ("h_article",)],
        )

    return state_db, koreader_db


def test_candidates_skip_articles_and_unread_books(tmp_path):
    state_db, koreader_db = _seed_library(tmp_path)
    assert set(covers._candidate_titles(state_db, koreader_db)) == {
        "Pastoral", "Fifteen-Dogs",
    }


def test_resolved_books_are_not_refetched(tmp_path):
    state_db, koreader_db = _seed_library(tmp_path)
    covers._store(state_db, "Pastoral", "Pastoral/cover.jpg", "abc123456789", "ok")
    assert covers._books_needing_covers(state_db, koreader_db) == ["Fifteen-Dogs"]


def test_recent_miss_is_not_refetched_but_a_stale_one_is(tmp_path):
    state_db, koreader_db = _seed_library(tmp_path)
    covers._store(state_db, "Pastoral", "", "", "none")
    covers._store(state_db, "Fifteen-Dogs", "", "", "none")

    assert covers._books_needing_covers(state_db, koreader_db) == []

    stale = f"-{covers._RETRY_NONE_DAYS + 1} days"
    with sqlite3.connect(state_db) as conn:
        conn.execute(
            "UPDATE book_covers SET updated_at = datetime('now', ?) WHERE title = ?",
            (stale, "Pastoral"),
        )

    assert covers._books_needing_covers(state_db, koreader_db) == ["Pastoral"]


async def test_resolve_book_covers_counts_and_skips_articles(tmp_path, monkeypatch):
    state_db, koreader_db = _seed_library(tmp_path)
    vault = str(tmp_path / "vault")
    asked: list[str] = []

    async def fake_fetch(sdb, vlt, title, session=None):
        asked.append(title)
        status = "ok" if title == "Pastoral" else "none"
        return covers._store(sdb, title, "", "", status)

    monkeypatch.setattr(covers, "fetch_cover", fake_fetch)

    result = await covers.resolve_book_covers(state_db, koreader_db, vault)

    assert sorted(asked) == ["Fifteen-Dogs", "Pastoral"]
    assert "Some Long Read" not in asked
    assert result == {"fetched": 1, "missing": 1, "skipped": 0}

    again = await covers.resolve_book_covers(state_db, koreader_db, vault)
    assert again == {"fetched": 0, "missing": 0, "skipped": 2}


async def test_resolve_book_covers_force_retries_everything(tmp_path, monkeypatch):
    state_db, koreader_db = _seed_library(tmp_path)
    covers._store(state_db, "Pastoral", "", "", "none")
    covers._store(state_db, "Fifteen-Dogs", "", "", "none")

    async def fake_fetch(sdb, vlt, title, session=None):
        return covers._store(sdb, title, "", "", "none")

    monkeypatch.setattr(covers, "fetch_cover", fake_fetch)

    result = await covers.resolve_book_covers(
        state_db, koreader_db, str(tmp_path / "vault"), force=True
    )
    assert result == {"fetched": 0, "missing": 2, "skipped": 0}


# ------------------------------------------------------------------ #
# API surface                                                          #
# ------------------------------------------------------------------ #

@pytest.fixture
def cover_api(tmp_path, monkeypatch):
    state_db, koreader_db = _seed_library(tmp_path)
    vault = tmp_path / "vault"
    vault.mkdir(exist_ok=True)
    monkeypatch.setenv("STATE_DB", state_db)
    monkeypatch.setenv("KOREADER_DB", koreader_db)
    monkeypatch.setenv("VAULT_PATH", str(vault))

    from xteink_service.koreader_sync import app
    return TestClient(app), state_db, vault


def test_list_books_exposes_a_relative_cover_url(cover_api):
    client, state_db, _vault = cover_api
    covers._store(state_db, "Pastoral", "Pastoral/cover.jpg", "deadbeef1234", "ok")

    books = {b["slug"]: b for b in client.get("/api/books").json()}

    assert books["pastoral"]["cover_url"] == "/api/books/pastoral/cover?v=deadbeef1234"
    assert not books["pastoral"]["cover_url"].startswith("http")
    assert books["fifteen-dogs"]["cover_url"] is None


def test_cover_endpoint_serves_jpeg_with_immutable_cache(cover_api):
    client, state_db, vault = cover_api
    data = covers._encode_cover(_png(600, 900))
    book_dir = vault / "Books" / "Pastoral"
    book_dir.mkdir(parents=True)
    (book_dir / "cover.jpg").write_bytes(data)
    covers._store(state_db, "Pastoral", "Pastoral/cover.jpg", "deadbeef1234", "ok")

    hit = client.get("/api/books/pastoral/cover?v=deadbeef1234")
    assert hit.status_code == 200
    assert hit.headers["content-type"] == "image/jpeg"
    assert hit.headers["cache-control"] == "public, max-age=31536000, immutable"

    stale = client.get("/api/books/pastoral/cover?v=oldversion00")
    assert stale.status_code == 200
    assert stale.headers["cache-control"] == "no-cache"


def test_cover_endpoint_404s_without_a_cover(cover_api):
    client, _state_db, _vault = cover_api
    r = client.get("/api/books/fifteen-dogs/cover")
    assert r.status_code == 404
    assert r.json() == {"detail": "no cover"}


def test_cover_endpoint_404s_when_the_file_is_gone(cover_api):
    client, state_db, _vault = cover_api
    covers._store(state_db, "Pastoral", "Pastoral/cover.jpg", "deadbeef1234", "ok")
    assert client.get("/api/books/pastoral/cover").status_code == 404


def test_covers_fetch_endpoint_returns_counts(cover_api, monkeypatch):
    client, _state_db, _vault = cover_api

    async def fake_fetch(sdb, vlt, title, session=None):
        return covers._store(sdb, title, "", "", "none")

    monkeypatch.setattr(covers, "fetch_cover", fake_fetch)

    r = client.post("/api/covers/fetch", json={"force": False})
    assert r.status_code == 200
    assert r.json() == {"fetched": 0, "missing": 2, "skipped": 0}


# ------------------------------------------------------------------ #
# Hand-set covers                                                      #
# ------------------------------------------------------------------ #

@pytest.mark.parametrize("url, fragment", [
    ("http://example.com/c.jpg", "https"),
    ("ftp://example.com/c.jpg", "https"),
    ("https:///c.jpg", "https"),
])
@pytest.mark.asyncio
async def test_a_non_https_url_is_refused(url, fragment):
    with pytest.raises(covers.CoverError) as exc:
        await covers._download_supplied(_FakeSession(), url)
    assert fragment in str(exc.value)


@pytest.mark.parametrize("addr", [
    "127.0.0.1", "10.0.0.5", "192.168.1.1", "172.17.0.2", "169.254.169.254",
])
@pytest.mark.asyncio
async def test_a_url_resolving_to_a_private_address_is_refused(addr, monkeypatch):
    """The server performs this fetch, so an unguarded URL would let the web UI
    reach the homelab: cloud metadata, the Docker bridge, the router."""
    monkeypatch.setattr(
        covers.socket, "getaddrinfo",
        lambda *a, **k: [(None, None, None, "", (addr, 443))],
    )
    with pytest.raises(covers.CoverError) as exc:
        await covers._download_supplied(_FakeSession(), "https://evil.test/c.jpg")
    assert addr in str(exc.value)


@pytest.mark.asyncio
async def test_a_redirect_is_refused(monkeypatch):
    """A 302 to a private address would walk straight past the host check."""
    monkeypatch.setattr(
        covers.socket, "getaddrinfo",
        lambda *a, **k: [(None, None, None, "", ("93.184.216.34", 443))],
    )
    session = _FakeSession(_FakeResponse(b"", status=302))
    with pytest.raises(covers.CoverError) as exc:
        await covers._download_supplied(session, "https://example.com/c.jpg")
    assert "redirect" in str(exc.value)


@pytest.mark.asyncio
async def test_an_oversized_body_is_refused(monkeypatch):
    monkeypatch.setattr(
        covers.socket, "getaddrinfo",
        lambda *a, **k: [(None, None, None, "", ("93.184.216.34", 443))],
    )
    session = _FakeSession(
        _FakeResponse(b"", status=200, headers={"Content-Length": str(3 * 1024 * 1024)})
    )
    with pytest.raises(covers.CoverError) as exc:
        await covers._download_supplied(session, "https://example.com/c.jpg")
    assert "2 MB" in str(exc.value)


@pytest.mark.asyncio
async def test_setting_a_cover_by_url_stores_it_as_manual(tmp_path, monkeypatch):
    monkeypatch.setattr(
        covers.socket, "getaddrinfo",
        lambda *a, **k: [(None, None, None, "", ("93.184.216.34", 443))],
    )
    state_db = str(tmp_path / "state.db")
    vault = str(tmp_path / "vault")
    session = _FakeSession(_FakeResponse(_png(300, 450)))

    info = await covers.set_cover_from_url(
        state_db, vault, "Pastoral", "https://example.com/c.png", session=session
    )

    assert info["status"] == covers.STATUS_OK
    assert info["source"] == covers.SOURCE_MANUAL
    assert (tmp_path / "vault" / "Books" / "Pastoral" / "cover.jpg").is_file()


@pytest.mark.asyncio
async def test_a_non_image_body_reports_why(tmp_path, monkeypatch):
    monkeypatch.setattr(
        covers.socket, "getaddrinfo",
        lambda *a, **k: [(None, None, None, "", ("93.184.216.34", 443))],
    )
    session = _FakeSession(_FakeResponse(b"<html>not an image</html>"))
    with pytest.raises(covers.CoverError) as exc:
        await covers.set_cover_from_url(
            str(tmp_path / "s.db"), str(tmp_path / "v"), "Pastoral",
            "https://example.com/c.png", session=session,
        )
    assert "usable" in str(exc.value)


def test_a_forced_refresh_leaves_a_hand_set_cover_alone(tmp_path):
    state_db = str(tmp_path / "state.db")
    covers._store(state_db, "Pastoral", "Pastoral/cover.jpg", "v1",
                  covers.STATUS_OK, covers.SOURCE_MANUAL)
    covers._store(state_db, "Ring", "Ring/cover.jpg", "v2", covers.STATUS_OK)

    assert covers._manual_titles(state_db) == {"Pastoral"}


def test_clearing_a_cover_removes_the_row_and_the_file(tmp_path):
    state_db = str(tmp_path / "state.db")
    vault = tmp_path / "vault"
    book = vault / "Books" / "Pastoral"
    book.mkdir(parents=True)
    (book / "cover.jpg").write_bytes(b"jpeg")
    covers._store(state_db, "Pastoral", "Pastoral/cover.jpg", "v1",
                  covers.STATUS_OK, covers.SOURCE_MANUAL)

    covers.clear_cover(state_db, str(vault), "Pastoral")

    assert covers.get_covers(state_db) == {}
    assert not (book / "cover.jpg").exists()


# ------------------------------------------------------------------ #
# Choosing a different cover                                           #
# ------------------------------------------------------------------ #

async def test_search_lists_only_works_with_cover_art():
    session = _FakeSession(_FakeResponse(json.dumps({"docs": [
        {"key": "/works/OL2827199W", "title": "Life of Pi",
         "author_name": ["Yann Martel"], "first_publish_year": 2001,
         "edition_count": 115, "cover_i": 11},
        {"key": "/works/OL2W", "title": "No art at all"},
        {"key": "/works/OL3W", "title": "The same scan again", "cover_i": 11},
        {"key": "/works/OL4W", "title": "Placeholder id", "cover_i": -1},
    ]}).encode()))

    found = await covers.search_covers("Life-of-Pi", session=session)

    assert found == [{
        "cover_id": 11, "title": "Life of Pi", "author": "Yann Martel",
        "year": 2001, "work": "OL2827199W", "editions": 115,
    }]
    # A bare hyphen is a Lucene NOT; the folder-style title must not reach
    # Open Library as "Life NOT of NOT Pi".
    assert session.params[0]["q"] == "Life of Pi"


async def test_edition_covers_skip_padding_and_repeats():
    session = _FakeSession(_FakeResponse(json.dumps({"entries": [
        {"title": "Life of Pi", "publishers": ["Canongate"],
         "publish_date": "2002", "covers": [21, -1, None]},
        {"title": "L'histoire de Pi", "covers": [22, 21]},
        {"title": "An edition with no scan"},
    ]}).encode()))

    found = await covers.edition_covers("OL2827199W", session=session)

    assert [c["cover_id"] for c in found] == [21, 22]
    assert found[0]["publisher"] == "Canongate"
    assert found[0]["year"] == "2002"
    assert session.urls == ["https://openlibrary.org/works/OL2827199W/editions.json"]


async def test_edition_covers_refuse_a_malformed_work_id_without_requesting():
    session = _FakeSession()
    with pytest.raises(covers.CoverError):
        await covers.edition_covers("../authors/OL1A", session=session)
    assert session.urls == []


async def test_picking_an_open_library_cover_stores_it_as_manual(tmp_path):
    state_db = str(tmp_path / "state.db")
    session = _FakeSession(_FakeResponse(_png(300, 450)))

    info = await covers.set_cover_from_openlibrary(
        state_db, str(tmp_path / "vault"), "Pastoral", 12840573, session=session
    )

    assert session.urls == ["https://covers.openlibrary.org/b/id/12840573-L.jpg"]
    assert info["status"] == covers.STATUS_OK
    assert info["source"] == covers.SOURCE_MANUAL
    assert (tmp_path / "vault" / "Books" / "Pastoral" / "cover.jpg").is_file()


async def test_picking_a_cover_with_no_real_art_keeps_the_current_one(tmp_path):
    state_db = str(tmp_path / "state.db")
    covers._store(state_db, "Pastoral", "Pastoral/cover.jpg", "v1", covers.STATUS_OK)
    session = _FakeSession(_FakeResponse(_png(1, 1)))

    with pytest.raises(covers.CoverError):
        await covers.set_cover_from_openlibrary(
            state_db, str(tmp_path / "vault"), "Pastoral", 5, session=session
        )

    assert covers.get_covers(state_db)["Pastoral"]["version"] == "v1"


def test_an_upload_keeps_the_orientation_its_exif_asks_for():
    exif = Image.Exif()
    exif[0x0112] = 6  # rotate 90 degrees clockwise to display
    buf = io.BytesIO()
    Image.new("RGB", (300, 200), (120, 90, 60)).save(buf, format="JPEG", exif=exif)

    out = Image.open(io.BytesIO(covers._encode_cover(buf.getvalue())))

    assert out.size == (200, 300)


async def test_a_removed_cover_is_never_refetched(tmp_path, monkeypatch):
    state_db, koreader_db = _seed_library(tmp_path)
    vault = tmp_path / "vault"
    book = vault / "Books" / "Pastoral"
    book.mkdir(parents=True)
    (book / "cover.jpg").write_bytes(b"jpeg")
    covers._store(state_db, "Pastoral", "Pastoral/cover.jpg", "v1", covers.STATUS_OK)
    asked: list[str] = []

    async def fake_fetch(sdb, vlt, title, session=None):
        asked.append(title)
        return covers._store(sdb, title, "", "", "none")

    monkeypatch.setattr(covers, "fetch_cover", fake_fetch)

    covers.remove_cover(state_db, str(vault), "Pastoral")
    await covers.resolve_book_covers(state_db, koreader_db, str(vault))
    await covers.resolve_book_covers(state_db, koreader_db, str(vault), force=True)

    assert not (book / "cover.jpg").exists()
    assert "Pastoral" not in asked
    assert covers.get_covers(state_db)["Pastoral"]["status"] == covers.STATUS_NONE


# ------------------------------------------------------------------ #
# Cover editing API                                                    #
# ------------------------------------------------------------------ #

def _books(client) -> dict:
    return {b["slug"]: b for b in client.get("/api/books").json()}


def test_deleting_a_cover_hides_the_copy_under_the_books_other_title(cover_api):
    """A book owns one row per title: its screenshot folder and its alias. The
    automatic copy under the other title must not show through a deletion."""
    client, state_db, _vault = cover_api
    with sqlite3.connect(state_db) as conn:
        conn.execute(
            "INSERT INTO document_aliases (hash, title, kind) VALUES (?,?,?)",
            ("h_fd", "Fifteen Dogs - Andre Alexis", "book"),
        )
    covers._store(state_db, "Fifteen-Dogs", "Fifteen-Dogs/cover.jpg", "aaaa", "ok")
    covers._store(state_db, "Fifteen Dogs - Andre Alexis",
                  "Fifteen Dogs - Andre Alexis/cover.jpg", "bbbb", "ok")

    r = client.delete("/api/books/fifteen-dogs/cover")

    assert r.status_code == 200
    assert r.json() == {"slug": "fifteen-dogs", "cover_url": None, "source": "manual"}
    listed = _books(client)["fifteen-dogs"]
    assert listed["cover_url"] is None
    assert listed["cover_source"] == "manual"
    assert client.get("/api/books/fifteen-dogs/cover").status_code == 404


def test_choosing_a_search_result_replaces_the_cover(cover_api, monkeypatch):
    client, state_db, _vault = cover_api
    covers._store(state_db, "Fifteen-Dogs", "Fifteen-Dogs/cover.jpg", "aaaa", "ok")
    asked: list[str] = []

    async def fake_download(_session, url):
        asked.append(url)
        return _png(300, 450)

    monkeypatch.setattr(covers, "_download_image", fake_download)

    r = client.put("/api/books/fifteen-dogs/cover", json={"cover_id": 987})

    assert r.status_code == 200
    body = r.json()
    assert asked == ["https://covers.openlibrary.org/b/id/987-L.jpg"]
    assert body["source"] == "manual"
    assert body["cover_url"].startswith("/api/books/fifteen-dogs/cover?v=")
    assert body["cover_url"] != "/api/books/fifteen-dogs/cover?v=aaaa"
    assert _books(client)["fifteen-dogs"]["cover_url"] == body["cover_url"]
    assert client.get(body["cover_url"]).headers["content-type"] == "image/jpeg"


@pytest.mark.parametrize("payload", [
    {}, {"url": "  "}, {"cover_id": 1, "url": "https://example.com/c.jpg"},
])
def test_a_cover_choice_needs_exactly_one_source(cover_api, payload):
    client, _state_db, _vault = cover_api
    assert client.put("/api/books/fifteen-dogs/cover", json=payload).status_code == 400


def test_uploading_an_image_replaces_the_cover(cover_api):
    client, _state_db, vault = cover_api

    r = client.put(
        "/api/books/fifteen-dogs/cover/image", content=_png(300, 450),
        headers={"Content-Type": "image/png"},
    )

    assert r.status_code == 200
    assert r.json()["source"] == "manual"
    assert (vault / "Books" / "Fifteen-Dogs" / "cover.jpg").is_file()


def test_an_upload_that_is_not_an_image_says_why(cover_api):
    client, _state_db, _vault = cover_api
    r = client.put("/api/books/fifteen-dogs/cover/image", content=b"<html></html>")
    assert r.status_code == 400
    assert "usable" in r.json()["detail"]


def test_an_oversized_upload_is_refused(cover_api, monkeypatch):
    client, _state_db, vault = cover_api
    monkeypatch.setattr(covers, "MAX_UPLOAD_BYTES", 1024)

    r = client.put("/api/books/fifteen-dogs/cover/image", content=b"x" * 4096)

    assert r.status_code == 413
    assert not (vault / "Books" / "Fifteen-Dogs" / "cover.jpg").exists()


def test_resetting_hands_the_cover_back_to_the_automatic_lookup(cover_api, monkeypatch):
    client, state_db, vault = cover_api
    covers.remove_cover(state_db, str(vault), "Fifteen-Dogs")
    asked: list[str] = []

    async def fake_fetch(sdb, _vault, title, session=None):
        asked.append(title)
        return covers._store(sdb, title, "Fifteen-Dogs/cover.jpg", "cccc", "ok")

    monkeypatch.setattr(covers, "fetch_cover", fake_fetch)

    r = client.post("/api/books/fifteen-dogs/cover/reset")

    assert asked == ["Fifteen-Dogs"]
    assert r.json() == {
        "slug": "fifteen-dogs",
        "cover_url": "/api/books/fifteen-dogs/cover?v=cccc",
        "source": "openlibrary",
    }


def test_cover_edits_404_for_an_unknown_book(cover_api):
    client, _state_db, _vault = cover_api
    assert client.delete("/api/books/no-such-book/cover").status_code == 404
    assert client.post("/api/books/no-such-book/cover/reset").status_code == 404


def test_search_endpoint_points_thumbnails_at_this_backend(cover_api, monkeypatch):
    client, _state_db, _vault = cover_api

    async def fake_search(q, session=None):
        return [{"cover_id": 11, "title": q, "author": "", "year": None,
                 "work": "OL1W", "editions": 3}]

    monkeypatch.setattr(covers, "search_covers", fake_search)

    found = client.get("/api/covers/search", params={"q": "fifteen dogs"}).json()

    assert found[0]["title"] == "fifteen dogs"
    assert found[0]["preview_url"] == "/api/covers/preview/11"


def test_preview_endpoint_serves_real_art_and_404s_a_placeholder(cover_api, monkeypatch):
    client, _state_db, _vault = cover_api

    async def fake_download(_session, url):
        return _png(180, 270) if "/11-M.jpg" in url else _png(1, 1)

    monkeypatch.setattr(covers, "_download_image", fake_download)

    hit = client.get("/api/covers/preview/11")
    assert hit.status_code == 200
    assert hit.headers["content-type"] == "image/jpeg"
    assert client.get("/api/covers/preview/12").status_code == 404
