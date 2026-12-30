/**
 * Tests for how the library orders and shelves books.
 *
 * A book can be touched two ways that arrive in different shapes: reading
 * progress as epoch seconds, a screenshot sync as a SQLite UTC timestamp.
 */
import { describe, it, expect } from 'vitest';
import { agoLabel, continueReading, onShelf, recentBooks, sortBooks } from '$lib/books';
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

describe('shelves', () => {
	const books = [
		book('Halfway', { percentage_display: 50 }),
		book('Just opened', { percentage_display: 0 }),
		book('Read to the end matter', { percentage_display: 95 }),
		book('Screenshots only'),
		book('Articles', { kind: 'articles', percentage_display: null }),
	];

	it('calls a book finished from 95%, where the backend does', () => {
		expect(onShelf(books, 'finished').map((b) => b.book_title)).toEqual(['Read to the end matter']);
		expect(onShelf(books, 'reading').map((b) => b.book_title)).toEqual(['Halfway', 'Just opened']);
	});

	it('keeps books with no synced progress and the articles collection on All only', () => {
		expect(onShelf(books, 'all')).toHaveLength(5);
	});

	it('sorts by progress with unread books last', () => {
		expect(sortBooks(books, 'progress').map((b) => b.book_title)).toEqual([
			'Read to the end matter', 'Halfway', 'Just opened', 'Articles', 'Screenshots only',
		]);
	});
});

describe('continueReading', () => {
	const now = Date.UTC(2026, 11, 29, 12);
	const daysAgo = (n: number) => now / 1000 - n * 86400;

	it('offers unfinished books read in the last month, most recent first', () => {
		const books = [
			book('Last week', { percentage_display: 40, last_read_at: daysAgo(6) }),
			book('Yesterday', { percentage_display: 12, last_read_at: daysAgo(1) }),
			book('Finished yesterday', { percentage_display: 100, last_read_at: daysAgo(1) }),
			book('Abandoned in August', { percentage_display: 17.1, last_read_at: daysAgo(147) }),
			book('Screenshots only', { last_synced: '2026-12-28 22:22:13' }),
		];

		expect(continueReading(books, now).map((b) => b.book_title)).toEqual(['Yesterday', 'Last week']);
	});

	it('describes how long ago a book was read', () => {
		expect(agoLabel(daysAgo(0), now)).toBe('today');
		expect(agoLabel(daysAgo(1), now)).toBe('yesterday');
		expect(agoLabel(daysAgo(6), now)).toBe('6 days ago');
		expect(agoLabel(daysAgo(21), now)).toBe('3 weeks ago');
	});
});
