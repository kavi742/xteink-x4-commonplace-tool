"""Reading a physical book: page logging, ISBN lookup and photographed passages.

A paper book has no device to report where the reader is, so the reader says
so by hand. It is stored exactly as a device's reading is: rows in
``progress_updates`` under the document id ``paper:<slug>``, an alias naming
the book, and a page count in ``book_pages``. The reading log, the per-book
calendar and stats, the book list and the vault note all work unchanged.

What differs from a device:

* The reader gives a page, not a percentage. The page is kept verbatim in
  ``progress`` so that correcting the edition's page count later can rescale
  every earlier entry instead of leaving them wrong.
* An entry can be dated in the past, which no device push ever is. Readers of
  ``progress_updates`` that mean "newest" therefore order by ``timestamp``.
* A paper position is never offered to a device. kosync links documents by
  title, and a page in a paperback says nothing about where to open an epub;
  ``koreader_sync._linked_documents`` leaves ``paper:`` ids out.

A passage is captured by photographing the page. The photo goes through the
same store as a device screenshot (``synced_screenshots``, a file beside the
book's other images, a JSON sidecar, the book note), so OCR, highlights, notes,
search and review apply to it without knowing where it came from.
"""
import asyncio
import contextlib
import hashlib
import io
import logging
import re
import sqlite3
from datetime import date, datetime, timedelta, timezone

import aiohttp
from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request
from PIL import Image, ImageOps
from pydantic import BaseModel

from xteink_service import book_pages
from xteink_service.api import (
    FINISHED, _book_titles_for_slug, _koreader_db, _state_db, _vault_path,
)
from xteink_service.book_pages import _OL_SEARCH, _USER_AGENT, _clean_query
from xteink_service.booktitle import canonical_book_slug
from xteink_service.content_kind import ARTICLE, BOOK, alias_rows, vault_root_for
from xteink_service.state import SyncState
from xteink_service.vault_writer import VaultWriter, _sanitize

logger = logging.getLogger(__name__)

PAPER_PREFIX = "paper:"
DEVICE = "Paper"
DEVICE_ID = "paper"
# book_pages.source for a count the reader typed in from their own edition.
PAGES_SOURCE = "paper"

_OL_BOOKS = "https://openlibrary.org/api/books"
_TIMEOUT = 12
_SEARCH_LIMIT = 8
_MAX_PAGES = 20000

MAX_PHOTO_BYTES = 15 * 1024 * 1024
_PHOTO_FORMATS = ("JPEG", "PNG", "WEBP")
# Enough for Tesseract to read a full page of body text, small enough that a
# phone photo does not put megabytes into the Syncthing share per passage.
_PHOTO_MAX_EDGE = 2000
_PHOTO_QUALITY = 85

router = APIRouter()


class PaperError(ValueError):
    """A request that cannot be stored, with a reason for the reader."""


def is_paper(document: str | None) -> bool:
    """True for a document id that stands for a physical book."""
    return bool(document) and document.startswith(PAPER_PREFIX)


def document_for(title: str) -> str:
    """The stable document id for a paper book, derived from its title."""
    slug = canonical_book_slug(title)
    if not slug:
        raise PaperError("the book needs a title")
    return PAPER_PREFIX + slug


def _store():
    # Built per call from the environment, like api.py's connections, rather
    # than sharing koreader_sync's module-level store.
    from xteink_service.koreader_sync import ProgressStore
    return ProgressStore(_koreader_db())


# ------------------------------------------------------------------ #
# Logging a page                                                       #
# ------------------------------------------------------------------ #

def _timestamp_for(day: date | None) -> int:
    """When an entry happened: now, or midday on a past day.

    Midday keeps a backdated entry on its own calendar day for any viewer whose
    timezone is within half a day of the server's.
    """
    now = datetime.now()
    if day is None or day == now.date():
        return int(now.timestamp())
    # One day of slack: the reader's "today" can be ahead of the server's.
    if day > now.date() + timedelta(days=1):
        raise PaperError("that date is in the future")
    return int(datetime(day.year, day.month, day.day, 12).timestamp())


def _rows(document: str) -> list[dict]:
    """Every entry for one paper book, oldest first."""
    store = _store()
    with store._connect() as conn:
        conn.row_factory = sqlite3.Row
        return [dict(r) for r in conn.execute(
            "SELECT * FROM progress_updates WHERE document = ? "
            "ORDER BY timestamp, id", (document,),
        )]


