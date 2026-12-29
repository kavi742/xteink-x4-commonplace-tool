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
