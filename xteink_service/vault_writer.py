import json
import logging
import os
import re
from datetime import date, datetime, timezone
from pathlib import Path

from xteink_service.content_kind import vault_root_for

logger = logging.getLogger(__name__)


def _sanitize(name: str) -> str:
    """Remove characters unsafe for filesystem paths from a book/file name."""
    return "".join(c for c in name if c.isalnum() or c in " .-_").strip()


def _parse_cfi(progress: str | None) -> str | None:
    """Extract a human-readable position indicator from a KOReader progress string."""
    if not progress:
        return None
    m = re.search(r'DocFragment\[(\d+)\]', progress)
    if m:
        return f"§{m.group(1)}"
    stripped = progress.strip()
    if stripped.lstrip('-').isdigit():
        return f"p.{stripped}"
    return None


_DATE_HEADING = re.compile(r"^## (\d{4}-\d{2}-\d{2})\s*$")


def _add_to_day(content: str, date_str: str, block: str, newest_first: bool = False) -> str:
    """Return ``content`` with ``block`` at the end of its ``## date`` section.

    A missing section is created in date order rather than at the end. Until
    entries could be dated in the past (paper.py) every new day was the newest,
    so appending was the same thing; a backdated day appended last would
    collect everything written after it under the wrong date.
    """
    lines = content.splitlines(keepends=True)
    headings = [
        (i, m.group(1)) for i, ln in enumerate(lines)
        if (m := _DATE_HEADING.match(ln))
    ]
    at = next((i for i, d in headings if d == date_str), None)
    if at is not None:
        end = next(
            (i for i in range(at + 1, len(lines)) if lines[i].startswith("## ")),
            len(lines),
        )
        if end == len(lines):
            return content + block
        # Keep the blank line that separates this section from the next.
        while end > at + 1 and not lines[end - 1].strip():
            end -= 1
        return "".join(lines[:end]) + block + "".join(lines[end:])

    after = next(
        (i for i, d in headings if (d < date_str if newest_first else d > date_str)),
        None,
    )
    if after is None:
        return content + f"\n## {date_str}\n\n{block}"
    return "".join(lines[:after]) + f"## {date_str}\n\n{block}\n" + "".join(lines[after:])