def _rescale(document: str, total_pages: int) -> None:
    """Recompute every stored percentage from its page and a new page count."""
    store = _store()
    with store._connect() as conn:
        conn.execute(
            "UPDATE progress_updates "
            "SET percentage = MIN(1.0, CAST(progress AS REAL) / ?) "
            "WHERE document = ?",
            (total_pages, document),
        )


def _advance_tbr(title: str, tbr_id: int | None, finished: bool) -> dict | None:
    """Move the book's to-be-read entry along with the reading.

    Queued becomes reading on any logged page, and the last page marks it
    done. A finished entry is left alone: reading a book again is not a reason
    to pull it back onto the list.
    """
    from xteink_service.api import _ensure_tbr
    with sqlite3.connect(_state_db()) as conn:
        conn.row_factory = sqlite3.Row
        _ensure_tbr(conn)
        row = None
        if tbr_id is not None:
            row = conn.execute("SELECT * FROM tbr_books WHERE id = ?", (tbr_id,)).fetchone()
        if row is None:
            target = canonical_book_slug(title)
            row = next(
                (r for r in conn.execute("SELECT * FROM tbr_books ORDER BY id")
                 if canonical_book_slug(r["title"]) == target),
                None,
            )
        if row is None:
            return None
        status = row["status"]
        if status != "done":
            status = "done" if finished else "reading"
        if status != row["status"]:
            conn.execute("UPDATE tbr_books SET status = ? WHERE id = ?", (status, row["id"]))
            logger.info("TBR: %s is now %s", row["title"], status)
        # `previous` is what an undo of this entry has to put back.
        return {"id": row["id"], "title": row["title"], "status": status,
                "previous": row["status"], "changed": status != row["status"]}


def _write_vault(document: str, title: str, author: str, entry: dict) -> None:
    """Mirror one entry into the vault notes. Never fatal: the DB is the record."""
    vault = _vault_path()
    if not vault.is_dir():
        return
    try:
        day = datetime.fromtimestamp(entry["timestamp"]).date()
        others = [r for r in _rows(document) if r["id"] != entry["id"]]
        same_day = [r for r in others
                    if datetime.fromtimestamp(r["timestamp"]).date() == day]
        earlier = [r for r in others
                   if datetime.fromtimestamp(r["timestamp"]).date() < day]
        pct = entry["percentage"] * 100
        vw = VaultWriter(str(vault))
        vw.write_reading_log(
            day, title, pct, progress=entry["progress"],
            prev_percentage=earlier[-1]["percentage"] * 100 if earlier else None,
            prev_day=(datetime.fromtimestamp(earlier[-1]["timestamp"]).date()
                      if earlier else None),
        )
        vw.update_book_timeline(
            title, author, day, pct, progress=entry["progress"],
            first_today_pct=same_day[0]["percentage"] * 100 if same_day else None,
            kind=BOOK,
        )
    except Exception as exc:
        logger.warning("Vault write failed for %s: %s", title, exc)


def log_reading(
    title: str, page: int, *, author: str = "", total_pages: int | None = None,
    day: date | None = None, tbr_id: int | None = None,
) -> dict:
    """Record that the reader has reached ``page`` of a physical book."""
    title = (title or "").strip()
    document = document_for(title)
    state_db = _state_db()

    state = SyncState(state_db)
    # INSERT OR IGNORE: a title already on record wins, because that title is
    # the key the page count is stored under.
    state.set_title(document, title, resolved_by="paper", kind=BOOK)
    title = state.get_title(document) or title

    known = book_pages.get_page_counts(state_db).get(title)
    total = total_pages or (known["total_pages"] if known else None)
    if not total:
        raise PaperError("how many pages does your edition have?")
    if not 1 <= total <= _MAX_PAGES:
        raise PaperError(f"a book has between 1 and {_MAX_PAGES} pages")
    if not 1 <= page <= total:
        raise PaperError(f"page {page} is not between 1 and {total}")
    timestamp = _timestamp_for(day)

    before = _rows(document)
    if total_pages and (not known or known["total_pages"] != total_pages):
        book_pages._store(state_db, title, total_pages, PAGES_SOURCE)
        if before:
            _rescale(document, total_pages)
            before = _rows(document)

    when = datetime.fromtimestamp(timestamp).date()
    same_day = [r for r in before
                if datetime.fromtimestamp(r["timestamp"]).date() == when]
    if same_day and same_day[-1]["progress"] == str(page):
        entry = same_day[-1]
    else:
        _store().upsert(
            document=document, progress=str(page), percentage=page / total,
            device=DEVICE, device_id=DEVICE_ID, title=title, author=author,
            timestamp=timestamp,
        )
        entry = max(_rows(document), key=lambda r: r["id"])
        _write_vault(document, title, author, entry)
        logger.info("Paper: %s p.%d of %d", title, page, total)

    finished = page / total >= FINISHED
    return {
        "id": entry["id"],
        "document": document,
        "title": title,
        "slug": canonical_book_slug(title),
        "page": page,
        "total_pages": total,
        "percentage_display": round(page / total * 100, 1),
        "at": datetime.fromtimestamp(entry["timestamp"], tz=timezone.utc).isoformat(),
        "finished": finished,
        "first_entry": not before,
        "tbr": _advance_tbr(title, tbr_id, finished),
    }


