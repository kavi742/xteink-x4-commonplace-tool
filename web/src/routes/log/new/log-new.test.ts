/**
 * Tests for the "Log a paper book" page.
 *
 * The form decides what the server is told: which book, which page, and
 * whether the entry starts from a to-be-read row. A wrong payload here is a
 * wrong reading history, so each path is checked against the API call it makes.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, cleanup, fireEvent, waitFor } from '@testing-library/svelte';
import { invalidateAll } from '$app/navigation';
import LogNewPage from './+page.svelte';
import { api } from '$lib/api';
import type { PaperEntry, PaperLogResult, PhotoResult, TbrBook } from '$lib/api';

vi.mock('$app/navigation', () => ({ invalidateAll: vi.fn(async () => {}) }));

const middlemarch: PaperEntry = {
	id: 7,
	document: 'paper:middlemarch',
	title: 'Middlemarch',
	author: 'George Eliot',
	slug: 'middlemarch',
	page: 215,
	total_pages: 880,
	percentage_display: 24.4,
	at: '2026-12-28T17:00:00+00:00',
	finished: false,
};

const queued: TbrBook = {
	id: 3,
	title: 'Stoner',
	author: 'John Williams',
	source_url: '',
	notes: '',
	status: 'queued',
	sort_order: 0,
	added_at: '2026-12-01 10:00:00',
};

function logged(over: Partial<PaperLogResult> = {}): PaperLogResult {
	return {
		id: 8,
		document: 'paper:middlemarch',
		title: 'Middlemarch',
		slug: 'middlemarch',
		page: 240,
		total_pages: 880,
		percentage_display: 27.3,
		at: '2026-12-29T20:00:00+00:00',
		finished: false,
		first_entry: false,
		tbr: null,
		...over,
	};
}

function open(over: Record<string, unknown> = {}) {
	return render(LogNewPage, {
		props: {
			data: {
				books: [],
				paperBooks: [middlemarch],
				entries: [middlemarch],
				tbr: [queued],
				preset: { tbrId: null, book: null },
				...over,
			},
		} as never,
	});
}

const type = (label: string, value: string) =>
	fireEvent.input(screen.getByLabelText(label), { target: { value } });

beforeEach(() => {
	vi.restoreAllMocks();
	vi.mocked(invalidateAll).mockClear();
});
afterEach(() => {
	cleanup();
	vi.restoreAllMocks();
});

describe('/log/new', () => {
	it('logs the next page of a book already being read on paper', async () => {
		const log = vi.spyOn(api.paper, 'log').mockResolvedValue(logged());
		open();

		expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled();
		await fireEvent.click(screen.getByRole('button', { name: /Middlemarch · p\.215/ }));
		await type('Page you are on', '240');
		await fireEvent.click(screen.getByRole('button', { name: 'Save' }));

		expect(await screen.findByRole('status')).toHaveTextContent('p.240 of 880');
		// No date: an entry for today is stamped by the server, with the time.
		expect(log).toHaveBeenCalledWith({
			title: 'Middlemarch', page: 240, author: 'George Eliot', total_pages: 880,
			date: undefined, tbr_id: undefined, cover_id: undefined,
		});
		expect(invalidateAll).toHaveBeenCalled();
	});

	it('starts a to-be-read book and sends its row along', async () => {
		const log = vi.spyOn(api.paper, 'log').mockResolvedValue(
			logged({ title: 'Stoner', page: 12, total_pages: 288, tbr: { id: 3, title: 'Stoner', status: 'reading', previous: 'queued', changed: true } }),
		);
		open({ preset: { tbrId: 3, book: null } });

		await waitFor(() => expect(screen.getByLabelText('Title')).toHaveValue('Stoner'));
		await type('Page you are on', '12');
		await type('Pages in your edition', '288');
		await type('Date', '2026-12-20');
		await fireEvent.click(screen.getByRole('button', { name: 'Save' }));

		expect(await screen.findByText(/Marked as reading on your TBR list/)).toBeInTheDocument();
		expect(log).toHaveBeenCalledWith(expect.objectContaining({
			title: 'Stoner', page: 12, total_pages: 288, tbr_id: 3, date: '2026-12-20',
		}));
	});

	it('fills the form from an ISBN, with that edition\u2019s pages and cover', async () => {
		const lookup = vi.spyOn(api.paper, 'lookupIsbn').mockResolvedValue([
			{ title: 'Dune', author: 'Frank Herbert', year: 1990, total_pages: 535, isbn: '9780441172719', cover_id: 11481354 },
		]);
		const log = vi.spyOn(api.paper, 'log').mockResolvedValue(logged({ title: 'Dune', page: 30, total_pages: 535 }));
		open();

		await type('Find a book by title or ISBN', '978-0-441-17271-9');
		await fireEvent.click(screen.getByRole('button', { name: 'Find' }));

		await waitFor(() => expect(screen.getByLabelText('Title')).toHaveValue('Dune'));
		expect(lookup).toHaveBeenCalledWith('9780441172719');
		expect(screen.getByLabelText('Pages in your edition')).toHaveValue('535');

		await type('Page you are on', '30');
		await fireEvent.click(screen.getByRole('button', { name: 'Save' }));
		await waitFor(() => expect(log).toHaveBeenCalledWith(
			expect.objectContaining({ title: 'Dune', total_pages: 535, cover_id: 11481354 }),
		));
	});

	it('offers the matches of a title search to choose from', async () => {
		const search = vi.spyOn(api.paper, 'search').mockResolvedValue([
			{ title: 'Stoner', author: 'John Williams', year: 1965, total_pages: 288, isbn: null, cover_id: 1 },
			{ title: 'Stoner Road', author: 'Someone Else', year: 2001, total_pages: null, isbn: null, cover_id: null },
		]);
		open();

		await type('Find a book by title or ISBN', 'stoner');
		await fireEvent.click(screen.getByRole('button', { name: 'Find' }));
		await fireEvent.click(await screen.findByRole('button', { name: /Stoner Road/ }));

		expect(search).toHaveBeenCalledWith('stoner');
		expect(screen.getByLabelText('Title')).toHaveValue('Stoner Road');
		expect(screen.getByLabelText('Pages in your edition')).toHaveValue('');
	});

	it('saves a photographed passage without a page', async () => {
		const log = vi.spyOn(api.paper, 'log');
		const upload = vi.spyOn(api.paper, 'uploadPhoto').mockResolvedValue({
			id: 190, book_title: 'Middlemarch', ocr_text: 'Who that cares much to know the history of man',
			duplicate: false,
		} as PhotoResult);
		open();

		await fireEvent.click(screen.getByRole('button', { name: /Middlemarch · p\.215/ }));
		const file = new File(['jpeg'], 'page.jpg', { type: 'image/jpeg' });
		await fireEvent.change(screen.getByLabelText('Choose image'), { target: { files: [file] } });
		await fireEvent.click(screen.getByRole('button', { name: 'Save' }));

		expect(await screen.findByText(/Who that cares much/)).toBeInTheDocument();
		expect(upload).toHaveBeenCalledWith('Middlemarch', file, undefined);
		expect(log).not.toHaveBeenCalled();
	});

	it("shows the server's reason and keeps the form when a page is refused", async () => {
		vi.spyOn(api.paper, 'log').mockRejectedValue(new Error('page 2150 is not between 1 and 880'));
		open();

		await fireEvent.click(screen.getByRole('button', { name: /Middlemarch · p\.215/ }));
		await type('Page you are on', '2150');
		await fireEvent.click(screen.getByRole('button', { name: 'Save' }));

		expect(await screen.findByRole('alert')).toHaveTextContent('not between 1 and 880');
		expect(screen.getByLabelText('Page you are on')).toHaveValue('2150');
		expect(screen.queryByRole('status')).toBeNull();
	});

	it('undoes the entry it just made, and the TBR move that came with it', async () => {
		vi.spyOn(api.paper, 'log').mockResolvedValue(
			logged({ tbr: { id: 5, title: 'Middlemarch', status: 'done', previous: 'reading', changed: true } }),
		);
		const remove = vi.spyOn(api.paper, 'removeEntry').mockResolvedValue({ deleted: 8 });
		const tbrUpdate = vi.spyOn(api.tbr, 'update').mockResolvedValue({ updated: 5 });
		open();

		await fireEvent.click(screen.getByRole('button', { name: /Middlemarch · p\.215/ }));
		await type('Page you are on', '240');
		await fireEvent.click(screen.getByRole('button', { name: 'Save' }));
		await fireEvent.click(await screen.findByRole('button', { name: 'Undo entry' }));

		await waitFor(() => expect(remove).toHaveBeenCalledWith(8));
		await waitFor(() => expect(screen.queryByRole('status')).toBeNull());
		expect(tbrUpdate).toHaveBeenCalledWith(5, { status: 'reading' });
		// The page comes back so a typo can be corrected rather than retyped.
		expect(screen.getByLabelText('Page you are on')).toHaveValue('240');
	});
});
