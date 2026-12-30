import type { Book } from '$lib/api';

/** `last_synced` is SQLite's `YYYY-MM-DD HH:MM:SS` in UTC; `last_read_at` is epoch seconds. */
function toEpoch(timestamp: string | null): number {
	if (!timestamp) return 0;
	const iso = timestamp.includes('T') ? timestamp : timestamp.replace(' ', 'T') + 'Z';
	const ms = Date.parse(iso);
	return Number.isNaN(ms) ? 0 : ms / 1000;
}

/** When a book was last touched: read on a device or had a screenshot archived. */
export function lastActivity(book: Book): number {
	return Math.max(book.last_read_at ?? 0, toEpoch(book.last_synced));
}

/** The `limit` most recently active books, newest first; ties fall back to title. */
export function recentBooks(books: Book[], limit: number): Book[] {
	return [...books]
		.sort(
			(a, b) =>
				lastActivity(b) - lastActivity(a) ||
				a.book_title.localeCompare(b.book_title, undefined, { sensitivity: 'base' }),
		)
		.slice(0, limit);
}

/** The backend calls a book finished at 95% (`FINISHED` in api.py): end matter is rarely paged through. */
export const FINISHED_PCT = 95;

export type Shelf = 'all' | 'reading' | 'finished';
export type BookSort = 'recent' | 'title' | 'progress';

/** Which shelf a book sits on. Null for the articles collection and for books with no synced progress. */
export function shelfOf(book: Book): Exclude<Shelf, 'all'> | null {
	if (book.kind !== 'book' || book.percentage_display === null) return null;
	return book.percentage_display >= FINISHED_PCT ? 'finished' : 'reading';
}

export function onShelf(books: Book[], shelf: Shelf): Book[] {
	return shelf === 'all' ? books : books.filter((b) => shelfOf(b) === shelf);
}

function byTitle(a: Book, b: Book): number {
	return a.book_title.localeCompare(b.book_title, undefined, { sensitivity: 'base' });
}

export function sortBooks(books: Book[], sort: BookSort): Book[] {
	const sorted = [...books];
	if (sort === 'title') return sorted.sort(byTitle);
	if (sort === 'progress') {
		// Books with no progress go last, not first: -1 keeps them below 0%.
		return sorted.sort(
			(a, b) => (b.percentage_display ?? -1) - (a.percentage_display ?? -1) || byTitle(a, b),
		);
	}
	return sorted.sort((a, b) => lastActivity(b) - lastActivity(a) || byTitle(a, b));
}

/** A book left alone for longer than this is no longer "being read". */
export const CONTINUE_WITHIN_DAYS = 30;

/** Unfinished books read recently, most recent first: what to pick up next. */
export function continueReading(books: Book[], now: number, limit = 5): Book[] {
	const cutoff = now / 1000 - CONTINUE_WITHIN_DAYS * 86400;
	return books
		.filter((b) => shelfOf(b) === 'reading' && (b.last_read_at ?? 0) >= cutoff)
		.sort((a, b) => (b.last_read_at ?? 0) - (a.last_read_at ?? 0) || byTitle(a, b))
		.slice(0, limit);
}

/** "today", "yesterday", "5 days ago", "3 weeks ago", then the date itself. */
export function agoLabel(epochSeconds: number, now: number): string {
	const then = new Date(epochSeconds * 1000);
	const start = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
	const days = Math.round((start(new Date(now)) - start(then)) / 86400000);
	if (days <= 0) return 'today';
	if (days === 1) return 'yesterday';
	if (days < 14) return `${days} days ago`;
	if (days < 60) return `${Math.floor(days / 7)} weeks ago`;
	return then.toLocaleDateString();
}