def delete_entry(entry_id: int) -> bool:
    """Remove one hand-made entry. Device rows are never touched from here."""
    store = _store()
    with store._connect() as conn:
        cur = conn.execute(
            "DELETE FROM progress_updates WHERE id = ? AND device_id = ?",
            (entry_id, DEVICE_ID),
        )
        return cur.rowcount > 0


def _entry_view(row: dict, totals: dict[str, dict], titles: dict[str, str]) -> dict:
    title = titles.get(row["document"]) or row["title"] or ""
    info = totals.get(title)
    page = int(row["progress"]) if (row["progress"] or "").isdigit() else None
    return {
        "id": row["id"],
        "document": row["document"],
        "title": title,
        "author": row["author"] or "",
        "slug": canonical_book_slug(title),
        "page": page,
        "total_pages": info["total_pages"] if info else None,
        "percentage_display": round((row["percentage"] or 0) * 100, 1),
        "at": datetime.fromtimestamp(row["timestamp"], tz=timezone.utc).isoformat(),
        "finished": (row["percentage"] or 0) >= FINISHED,
    }


def _paper_rows(limit: int | None = None) -> list[dict]:
    """Paper entries, newest first, shaped for the UI."""
    state_db = _state_db()
    with sqlite3.connect(state_db) as conn:
        titles = {h: t for h, t, _kind in alias_rows(conn) if is_paper(h)}
    totals = book_pages.get_page_counts(state_db)
    store = _store()
    with store._connect() as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM progress_updates WHERE device_id = ? "
            "ORDER BY timestamp DESC, id DESC" + (" LIMIT ?" if limit else ""),
            (DEVICE_ID, limit) if limit else (DEVICE_ID,),
        ).fetchall()
    return [_entry_view(dict(r), totals, titles) for r in rows]


def list_books() -> list[dict]:
    """Each paper book at its latest entry, most recently read first."""
    latest: dict[str, dict] = {}
    for entry in _paper_rows():
        latest.setdefault(entry["document"], entry)
    return list(latest.values())


# ------------------------------------------------------------------ #
# Finding the book: ISBN or title                                      #
# ------------------------------------------------------------------ #

_ISBN = re.compile(r"(?:\d{9}[\dX]|\d{13})")
_YEAR = re.compile(r"\b(\d{4})\b")
_COVER_ID = re.compile(r"/b/id/(\d+)-")


@contextlib.asynccontextmanager
async def _session_or_own(session: aiohttp.ClientSession | None):
    if session is not None:
        yield session
        return
    async with aiohttp.ClientSession(
        timeout=aiohttp.ClientTimeout(total=_TIMEOUT)
    ) as own:
        yield own


async def _get_json(session: aiohttp.ClientSession, url: str, params: dict) -> dict:
    async with session.get(
        url, params=params, headers={"User-Agent": _USER_AGENT}
    ) as resp:
        if resp.status != 200:
            raise PaperError(f"Open Library answered HTTP {resp.status}")
        data = await resp.json(content_type=None)
    return data if isinstance(data, dict) else {}


def _positive(value) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None


async def lookup_isbn(
    isbn: str, session: aiohttp.ClientSession | None = None
) -> dict | None:
    """The edition a barcode names, or None if Open Library does not know it.

    An ISBN identifies one edition, so the page count here is the reader's own
    copy's, not the median across editions that a title search returns.
    """
    isbn = re.sub(r"[\s-]", "", isbn or "").upper()
    if not _ISBN.fullmatch(isbn):
        raise PaperError("that is not an ISBN")
    key = f"ISBN:{isbn}"
    async with _session_or_own(session) as http:
        data = await _get_json(
            http, _OL_BOOKS, {"bibkeys": key, "format": "json", "jscmd": "data"}
        )
    book = data.get(key)
    if not isinstance(book, dict) or not book.get("title"):
        return None
    year = _YEAR.search(str(book.get("publish_date") or ""))
    cover = _COVER_ID.search(str((book.get("cover") or {}).get("medium") or ""))
    return {
        "title": book["title"],
        "author": ", ".join(
            a.get("name", "") for a in (book.get("authors") or [])[:2] if a.get("name")
        ),
        "year": int(year.group(1)) if year else None,
        "total_pages": _positive(book.get("number_of_pages")),
        "isbn": isbn,
        "cover_id": int(cover.group(1)) if cover else None,
    }


