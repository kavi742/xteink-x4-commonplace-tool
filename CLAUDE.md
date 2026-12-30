# Xteink X4 Commonplace Tool — Agent Notes

## Project

Homelab service (Python + Docker, Debian server) that:
- **Screenshot archiving**: when X4 enters File Transfer mode, downloads all BMP screenshots, converts to PNG, OCRs with Tesseract, writes to Obsidian vault
- **KOReader sync server**: receives reading progress from X4 via kosync protocol
- **Clipping sync**: serves CrossPoint's `/api/v1/clippings` extension so excerpts saved on the reader land in the DB and web UI
- **Page-count lookup**: on File Transfer, looks up each read book's page count (Open Library, with an epub word-count fallback) so reading percentages become page numbers
- **Physical books**: pages logged by hand from the web UI (ISBN barcode scan or title search to find the book), plus photographed passages that go through the screenshot pipeline
- **Sync status**: logged server-side (`docker compose logs`); see the note below on why it is no longer shown on the device

**Stack**: Python 3.12, FastAPI, aiohttp, Pillow, pytesseract, aiosqlite. Docker on Debian homelab. Obsidian vault synced via Syncthing.

---

## Architecture decisions

- **No mDNS** (removed `python-zeroconf`); simple HTTP polling of `crosspoint.local/api/status`
- **No pyyaml/jinja2**; config via env vars, status endpoint returns JSON
- **`network_mode: host`** in docker-compose — shares host's Tailscale interface and mDNS resolver
- **Books go into `Books/<title>.md`** under `## YYYY-MM-DD` date headings (not a separate `Commonplace/` tree); `Books/<title>/` folder holds attachment PNGs
- **DB is primary source of truth** — vault markdown is derived and rebuildable
- **JSON sidecars** — each PNG gets a `.json` sidecar (`Books/<book>/<date>-NN.json`) written before the DB insert, containing `device_path`, `content_hash`, `book_title`, `sync_date`, `ocr_text`, `archived_at`. Provides a DB-independent backup so the vault folder is fully self-contained.
- **Sync status is server-side only** — port 81's `START:name:size:path` protocol is the device's *file-upload* channel, not a status display: sending text through it saved a 0-byte junk file named after each message at the device root. `status_display.x4_status()` now just logs (`X4 status: <msg>`); `cleanup_device_junk()` deletes any leftover junk files during File Transfer.
- **Page counts** — `book_pages` table (title → total_pages, source) is populated during File Transfer by `book_pages.resolve_book_pages()`: Open Library `number_of_pages_median` first (sanitize the query — `-` is a Lucene NOT operator), epub word-count estimate (`pages.py`) as fallback. `pages.page_at(pct, total)` turns a KOReader percentage into a page number.
- **Stats merge copies of a book; `/api/reading-stats` does not** — `/api/reading-activity` keys each book by kind + canonical slug, so a re-keyed file, a second device or a paper copy continues from where the first copy stopped instead of counting its opening position as a day's reading. `/api/reading-stats` (the Reading Log header) still works per document hash. The two agreed on the live data when this was built, and will differ for the period in which a book changes hash.
- **Passage of the day needs no endpoint** — `/api/review?strategy=random&limit=1` is seeded with the server's date when no seed is given, so it returns the same passage all day.
- **Covers are drawn at 2:3 with `object-fit: cover`** — the library grid crops artwork to an even tile rather than keeping each cover's own proportions. A cover-less book gets a title tile; this replaces the earlier decision that the UI draws no placeholder.
- **Service port is 8090** (8081 was occupied on the homelab)
- **Multi-device kosync** — the sync server is device-agnostic: any KOReader client (the X4, or a Kindle running KOReader + [kindle.koplugin](https://github.com/kaikozlov/kindle.koplugin)) can point at it. Clients are tracked in the `devices` table (keyed on the `device_id` KOReader sends) and exposed at `/api/devices`. The reading log / vault lines only name the device once a book has been read on more than one.
- **Cross-device position sync is title-linked** — kosync only pairs devices whose `document` digest matches, and two devices holding different copies of a book never produce the same digest. `GET /syncs/progress/{doc}` therefore answers with the newest position across every hash whose alias resolves to the same `canonical_book_slug`. Mapping a hash to a title is what links two devices; `/api/aliases` marks those rows `linked`.
- **Unmodelled payload fields are kept** — `ProgressIn` is `extra="allow"`; unknown keys go to `progress_updates.extra` as JSON and the first occurrence of each new shape is logged. This is how to see what a firmware update added (uvicorn access logs have no bodies).
- **Clippings are a separate protocol from kosync** — `clippings.py` serves `GET/PUT /api/v1/clippings/{document}`, not extra fields on the progress payload. `revision` is a globally monotonic server-assigned counter that doubles as the pagination cursor; every write (including an update or a tombstone) takes a fresh revision so other devices notice it. Deletes are tombstones, never row removals, or the id would resurrect from the device on the next sync. Uploads are validated against the firmware's own decode limits (id 1–64 printable ASCII, text ≤ 4 KB, uint16/uint32 ranges) because an item the device cannot decode aborts its entire sync.
- **A physical book is stored as a device's reading** — `paper.py` writes `progress_updates` rows under the document id `paper:<slug>` (device `Paper` / `paper`), an alias with `resolved_by='paper'`, and the reader's own edition count in `book_pages` (`source='paper'`). The page is kept verbatim in `progress`, so correcting the page count rescales earlier entries. Three consequences: entries can be backdated, so anything meaning "newest" orders by `timestamp`, not `id`; `_linked_documents` leaves `paper:` ids out, so a paperback's position is never served to a device; and `/api/devices` hides the pseudo-device. Photographed pages are JPEGs in `synced_screenshots` (`device_path='photo:…'`, `<date>-photo-NN.jpg`), which is why the image endpoint picks its media type from the suffix.
- **The barcode scanner is web code, not a native plugin** — `BarcodeScanner.svelte` uses `getUserMedia` + the browser's `BarcodeDetector`. The APK loads the remote UI, so the only native part is the `CAMERA` permission in `AndroidManifest.xml` (Capacitor's WebView asks for it on demand). No fallback decoder is bundled: a browser without `BarcodeDetector` gets a message and the typed-ISBN path.
- **The page scanner is hooked at the WebView file chooser, not a Capacitor plugin** — `MainActivity` swaps in a `BridgeWebChromeClient` whose `onShowFileChooser` answers `<input type="file" accept="image/*" capture>` with ML Kit's document scanner (`play-services-mlkit-document-scanner`, full mode: crop, rotate, filters, clean-up; gallery import on; one page) and returns the JPEG to the page as the chosen file, falling back to Capacitor's camera capture if the scanner cannot start. This needs no JS bridge (confirmed absent: `window.Capacitor` is undefined in the server-loaded page, so a plugin could not have been called at all) and no Capacitor upgrade (the plugins that wrap the same scanner start at Capacitor 7; the app is on 6). The library requires API 23 despite its docs saying 21, so `minSdkVersion` is 23. A WebView opens no further file chooser until the last one is answered, so every exit path calls `onReceiveValue`. The scanner is a Google Play services module downloaded on demand: `onCreate` asks for it through `ModuleInstall` so it is there before the first tap, and a failed start logs under the `PageScanner` tag and shows a toast before falling back. That fallback (Capacitor's camera capture) only finds a camera app because the manifest declares `<queries>` for `IMAGE_CAPTURE`; without it Android 11+ hides camera apps and the button opened a photo picker.
- **Vault date sections are kept in date order** — `vault_writer._add_to_day` inserts a missing `## YYYY-MM-DD` section in order (newest first in `Reading Log.md`) instead of appending, because a backdated day appended last would collect everything written after it.
- **Instapaper articles are a distinct `kind` on `document_aliases`**, not a separate table: `content_kind.py` classifies them by the device path recorded when the alias is created (`/Instapaper` by default, overridable via `ARTICLE_PATH_PREFIXES`). Articles collapse into a single `articles` pseudo-book in the UI, are excluded from completed-book counts but still counted in pages read, and skip Open Library lookups. Full design in `ARTICLES.md`.
- **Unknown `/api/*` paths must 404 as JSON** — the SPA catch-all used to answer 200 `text/html` for any unmatched path, so CrossPoint's clipping probe parsed the HTML shell, failed, and reported an incompatible server instead of a missing endpoint. `_spa_fallback` now excludes `api/`.
- **Docker `--network host`** required so container inherits host's Tailscale and mDNS
- **X4 fonts have no emoji** — all status messages must use plain ASCII

---

## Vault structure

```
vault/
  Books/
    Pastoral.md          <- screenshots + KOReader progress, interleaved by date
    Pastoral/
      2026-07-04-01.png  <- PNG with OCR text in iTXt metadata
  Reading Log/
    YYYY-MM-DD.md        <- daily diary (Phase 7)
```

Daily note format:

```markdown
## 2026-07-04

![[Pastoral/2026-07-04-01.png]]
> [!quote]- OCR text
> Apple. Now, because Bigland did not get home...
```

---

## Key files

```
xteink_service/
  watcher.py               -- poll_for_device(), wait_for_offline()
  status_display.py        -- x4_status() (server-side log) + cleanup_device_junk()
  archiver.py              -- ScreenshotArchiver (run_sync + helpers)
  book_pages.py            -- Open Library / word-count page-count lookup + cache
  pages.py                 -- epub word-count -> page estimate, page_at()
  vault_writer.py          -- VaultWriter (write_screenshot, append_to_daily_note, etc.)
  state.py                 -- SyncState (dedup + document_aliases tables)
  content_kind.py          -- book vs article classification (Instapaper ingest)
  koreader_sync.py         -- FastAPI KOReader sync server
  clippings.py             -- /api/v1/clippings sync protocol + UI endpoints
  paper.py                 -- physical books: page log, ISBN/title lookup, photographed passages
  document_id.py           -- CrossPoint partial-MD5 hash algorithm (from firmware source)
  hash_books.py            -- browses device books, computes hashes for alias resolution
  cleanup_match_switch.py  -- post-match-method-switch clipping dedup + alias repair
  capture.py               -- single-shot test: download one screenshot + OCR
  sync_once.py             -- single sync cycle entry point
tests/
  test_watcher.py, test_status_display.py, test_archiver.py,
  test_vault_writer.py, test_state.py, test_koreader_sync.py, test_document_id.py,
  test_clippings.py, test_cleanup_match_switch.py, test_content_kind.py, test_paper.py
test_scripts/
  test-phase{1-5}.sh, test-koreader.sh, test-document-hash.sh, capture-screenshot.sh
```

---

## Phase status

| Phase | Status | Notes |
|-------|--------|-------|
| 1 — Foundation | done | Docker, vault init script, .gitignore |
| 2 — Device discovery | done | `poll_for_device()`, `wait_for_offline()`, 3 unit tests |
| 3 — Status display | done | `x4_status()` logs server-side. Port 81 turned out to be a file-upload channel (created junk files), so on-device status was removed; `cleanup_device_junk()` clears leftovers |
| 4 — Screenshot archiving | done | `_list_screenshots`, `_download_file`, `_bmp_to_png`, `_ocr_image`, `_embed_ocr_in_png`, `VaultWriter`, `run_sync()`. 25 screenshots archived in live e2e test |
| 5 — KOReader sync server | done | FastAPI, `POST/PUT/GET /syncs/progress`, auth stubs, `ProgressStore`, live test confirmed |
| 6a — Dedup state | done | `SyncState`, `synced_screenshots` + `document_aliases` tables, wired into `run_sync()` |
| 6b — Document aliases | done | `md5(filename)` is the sync hash **when the device is on Match Method = Filename**, which was true until 2026-09-27 and is the setting this deployment should run. `alias.py --scan` resolves those hashes from the file listing, no downloads. Binary-era hashes can only be resolved by metadata or by hand. Manual fallback: `alias.py <hash> "Title"` |
| 7 — Vault writer integration | done | KOReader progress wired into `write_reading_log` / `update_book_timeline`, interleaved under the same `## YYYY-MM-DD` headings as screenshots |
| 8 — Observability | done | ntfy.sh notifications + FastAPI `/status` endpoint |
| 9 — Full data store + web UI | done | CRUD API + SvelteKit web UI at site root `/`; images served from the vault via `vault_png_path` (no DB blobs); OCR corrections, user notes, highlights, TBR, alias management |
| 9b — Reading calendar + pages | done | Per-book reading calendar/heatmap; page counts (Open Library + epub estimate) surfaced as page numbers in the reading log, per-book stats (`/api/books/{slug}/reading-stats`), and calendar tooltips |
| 10 — Integration | done | `main.py` + `__main__.py` run the watcher loop and KOReader server together; `python -m xteink_service` works |
| 11 — Clipping sync | done | `clippings.py` serves `/api/v1/clippings/{doc}` (sync_version 2); `clippings` table in state.db; `/clippings` page plus Screenshots/Highlights/Clippings tabs on each book page |
| 12 — Instapaper articles | done | `content_kind.py` classifies by device path prefix; `kind` column on `document_aliases`, `vault_root` on `synced_screenshots`; articles collapse into one "Articles" pseudo-book, excluded from completed-book counts, included in pages read; `/articles` page with per-article sections. See `ARTICLES.md` |
| 13 — Match method cleanup | tooling ready | `cleanup_match_switch.py` de-duplicates clippings and repairs error aliases after switching the device back to Filename. Not yet run: the switch has not been made |
| 14 — Physical books | done | `paper.py` + `/log/new`: log a page (backdatable), find the book by scanned/typed ISBN or title, photograph a passage, TBR hand-off (queued → reading → done). Checked in an Android 15 emulator (Play services 26.49): the barcode scanner opens the camera after the permission prompt, and Take photo runs the document scanner through auto-capture, corner crop and review, handing the page a readable JPEG. Not checked on real hardware: decoding a printed barcode and OCR quality on a photographed page |
| 15 — Library, stats and passages screens | done | Library opens on a Continue reading row, then shelves (All / Reading / Finished), sort and a grid/list toggle (`lib/books.ts`); the grid is even 2:3 tiles with a title tile for cover-less books. `/stats` (`/api/reading-activity`: per-day reading across all books, streaks, totals, most-read books). Passage of the day on `/highlights`. Book page puts content first with stats + calendar in a side pane (folded on narrow windows). Navigation counts (`/api/nav-counts`). Quote text capped at about 70 characters a line (`--measure`) |

---

## Known constraints

- **"Send Metadata" exists on BOTH devices now** (was not true of older CrossPoint firmware). CrossPoint: Settings > System > KOReader Sync > Send Metadata (`koSendMetadata`, default off). KOReader: Menu > Tools > Progress sync > Send document metadata (default off). Both then add `metadata: {filename, title, authors}` to the kosync PUT — confirmed in `crosspoint-reader/lib/KOReaderSync/KOReaderSyncClient.cpp::updateProgress`. Turning it on is what removes hash-matching entirely; our server writes the title into `document_aliases` as `resolved_by='metadata'`.
- **CrossPoint's rich `position` object is gated on the Server Type setting, not the hostname.** Older firmware keyed it to `sync.crosspointreader.com`; `KOReaderCredentialStore.h` now exposes `supportsRichProgress()` (`serverType != KOSYNC`) and `supportsExtendedMetadata()` (`serverType == OTHER`). Setting **Server Type = Other** on the device therefore sends us `position {pctQ, spine, page, pages, para, xpath}` plus `isbn`/`asin`/`series`/`series_index` in `metadata` — all captured by `progress_updates.extra` today. Note the device drops the whole `position` object if its xpath exceeds 120 bytes.
- **No whole-book page number is ever synced.** The rich `position` carries `page`/`pages` but both are *within the current spine item* and are labelled layout-dependent hints in `KOReaderSyncClient.h` — they come from that device's pagination at its own font size, so two readers disagree. Clipping `start_page`/`end_page`/`pages` have the same per-chapter, per-layout meaning. `book_pages.py` inference stays necessary; `pctQ` (0..1,000,000) only makes the percentage side more precise.
- **Clipping sync is gated on Sync Clippings alone** (Settings > KOReader Sync > Sync Clippings, `syncClippings`, default off). Server Type is NOT part of it: `src/clippings/ClippingSync.cpp` never references `KOReaderServerType`, and `supportsRichProgress()` / `supportsExtendedMetadata()` in `lib/KOReaderSync/KOReaderCredentialStore.h` gate rich progress and extended metadata only. Beyond that setting, `clippingSync::run()` needs stored credentials, an `"epub"` book type, and a heap floor (40 KB free, 20 KB largest block). The device probes `GET /api/v1/clippings/{doc}?cursor=0&limit=1&format=reader` and aborts unless the JSON carries `sync_version: 2`. It then PUTs tombstones first, one pending clipping per request (expecting `accepted: 1`), and finally paginates everything back down. Its pagination validation is strict: at most `limit` items, a cursor that never moves backwards, a cursor that strictly advances whenever items are returned, and no `more: true` on an empty page.
- **CrossPoint Smart Sync queries two digests.** `performSync()` fetches the primary match method's hash and the alternate one (FILENAME md5 vs BINARY partial-MD5), so a book can resolve under either.
- **The X4 ran on Match Method = Filename until roughly 2026-09-27 and has been on Binary since** (measured against the live database 2026-11-08). Everything before that date is keyed by `md5(basename)`; everything after is not. The split is already visible in the data: Life of Pi and Son of Nobody each exist under two different hashes, because Binary re-keys whenever the sampled file bytes change. All 24 clippings, across 3 documents, sit on Binary hashes. Filename is the correct setting for this deployment: `alias.py --scan` can only ever resolve `md5(filename)` hashes, the binary partial-MD5 in `document_id.py` is confined to the opt-in `alias.py --auto` CLI and sits on no live request path, and Filename is mandatory for Instapaper articles, whose EPUBs are regenerated with a fresh `dcterms:modified` on every download. Switching back: progress survives, because Smart Sync queries both digests and the server links hashes by canonical slug. Clippings do not, because clipping sync sends only the primary hash with no alternate-hash fallback, so the device re-uploads its whole local store under the new hash and the old rows linger as duplicates. `xteink_service/cleanup_match_switch.py` removes the superseded copies. See `ARTICLES.md` for the full migration runbook.
- **Binary document hashes are opaque** — the partial-MD5 algorithm is confirmed from firmware source: 12 offsets `[0, 1024, 4096, 16384, ...]`, 1024 bytes each. Existing books have Calibre-modified files so hashes don't match current on-disk files. Send Metadata is the way around this; manual mapping at `/aliases` is the fallback.
- **KOReader sync `document` field is `md5(filename)`** — NOT the partial content hash. `alias.py --scan` resolves all unresolved hashes instantly from the device file listing alone (no downloads). Confirmed 2026-07-04.
- **Only the X4 can be auto-resolved by scanning** — alias resolution scans the X4's `/api/files` listing, which no other device offers. A Kindle running KOReader syncs normally (same kosync protocol, `device` = e.g. `KindleVoyage`). Scanning is now the *fallback*: with Send Metadata on, either device names its own book. A hand-set alias always wins (`set_title` is INSERT OR IGNORE). `_SCANNABLE_DEVICE_IDS` in `koreader_sync.py` decides which hint the UI and logs show.
- **`auto`-resolved alias rows are not evidence of which match method a device uses.** `_scan_resolve` only ever computes `md5(filename)` and matches it against unresolved hashes, so an `auto` row is a filename hash by construction and could never have resolved a Binary hash. To determine the live match method, measure per device over documents that actually carry progress in `progress_updates`.
- **CrossPoint hardcodes its kosync identity.** `KOReaderSyncClient.cpp` compiles in `device: "CrossPoint"` / `device_id: "crosspoint-reader"` — there is no device-name setting, so a second CrossPoint reader is indistinguishable from the X4 and its pushes clobber the X4's position (last write wins). Workaround: the firmware sends two user-configurable headers on every kosync request (Settings > KOReader Sync > Custom Header 1/2). Set `X-Device-Name: <name>` on the secondary reader; `_device_override()` in `koreader_sync.py` turns it into a distinct `device` / `device_id` (slugified, or `X-Device-Id` if given). Devices with no header keep the identity from the payload.
- **Calibre Wireless mode** (`/api/files`, `/download`, WebSocket port 81) is separate from KOReader sync (port 8090). They are independent features. Port 81's `START:name:size:path` is a file-**upload** channel (not a status display), so the service no longer sends status to it.
- `crosspoint.local` mDNS does not resolve inside Docker without `network_mode: host`. Use `DEVICE_HOST=<static IP>` or `extra_hosts` as fallback.
- FAT filesystem timestamps on the device may not be reliable — use current time as fallback for grouping screenshots by day.

---

## Testing the Android app in an emulator

The server has no display; the emulator runs headless and is driven with `adb`.
The SDK is in `~/Android/Sdk`, AVDs in `~/.android/avd`, and `/dev/kvm` needs the
`kvm` group (`sg kvm -c '...'` in a shell that predates the group change).

```bash
S=~/Android/Sdk
sg kvm -c "ANDROID_SDK_ROOT=$S ANDROID_AVD_HOME=$HOME/.android/avd nice -n 10 \
  $S/emulator/emulator -avd xteink35 -no-window -no-audio -no-boot-anim \
  -gpu swiftshader_indirect -no-snapshot -cores 2 -memory 2048 \
  -camera-back virtualscene -no-metrics"
$S/platform-tools/adb install -r app-debug.apk       # a Jenkins build artifact
$S/platform-tools/adb exec-out screencap -p > shot.png
$S/platform-tools/adb shell input tap X Y
```

- The AVD is `xteink35` (Android 15, Play Store image). An Android 14 image is too
  old: it ships Play services 23.18, where the document scanner reports "Feature
  not available". The Android 15 image ships 24.23 and updated itself to 26.49
  minutes after its first boot, restarting Play services and closing an open
  scanner as it did.
- Play services is fragile in the first minute after a boot (it segfaulted on its
  own there, taking the scanner down with it). A scan that closes by itself in
  that window is the emulator; wait and tap again before suspecting the app.
- It takes about 3 GB of RAM on a host that has little to spare: stop it when done,
  and do not run Gradle or the frontend tests alongside it.
- Debug builds allow WebView remote debugging:
  `adb forward tcp:9333 localabstract:webview_devtools_remote_$(adb shell pidof com.xteink.commonplace)`
  then the DevTools protocol at `http://127.0.0.1:9333/json`.
- A Jenkins-built APK points at the production server, so anything saved in the
  emulator is saved for real.

## Running tests

```bash
uv run pytest
```

## Running a one-shot sync (against a live device)

```bash
uv run python -m xteink_service.sync_once <host> <vault_path>
```

## Capturing a single screenshot for testing

```bash
uv run python -m xteink_service.capture <host>
```
