<script lang="ts">
	import type { Book } from '$lib/api';
	import { FINISHED_PCT } from '$lib/books';
	let {
		book,
		showCover = true,
		layout = 'grid',
		onpick,
	}: {
		book: Book;
		showCover?: boolean;
		/** `grid` is a cover tile with the text under it; `list` is one compact row. */
		layout?: 'grid' | 'list';
		/** When set, a click hands the book over instead of opening it. */
		onpick?: (book: Book) => void;
	} = $props();

	let isCollection = $derived(book.kind === 'articles');
	let href = $derived(
		isCollection ? '/articles' : `/books/${encodeURIComponent(book.book_title)}`
	);
	let articleCount = $derived(book.article_count ?? 0);

	// A book read on a device that takes no screenshots has only a reading date.
	let when = $derived(
		book.last_date ??
		(book.last_read_at ? new Date(book.last_read_at * 1000).toLocaleDateString() : null)
	);

	// Recorded by URL rather than as a flag so a card reused for another book retries that book's cover.
	let failedUrl = $state<string | null>(null);
	let coverUrl = $derived(
		showCover && book.cover_url !== failedUrl ? book.cover_url : null
	);

	function hideBrokenCover() {
		failedUrl = book.cover_url;
	}

	// An even grid needs something where a cover would be: the title, on a
	// tint taken from the title so the same book always gets the same tile.
	let tileHue = $derived(
		[...book.book_title].reduce((h, c) => (h * 31 + c.charCodeAt(0)) % 360, 7)
	);
	// Folder-style titles ("A-Short-Stay-in-Hell") cannot wrap until their hyphens are spaces.
	let tileTitle = $derived(book.book_title.replace(/(?<=\w)-+(?=\w)/g, ' '));

	let pct = $derived(isCollection ? null : book.percentage_display);
	let finished = $derived(pct !== null && pct >= FINISHED_PCT);

	// The articles collection has no cover of its own to change.
	let pickable = $derived(!!onpick && !isCollection);

	function pick(event: MouseEvent) {
		if (!pickable) return;
		event.preventDefault();
		onpick?.(book);
	}
</script>

<a
	{href}
	class="book-card {layout}"
	class:pickable
	class:unpickable={!!onpick && !pickable}
	role={pickable ? 'button' : undefined}
	onclick={pick}
>
	{#if coverUrl}
		<div class="bc-cover">
			<img
				class="book-card-cover"
				src={coverUrl}
				alt={book.book_title}
				loading="lazy"
				decoding="async"
				onerror={hideBrokenCover}
			/>
		</div>
	{:else if layout === 'grid' || showCover}
		<!-- Decorative: the title is read out from the card body below. -->
		<div class="bc-cover bc-tile" style="--tile-h:{tileHue}" aria-hidden="true">
			<span>{tileTitle}</span>
		</div>
	{/if}
	<div class="book-card-body">
		<div class="book-card-title">
			{book.book_title}
			{#if isCollection}<span class="book-card-tag">collection</span>{/if}
		</div>
		{#if pct !== null}
			<div
				class="bc-progress"
				class:finished
				role="progressbar"
				aria-label="Progress"
				aria-valuemin="0"
				aria-valuemax="100"
				aria-valuenow={pct}
			>
				<span style="width:{Math.min(100, pct)}%"></span>
			</div>
		{/if}
		<div class="book-card-meta">
			{#if book.screenshot_count > 0}
				{book.screenshot_count} screenshot{book.screenshot_count === 1 ? '' : 's'}
			{:else}
				no screenshots
			{/if}
			{#if isCollection}
				· {articleCount} article{articleCount === 1 ? '' : 's'}
			{:else if pct !== null}
				· {pct}%
			{/if}
			{#if when} · {when}{/if}
		</div>
		{#if pickable}
			<div class="book-card-pick">{book.cover_url ? 'Change cover' : 'Add cover'}</div>
		{/if}
	</div>
</a>

<style>
	.book-card { display: flex; flex-direction: column; height: 100%; }

	/* Every tile is the same shape whatever the artwork's own proportions. */
	.bc-cover {
		aspect-ratio: 2 / 3;
		overflow: hidden;
		border-bottom: 1px solid var(--border);
		background: var(--bg-sidebar);
	}
	.bc-cover img { width: 100%; height: 100%; object-fit: cover; border-bottom: none; }
	.bc-tile {
		display: flex;
		align-items: center;
		justify-content: center;
		padding: .9rem .7rem;
		background: linear-gradient(160deg, oklch(40% 0.06 var(--tile-h)), oklch(29% 0.05 var(--tile-h)));
	}
	.bc-tile span {
		font-family: var(--font-serif);
		font-size: 15px;
		line-height: 1.3;
		text-align: center;
		color: oklch(93% 0.02 var(--tile-h));
		overflow-wrap: anywhere;
		display: -webkit-box;
		-webkit-line-clamp: 6;
		line-clamp: 6;
		-webkit-box-orient: vertical;
		overflow: hidden;
	}

	.book-card-title {
		display: -webkit-box;
		-webkit-line-clamp: 2;
		line-clamp: 2;
		-webkit-box-orient: vertical;
		overflow: hidden;
		overflow-wrap: anywhere;
	}
	.bc-progress {
		height: 3px;
		margin: .4rem 0 .3rem;
		border-radius: 2px;
		background: var(--border);
		overflow: hidden;
	}
	.bc-progress span { display: block; height: 100%; background: var(--link); }
	.bc-progress.finished span { background: var(--ok); }

	.book-card.list { flex-direction: row; align-items: center; height: auto; }
	.list .bc-cover { flex: 0 0 2.6rem; border-bottom: none; border-right: 1px solid var(--border); }
	.list .bc-tile { padding: 0; }
	.list .bc-tile span { display: none; }
	.list .book-card-body { flex: 1; min-width: 0; padding: .45rem .7rem; }
	.list .book-card-title { -webkit-line-clamp: 1; line-clamp: 1; }
	.list .bc-progress { max-width: 16rem; }

	.pickable { border-style: dashed; border-color: var(--text-muted); }
	.pickable:hover { border-color: var(--link); }
	.unpickable { opacity: .45; }
	.book-card-pick {
		margin-top: .35rem;
		font-size: 11px;
		font-weight: 600;
		color: var(--link);
	}
	.book-card-tag {
		display: inline-block;
		margin-left: .35rem;
		padding: 0 .3rem;
		border: 1px solid var(--border);
		border-radius: var(--radius);
		font-size: 9px;
		font-weight: 700;
		text-transform: uppercase;
		letter-spacing: .06em;
		color: var(--text-muted);
		vertical-align: middle;
	}
</style>