class VaultWriter:
    """Writes screenshots and reading diary entries to the Obsidian vault."""

    def __init__(self, vault_path: str):
        self.vault_path = Path(vault_path)

    # ------------------------------------------------------------------ #
    # Screenshots                                                          #
    # ------------------------------------------------------------------ #

    def write_screenshot(
        self, book_title: str, day: date, png_data: bytes, index: int,
        kind: str = "book",
    ) -> str:
        """
        Write PNG bytes to <root>/<book>/<date>-NN.png, where <root> is Books or
        Articles. Returns the root-relative embed path used in the note
        (e.g. 'Pastoral/2026-07-04-01.png').
        """
        date_str = day.strftime("%Y-%m-%d")
        filename = f"{date_str}-{index:02d}.png"
        book_slug = _sanitize(book_title)
        book_dir = self.vault_path / vault_root_for(kind) / book_slug
        book_dir.mkdir(parents=True, exist_ok=True)
        (book_dir / filename).write_bytes(png_data)
        logger.debug("Wrote %s", book_dir / filename)
        return f"{book_slug}/{filename}"

    def write_photo(
        self, book_title: str, day: date, jpeg_data: bytes, kind: str = "book",
    ) -> str:
        """
        Write a photographed page to <root>/<book>/<date>-photo-NN.jpg, taking
        the next free NN. Returns the root-relative embed path, like
        ``write_screenshot``.
        """
        date_str = day.strftime("%Y-%m-%d")
        book_slug = _sanitize(book_title)
        book_dir = self.vault_path / vault_root_for(kind) / book_slug
        book_dir.mkdir(parents=True, exist_ok=True)
        n = 1
        while (book_dir / f"{date_str}-photo-{n:02d}.jpg").exists():
            n += 1
        final = book_dir / f"{date_str}-photo-{n:02d}.jpg"
        # Syncthing watches this tree, so a peer must never see a partial file.
        tmp = final.with_name(final.name + ".tmp")
        tmp.write_bytes(jpeg_data)
        os.replace(tmp, final)
        logger.debug("Wrote %s", final)
        return f"{book_slug}/{final.name}"

    # ------------------------------------------------------------------ #
    # Highlight marks                                                      #
    # ------------------------------------------------------------------ #
    # Symmetric by construction: the mark is a literal substring replace, so a
    # passage that never matched was never marked and the unmark finds nothing
    # to do. Both are non-fatal; a vault write failure must not fail the API.

    def _note_path(self, book_title: str, root: str) -> Path:
        return self.vault_path / root / f"{_sanitize(book_title)}.md"

    def mark_highlight(self, book_title: str, selected_text: str, root: str = "Books") -> bool:
        """Wrap the first unmarked occurrence in ==…==. True if the note changed."""
        if not book_title or not selected_text:
            return False
        marked = f"=={selected_text}=="
        try:
            note = self._note_path(book_title, root)
            content = note.read_text()
            if marked in content or selected_text not in content:
                return False
            note.write_text(content.replace(selected_text, marked, 1))
            return True
        except OSError as exc:
            logger.warning("Vault highlight mark failed: %s", exc)
            return False

    def unmark_highlight(self, book_title: str, selected_text: str, root: str = "Books") -> bool:
        """Strip the first ==…== around this passage. True if the note changed."""
        if not book_title or not selected_text:
            return False
        marked = f"=={selected_text}=="
        try:
            note = self._note_path(book_title, root)
            content = note.read_text()
            if marked not in content:
                return False
            note.write_text(content.replace(marked, selected_text, 1))
            return True
        except OSError as exc:
            logger.warning("Vault highlight unmark failed: %s", exc)
            return False

    def write_screenshot_meta(
        self,
        embed_path: str,
        device_path: str,
        content_hash: str,
        book_title: str,
        sync_date: str,
        ocr_text: str | None,
        kind: str = "book",
    ) -> None:
        """
        Write a JSON sidecar alongside the PNG.
        Provides a DB-independent backup: the vault folder is self-contained.
        """
        png_path = self.vault_path / vault_root_for(kind) / embed_path
        meta = {
            "device_path": device_path,
            "content_hash": content_hash,
            "book_title": book_title,
            "kind": kind,
            "sync_date": sync_date,
            "ocr_text": ocr_text,
            "archived_at": datetime.now(timezone.utc).isoformat(),
        }
        json_path = png_path.with_suffix(".json")
        json_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False))
        logger.debug("Wrote sidecar %s", json_path)

    def append_to_daily_note(
        self,
        book_title: str,
        day: date,
        embed_path: str,
        ocr_text: str | None = None,
        kind: str = "book",
    ) -> None:
        """
        Append a screenshot embed (and optional collapsible OCR callout) to
        <root>/<book>.md under a ## YYYY-MM-DD date heading.
        Creates the note with frontmatter if it doesn't exist.
        """
        date_str = day.strftime("%Y-%m-%d")
        book_slug = _sanitize(book_title)
        note_path = self.vault_path / vault_root_for(kind) / f"{book_slug}.md"

        if not note_path.exists():
            note_path.parent.mkdir(parents=True, exist_ok=True)
            note_path.write_text(f'---\ntitle: "{book_title}"\n---\n')

        block = f"![[{embed_path}]]\n"
        if ocr_text:
            body = "\n".join(
                f"> {line}" if line.strip() else ">"
                for line in ocr_text.splitlines()
            )
            block += f"> [!quote] OCR text\n{body}\n\n"
        else:
            block += "\n"
        note_path.write_text(_add_to_day(note_path.read_text(), date_str, block))

    # ------------------------------------------------------------------ #
    # Reading log / book timeline (Phase 7)                               #
    # ------------------------------------------------------------------ #

    def _write_persistent_log(self, day: date, title: str, new_line: str) -> None:
        """
        Write/update a reading entry in the all-time Reading Log.md.
        Newest date headings are inserted at the top; one line per book per day,
        replaced in-place on subsequent syncs.
        """
        log_path = self.vault_path / "Reading Log.md"
        date_heading = f"## {day.strftime('%Y-%m-%d')}"

        if not log_path.exists():
            log_path.parent.mkdir(parents=True, exist_ok=True)
            log_path.write_text(f"# Reading Log\n\n{date_heading}\n\n{new_line}")
            return

        content = log_path.read_text()
        lines = content.splitlines(keepends=True)

        if date_heading + "\n" in content or date_heading + "\r" in content or (date_heading in content):
            # Date exists — replace the entry for this title under it
            new_lines, in_section, replaced = [], False, False
            for ln in lines:
                if ln.strip() == date_heading:
                    in_section = True
                    new_lines.append(ln)
                elif in_section and ln.startswith("## "):
                    if not replaced:
                        new_lines.append(new_line)
                        replaced = True
                    in_section = False
                    new_lines.append(ln)
                elif in_section and ln.startswith(f"- **{title}**") and not replaced:
                    new_lines.append(new_line)
                    replaced = True
                else:
                    new_lines.append(ln)
            if in_section and not replaced:
                new_lines.append(new_line)
            log_path.write_text("".join(new_lines))
        else:
            # New date: this log runs newest first, so it goes above the first
            # older day, which for today is the top of the file.
            log_path.write_text(
                _add_to_day(content, day.strftime("%Y-%m-%d"), new_line, newest_first=True)
            )

    def write_reading_log(
        self,
        day: date,
        title: str,
        percentage: float,
        page: int | None = None,
        total_pages: int | None = None,
        progress: str | None = None,
        prev_percentage: float | None = None,
        prev_day: date | None = None,
        device: str | None = None,
    ) -> None:
        date_str = day.strftime("%Y-%m-%d")
        log_path = self.vault_path / "Reading Log" / f"{date_str}.md"
        if not log_path.exists():
            log_path.parent.mkdir(parents=True, exist_ok=True)
            log_path.write_text(f"# Reading Log \u2014 {date_str}\n\n")

        loc = _parse_cfi(progress)

        if prev_percentage is not None and prev_day is not None and prev_day < day:
            body = f"{prev_percentage:.1f}% \u2192 {percentage:.1f}%"
        else:
            body = f"{percentage:.1f}%"
        if loc:
            body += f"  [{loc}]"
        if device:
            body += f"  \u00b7 {device}"
        new_line = f"- **{title}** \u2014 {body}\n"

        content = log_path.read_text()
        lines = content.splitlines(keepends=True)
        new_lines, replaced = [], False
        for ln in lines:
            if ln.startswith(f"- **{title}**"):
                new_lines.append(new_line)
                replaced = True
            else:
                new_lines.append(ln)
        if not replaced:
            new_lines.append(new_line)
        log_path.write_text("".join(new_lines))
        self._write_persistent_log(day, title, new_line)

    def update_book_timeline(
        self,
        title: str,
        author: str,
        day: date,
        percentage: float,
        page: int | None = None,
        total_pages: int | None = None,
        progress: str | None = None,
        first_today_pct: float | None = None,
        device: str | None = None,
        kind: str = "book",
    ) -> None:
        date_str = day.strftime("%Y-%m-%d")
        book_slug = _sanitize(title)
        book_path = self.vault_path / vault_root_for(kind) / f"{book_slug}.md"
        date_heading = f"## {date_str}"

        loc = _parse_cfi(progress)
        if first_today_pct is not None:
            body = f"{first_today_pct:.1f}% \u2192 {percentage:.1f}%"
        else:
            body = f"{percentage:.1f}%"
        if loc:
            body += f"  [{loc}]"
        if device:
            body += f"  \u00b7 {device}"
        new_line = f"- {body}\n"

        if not book_path.exists():
            book_path.parent.mkdir(parents=True, exist_ok=True)
            book_path.write_text(
                f'---\ntitle: "{title}"\nauthor: "{author or "Unknown"}"\n'
                f'status: "Reading"\nfirst_opened: {date_str}\n---\n'
            )

        content = book_path.read_text()
        if date_heading in content:
            # Replace existing progress line under today's heading
            lines = content.splitlines(keepends=True)
            new_lines, in_section, replaced = [], False, False
            for ln in lines:
                if ln.strip() == date_heading:
                    in_section = True
                    new_lines.append(ln)
                elif in_section and ln.startswith("## "):
                    if not replaced:
                        new_lines.append(new_line)
                        replaced = True
                    in_section = False
                    new_lines.append(ln)
                elif in_section and re.match(r'^- [\d]', ln) and not replaced:
                    new_lines.append(new_line)
                    replaced = True
                else:
                    new_lines.append(ln)
            if in_section and not replaced:
                new_lines.append(new_line)
            book_path.write_text("".join(new_lines))
        else:
            book_path.write_text(_add_to_day(content, date_str, new_line))