async def search_titles(
    query: str, session: aiohttp.ClientSession | None = None
) -> list[dict]:
    """Open Library works matching a typed title, with a typical page count."""
    cleaned = _clean_query(query)
    if not cleaned:
        return []
    params = {
        "q": cleaned,
        "fields": "title,author_name,first_publish_year,number_of_pages_median,cover_i",
        "limit": _SEARCH_LIMIT,
    }
    async with _session_or_own(session) as http:
        data = await _get_json(http, _OL_SEARCH, params)
    return [
        {
            "title": doc.get("title") or "",
            "author": ", ".join((doc.get("author_name") or [])[:2]),
            "year": doc.get("first_publish_year"),
            "total_pages": _positive(doc.get("number_of_pages_median")),
            "isbn": None,
            "cover_id": _positive(doc.get("cover_i")),
        }
        for doc in data.get("docs") or []
        if doc.get("title")
    ]


async def _ensure_cover(title: str, cover_id: int | None) -> None:
    """Fetch a cover for a newly logged book instead of waiting for a device sync.

    The automatic lookup only runs when the X4 enters File Transfer, which a
    paper book has no reason to trigger. A scanned ISBN names the exact edition,
    so its cover is preferred over the top match for the title.
    """
    try:
        from xteink_service import covers
        from xteink_service.api import _cover_rows_by_slug
        if canonical_book_slug(title) in _cover_rows_by_slug():
            return
        state_db, vault = _state_db(), str(_vault_path())
        if cover_id:
            try:
                await covers.set_cover_from_openlibrary(
                    state_db, vault, title, cover_id, source=covers.SOURCE_AUTO
                )
                return
            except covers.CoverError:
                pass
        await covers.fetch_cover(state_db, vault, title)
    except Exception as exc:
        logger.debug("cover fetch for paper book %r failed: %s", title, exc)


# ------------------------------------------------------------------ #
# A photographed page                                                  #
# ------------------------------------------------------------------ #

def _prepare_photo(raw: bytes) -> bytes:
    """Validate an uploaded image and re-encode it as an upright JPEG."""
    try:
        img = Image.open(io.BytesIO(raw))
        if (img.format or "").upper() not in _PHOTO_FORMATS:
            raise PaperError("that file is not a JPEG, PNG or WEBP image")
        # A phone stores its rotation in EXIF, which the re-encode drops, and
        # Tesseract reads nothing from a page lying on its side.
        img = ImageOps.exif_transpose(img).convert("RGB")
        img.thumbnail((_PHOTO_MAX_EDGE, _PHOTO_MAX_EDGE))
        out = io.BytesIO()
        img.save(out, format="JPEG", quality=_PHOTO_QUALITY)
    except PaperError:
        raise
    except Exception as exc:
        raise PaperError("that file is not a usable image") from exc
    return out.getvalue()


def _ocr_photo(jpeg: bytes) -> str | None:
    """Read the text off a photographed page."""
    from xteink_service.archiver import ScreenshotArchiver
    try:
        # A photo has uneven light and a coloured cast that an e-ink
        # screenshot never has; flattening both is what makes it legible.
        img = ImageOps.autocontrast(ImageOps.grayscale(Image.open(io.BytesIO(jpeg))))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
    except Exception as exc:
        logger.warning("Could not prepare photo for OCR: %s", exc)
        return None
    return ScreenshotArchiver._ocr_image(buf.getvalue())


def _photo_book_title(conn: sqlite3.Connection, book: str) -> str:
    """The folder a book's images already live in, else the name given.

    A book has one image folder, named after its screenshot title when it has
    device screenshots. A photo of the same book must land beside them rather
    than open a second folder under the alias title.
    """
    titles = _book_titles_for_slug(conn, book)
    if titles:
        return titles[0]
    target = canonical_book_slug(book)
    for _hash, title, kind in alias_rows(conn):
        if kind != ARTICLE and canonical_book_slug(title) == target:
            return title
    return book


