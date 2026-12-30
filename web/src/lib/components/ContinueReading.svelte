<script lang="ts">
	import type { Book } from '$lib/api';
	import { agoLabel } from '$lib/books';

	let { books, now }: { books: Book[]; now: number } = $props();

	// Keyed by URL so one unreachable cover does not blank the others.
	let broken = $state<Record<string, true>>({});
</script>

{#if books.length > 0}
	<section class="continue" aria-label="Continue reading">
		<p class="section-label">Continue reading</p>
		<div class="continue-row">
			{#each books as book (book.slug)}
				{@const cover = book.cover_url && !broken[book.cover_url] ? book.cover_url : null}
				<a class="continue-card" href="/books/{encodeURIComponent(book.book_title)}">
					{#if cover}
						<img src={cover} alt="" loading="lazy" decoding="async" onerror={() => (broken[cover] = true)} />
					{/if}
					<div class="continue-body">
						<div class="continue-title">{book.book_title}</div>
						<div class="continue-bar" role="progressbar" aria-label="Progress" aria-valuemin="0" aria-valuemax="100" aria-valuenow={book.percentage_display}>
							<span style="width:{book.percentage_display}%"></span>
						</div>
						<div class="continue-meta">
							{book.percentage_display}%{book.last_read_at ? ` · ${agoLabel(book.last_read_at, now)}` : ''}
						</div>
					</div>
				</a>
			{/each}
		</div>
	</section>
{/if}

<style>
	.continue { margin-bottom: 1.75rem; }
	.continue-row { display: grid; grid-template-columns: repeat(auto-fill, minmax(15rem, 1fr)); gap: var(--gap); }
	.continue-card {
		display: flex;
		align-items: stretch;
		min-height: 5.25rem;
		border: 1px solid var(--border);
		border-radius: var(--radius);
		background: var(--bg-card);
		color: var(--text);
		overflow: hidden;
	}
	.continue-card:hover { border-color: var(--text-muted); color: var(--text); }
	.continue-card img { flex: 0 0 3.5rem; width: 3.5rem; object-fit: cover; }
	.continue-body { flex: 1; min-width: 0; display: flex; flex-direction: column; justify-content: center; padding: .55rem .75rem; }
	.continue-title {
		font-size: 14px;
		font-weight: 600;
		line-height: 1.3;
		display: -webkit-box;
		-webkit-line-clamp: 2;
		line-clamp: 2;
		-webkit-box-orient: vertical;
		overflow: hidden;
		overflow-wrap: anywhere;
	}
	.continue-bar { height: 4px; margin: .45rem 0 .3rem; border-radius: 2px; background: var(--border); overflow: hidden; }
	.continue-bar span { display: block; height: 100%; background: var(--link); }
	.continue-meta { font-size: 12px; color: var(--text-muted); }

	/* One swipeable row on a phone, so the shelf below stays within reach. */
	@media (max-width: 768px) and (orientation: portrait) {
		.continue-row { display: flex; overflow-x: auto; scroll-snap-type: x proximity; scrollbar-width: none; }
		.continue-card { flex: 0 0 78%; scroll-snap-align: start; }
	}
</style>
