/**
 * Tests for the cover editor dialog.
 *
 * A cover change is only real once the book list has been reloaded, so every
 * successful action must invalidate before it closes; a refused one must stay
 * open and say why, because the reason comes from the server.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, cleanup, fireEvent, waitFor } from '@testing-library/svelte';
import { invalidateAll } from '$app/navigation';
import CoverEditor from './CoverEditor.svelte';
import { api } from '$lib/api';
import type { CoverCandidate, CoverState } from '$lib/api';

vi.mock('$app/navigation', () => ({ invalidateAll: vi.fn(async () => {}) }));

const pi: CoverCandidate = {
	cover_id: 11,
	title: 'Life of Pi',
	author: 'Yann Martel',
	year: 2001,
	work: 'OL2827199W',
	editions: 115,
	preview_url: '/api/covers/preview/11',
};

const changed: CoverState = {
	slug: 'life-of-pi',
	cover_url: '/api/books/life-of-pi/cover?v=new',
	source: 'manual',
};

function open(over: Record<string, unknown> = {}) {
	const onclose = vi.fn();
	render(CoverEditor, {
		props: {
			slug: 'life-of-pi',
			title: 'Life-of-Pi',
			coverUrl: '/api/books/life-of-pi/cover?v=old',
			source: 'openlibrary',
			onclose,
			...over,
		},
	});
	return onclose;
}

beforeEach(() => {
	vi.restoreAllMocks();
	vi.mocked(invalidateAll).mockClear();
});
afterEach(() => {
	cleanup();
	vi.restoreAllMocks();
});

describe('CoverEditor', () => {
	it('searches for the book on open and applies the cover that is picked', async () => {
		const search = vi.spyOn(api.covers, 'search').mockResolvedValue([pi]);
		const setCover = vi.spyOn(api.books, 'setCover').mockResolvedValue(changed);
		const onclose = open();

		const option = await screen.findByRole('button', { name: /use cover: life of pi/i });
		// The folder-style title is searched as words, not as hyphenated tokens.
		expect(search).toHaveBeenCalledWith('Life of Pi');

		await fireEvent.click(option);

		await waitFor(() => expect(onclose).toHaveBeenCalled());
		expect(setCover).toHaveBeenCalledWith('life-of-pi', { cover_id: 11 });
		expect(invalidateAll).toHaveBeenCalled();
	});

	it('browses the editions of a result and can go back', async () => {
		vi.spyOn(api.covers, 'search').mockResolvedValue([pi]);
		const editions = vi.spyOn(api.covers, 'editions').mockResolvedValue([
			{ cover_id: 21, title: "L'histoire de Pi", publisher: 'XYZ', year: '2003', preview_url: '/api/covers/preview/21' },
		]);
		open();

		await fireEvent.click(await screen.findByRole('button', { name: '115 editions' }));

		expect(editions).toHaveBeenCalledWith('OL2827199W');
		expect(await screen.findByRole('button', { name: /use cover: l'histoire de pi/i })).toBeInTheDocument();
		expect(screen.queryByRole('button', { name: /use cover: life of pi/i })).toBeNull();

		await fireEvent.click(screen.getByRole('button', { name: /all results/i }));
		expect(screen.getByRole('button', { name: /use cover: life of pi/i })).toBeInTheDocument();
	});

	it('removes the cover and closes', async () => {
		vi.spyOn(api.covers, 'search').mockResolvedValue([]);
		const removeCover = vi
			.spyOn(api.books, 'removeCover')
			.mockResolvedValue({ ...changed, cover_url: null });
		const onclose = open();

		await fireEvent.click(screen.getByRole('button', { name: 'Remove cover' }));

		await waitFor(() => expect(onclose).toHaveBeenCalled());
		expect(removeCover).toHaveBeenCalledWith('life-of-pi');
		expect(invalidateAll).toHaveBeenCalled();
	});

	it('offers a reset only for a hand-made choice, and no removal without a cover', async () => {
		vi.spyOn(api.covers, 'search').mockResolvedValue([]);
		open();
		expect(screen.queryByRole('button', { name: 'Reset to automatic' })).toBeNull();
		cleanup();

		const resetCover = vi.spyOn(api.books, 'resetCover').mockResolvedValue(changed);
		const onclose = open({ coverUrl: null, source: 'manual' });
		expect(screen.queryByRole('button', { name: 'Remove cover' })).toBeNull();

		await fireEvent.click(screen.getByRole('button', { name: 'Reset to automatic' }));

		await waitFor(() => expect(onclose).toHaveBeenCalled());
		expect(resetCover).toHaveBeenCalledWith('life-of-pi');
	});

	it("stays open and shows the server's reason when a cover is refused", async () => {
		vi.spyOn(api.covers, 'search').mockResolvedValue([]);
		vi.spyOn(api.books, 'setCover').mockRejectedValue(
			new Error('that URL redirects; paste the direct image link'),
		);
		const onclose = open();

		await fireEvent.input(screen.getByLabelText('Direct image URL'), {
			target: { value: 'https://example.com/c.jpg' },
		});
		await fireEvent.click(screen.getByRole('button', { name: 'Use URL' }));

		expect(await screen.findByRole('alert')).toHaveTextContent('that URL redirects');
		expect(onclose).not.toHaveBeenCalled();
		expect(invalidateAll).not.toHaveBeenCalled();
	});

	it('drops a candidate whose thumbnail cannot be loaded', async () => {
		vi.spyOn(api.covers, 'search').mockResolvedValue([pi]);
		const { container } = render(CoverEditor, {
			props: { slug: 'life-of-pi', title: 'Life of Pi', coverUrl: null, source: null, onclose: vi.fn() },
		});

		await screen.findByRole('button', { name: /use cover: life of pi/i });
		await fireEvent.error(container.querySelector('.cover-option img')!);

		expect(screen.queryByRole('button', { name: /use cover: life of pi/i })).toBeNull();
	});
});