def save_photo(book: str, raw: bytes, day: date | None = None) -> dict:
    """Store a photographed page as a passage of ``book``. Returns its row."""
    book = (book or "").strip()
    if not canonical_book_slug(book):
        raise PaperError("choose the book this page is from")
    if len(raw) > MAX_PHOTO_BYTES:
        raise PaperError(
            f"that photo is larger than {MAX_PHOTO_BYTES // (1024 * 1024)} MB"
        )
    jpeg = _prepare_photo(raw)
    day = day or date.today()
    content_hash = hashlib.sha256(raw).hexdigest()
    state_db = _state_db()

    state = SyncState(state_db)  # also creates the schema if nothing has synced yet
    with sqlite3.connect(state_db) as conn:
        conn.row_factory = sqlite3.Row
        title = _photo_book_title(conn, book)
        if _sanitize(title) in ("", ".", ".."):
            raise PaperError(f"no vault folder can be derived from the title {title!r}")
        existing = conn.execute(
            "SELECT * FROM synced_screenshots WHERE content_hash = ? AND book_title = ?",
            (content_hash, title),
        ).fetchone()
    if existing:
        return {**dict(existing), "duplicate": True}

    ocr_text = _ocr_photo(jpeg)
    vault = VaultWriter(str(_vault_path()))
    embed = vault.write_photo(title, day, jpeg, BOOK)
    device_path = f"photo:{embed}"
    vault.write_screenshot_meta(
        embed, device_path, content_hash, title, day.isoformat(), ocr_text, BOOK
    )
    vault.append_to_daily_note(title, day, embed, ocr_text, BOOK)
    state.mark_synced(
        device_path, content_hash, title, day.isoformat(), ocr_text,
        vault_png_path=embed, vault_root=vault_root_for(BOOK),
    )
    logger.info("Paper: photo archived %s  ocr=%s", embed,
                f"{len(ocr_text)} chars" if ocr_text else "empty")
    with sqlite3.connect(state_db) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM synced_screenshots WHERE device_path = ? AND content_hash = ?",
            (device_path, content_hash),
        ).fetchone()
    return {**dict(row), "duplicate": False}


# ------------------------------------------------------------------ #
# HTTP                                                                 #
# ------------------------------------------------------------------ #

class PaperLogIn(BaseModel):
    title: str
    page: int
    author: str = ""
    total_pages: int | None = None
    # YYYY-MM-DD in the reader's own calendar; omitted means now.
    date: str | None = None
    tbr_id: int | None = None
    # From an ISBN lookup: the cover of the reader's own edition.
    cover_id: int | None = None


def _parse_day(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="the date must be YYYY-MM-DD") from exc


@router.get("/api/paper/books")
async def paper_books():
    """Physical books that have been logged, most recently read first."""
    return list_books()


@router.get("/api/paper/entries")
async def paper_entries(limit: int = 8):
    """The latest hand-made entries, so a mistyped page can be found and removed."""
    return _paper_rows(max(1, min(limit, 100)))


@router.get("/api/paper/lookup")
async def paper_lookup(isbn: str = "", q: str = ""):
    """Find a book by scanned ISBN or by typed title. Always a list."""
    try:
        if isbn.strip():
            found = await lookup_isbn(isbn)
            return [found] if found else []
        return await search_titles(q)
    except PaperError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Open Library lookup failed: {exc}") from exc


@router.post("/api/paper/log")
async def paper_log(body: PaperLogIn, background: BackgroundTasks):
    """Record the page reached in a physical book."""
    try:
        entry = log_reading(
            body.title, body.page, author=body.author.strip(),
            total_pages=body.total_pages, day=_parse_day(body.date),
            tbr_id=body.tbr_id,
        )
    except PaperError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if entry["first_entry"]:
        background.add_task(_ensure_cover, entry["title"], body.cover_id)
    return entry


@router.delete("/api/paper/log/{entry_id}")
async def paper_log_delete(entry_id: int):
    """Remove a hand-made entry. Refuses anything a device reported."""
    if not delete_entry(entry_id):
        raise HTTPException(status_code=404, detail="no paper entry with that id")
    return {"deleted": entry_id}


@router.post("/api/paper/photos")
async def paper_photo(
    request: Request, book: str = "", on: str | None = Query(None, alias="date"),
):
    """Archive a photographed page, sent as the request body, as a passage."""
    day = _parse_day(on)
    too_large = HTTPException(
        status_code=413,
        detail=f"that photo is larger than {MAX_PHOTO_BYTES // (1024 * 1024)} MB",
    )
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > MAX_PHOTO_BYTES:
        raise too_large
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > MAX_PHOTO_BYTES:
            raise too_large
    try:
        # Decoding and OCR take seconds; kosync pushes share this event loop.
        return await asyncio.to_thread(save_photo, book, bytes(raw), day)
    except PaperError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
