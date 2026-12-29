/**
 * Tests for the sidebar's recent-books ordering.
 *
 * A book can be touched two ways that arrive in different shapes: reading
 * progress as epoch seconds, a screenshot sync as a SQLite UTC timestamp.
 */
import { describe, it, expect } from 'vitest';
import { recentBooks } from '$lib/books';
import type { Book } from '$lib/api';

function book(title: string, over: Partial<Book> = {}): Book {
	return {
		book_title: title,
		slug: title.toLowerCase(),
		kind: 'book',
		cover_url: null,
		cover_source: null,
		screenshot_count: 0,
		last_synced: null,
		last_date: null,
		percentage_display: null,
		last_read_at: null,
		...over,
	};
}

describe('recentBooks', () => {
	it('orders by whichever of reading or syncing happened last', () => {
		const books = [
			book('Read in November', { last_read_at: Date.UTC(2026, 10, 1) / 1000 }),
			book('Synced in December', { last_synced: '2026-12-28 22:22:13' }),
			book('Read at Christmas, synced in July', {
				last_read_at: Date.UTC(2026, 11, 25) / 1000,
				last_synced: '2026-07-04 10:00:00',
			}),
		];

		expect(recentBooks(books, 3).map((b) => b.book_title)).toEqual([
			'Synced in December',
			'Read at Christmas, synced in July',
			'Read in November',
		]);
	});

	it('keeps to the limit and puts untouched books last, by title', () => {
		const books = [
			book('Zebra'),
			book('apple'),
			book('Active', { last_read_at: 1_800_000_000 }),
		];

		expect(recentBooks(books, 2).map((b) => b.book_title)).toEqual(['Active', 'apple']);
		expect(books.map((b) => b.book_title)).toEqual(['Zebra', 'apple', 'Active']);
	});
});
