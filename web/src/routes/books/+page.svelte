<script lang="ts">
	import { onMount } from 'svelte';
	import BookCard from '$lib/components/BookCard.svelte';
	import ContinueReading from '$lib/components/ContinueReading.svelte';
	import CoverEditor from '$lib/components/CoverEditor.svelte';
	import CoversToggle from '$lib/components/CoversToggle.svelte';
	import OnThisDay from '$lib/components/OnThisDay.svelte';
	import { continueReading, onShelf, sortBooks } from '$lib/books';
	import type { BookSort, Shelf } from '$lib/books';

	let { data } = $props();
	let { books, onThisDay } = $derived(data);
	let showCovers = $state(true);

	let editing = $state(false);
	// Held by slug, not by object, so the open editor follows the reloaded list.
	let pickedSlug = $state<string | null>(null);
	let picked = $derived(books.find((b) => b.slug === pickedSlug) ?? null);
	let hasBooks = $derived(books.some((b) => b.kind === 'book'));

	const SHELVES: { id: Shelf; label: string }[] = [
		{ id: 'all', label: 'All' },
		{ id: 'reading', label: 'Reading' },
		{ id: 'finished', label: 'Finished' },
	];
	const SORTS: { id: BookSort; label: string }[] = [
		{ id: 'recent', label: 'Recently read' },
		{ id: 'title', label: 'Title' },
		{ id: 'progress', label: 'Progress' },
	];

	let shelf = $state<Shelf>('all');
	let sort = $state<BookSort>('recent');
	let view = $state<'grid' | 'list'>('grid');

	// How the shelf was left is how it comes back; anything unrecognised keeps the default.
	onMount(() => {
		const saved = (key: string) => localStorage.getItem(key);
		if (SHELVES.some((s) => s.id === saved('books-shelf'))) shelf = saved('books-shelf') as Shelf;
		if (SORTS.some((s) => s.id === saved('books-sort'))) sort = saved('books-sort') as BookSort;
		if (saved('books-view') === 'list') view = 'list';
	});
	function remember(key: string, value: string) {
		localStorage.setItem(key, value);
	}

	const now = Date.now();
	let current = $derived(continueReading(books, now));
	let shown = $derived(sortBooks(onShelf(books, shelf), sort));
</script>

<svelte:head><title>Books — xteink</title></svelte:head>

<div class="books-head">
	<h1 class="page-title">Books</h1>
	<div class="books-tools">
		{#if hasBooks}
			<button class="covers-edit" aria-pressed={editing} onclick={() => (editing = !editing)}>
				{editing ? 'Done' : 'Edit covers'}
			</button>
		{/if}
		<CoversToggle bind:show={showCovers} />
	</div>
</div>

{#if editing}
	<p class="covers-edit-hint">Pick a book to replace, search for, or remove its cover.</p>
{/if}

{#if !editing}
	<ContinueReading books={current} {now} />
{/if}

{#if onThisDay}
	<OnThisDay data={onThisDay} />
{/if}

{#if books.length === 0}
	<p class="empty">No books yet. Sync reading progress from a device, or press File Transfer on the X4 to archive screenshots.</p>
{:else}
	<div class="shelf-bar">
		<div class="shelves" role="group" aria-label="Shelf">
			{#each SHELVES as s (s.id)}
				<button
					aria-pressed={shelf === s.id}
					onclick={() => { shelf = s.id; remember('books-shelf', s.id); }}
				>
					{s.label} <span class="shelf-n">{onShelf(books, s.id).length}</span>
				</button>
			{/each}
		</div>
		<div class="shelf-view">
			<label>
				<span class="visually-hidden">Sort by</span>
				<select bind:value={sort} onchange={() => remember('books-sort', sort)}>
					{#each SORTS as s (s.id)}<option value={s.id}>{s.label}</option>{/each}
				</select>
			</label>
			<div class="view-toggle" role="group" aria-label="Layout">
				<button aria-pressed={view === 'grid'} title="Cover grid" onclick={() => { view = 'grid'; remember('books-view', 'grid'); }}>Grid</button>
				<button aria-pressed={view === 'list'} title="Compact list" onclick={() => { view = 'list'; remember('books-view', 'list'); }}>List</button>
			</div>
		</div>
	</div>

	{#if shown.length === 0}
		<p class="empty">Nothing on this shelf yet.</p>
	{:else}
		<div class={view === 'grid' ? 'book-grid' : 'book-list'}>
			{#each shown as book (book.slug)}
				<BookCard
					{book}
					layout={view}
					showCover={showCovers || editing}
					onpick={editing ? (b) => (pickedSlug = b.slug) : undefined}
				/>
			{/each}
		</div>
	{/if}
{/if}

{#if picked}
	<CoverEditor
		slug={picked.slug}
		title={picked.book_title}
		coverUrl={picked.cover_url}
		source={picked.cover_source}
		onclose={() => (pickedSlug = null)}
	/>
{/if}

<style>
	.books-head {
		display: flex;
		align-items: baseline;
		justify-content: space-between;
		gap: 1rem;
		flex-wrap: wrap;
	}
	.books-tools { display: flex; gap: .4rem; align-items: center; }
	.covers-edit { font-size: 12px; padding: 0.2rem 0.55rem; }
	.covers-edit[aria-pressed='true'] { border-color: var(--link); color: var(--link); }
	.covers-edit-hint { font-size: 12px; color: var(--text-muted); margin: -.9rem 0 1rem; }

	.shelf-bar {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: .6rem 1rem;
		flex-wrap: wrap;
		margin-bottom: 1rem;
	}
	.shelves, .shelf-view, .view-toggle { display: flex; align-items: center; gap: .35rem; }
	.shelf-bar button { font-size: 12px; padding: .2rem .6rem; color: var(--text-muted); }
	.shelf-bar button[aria-pressed='true'] { background: var(--active-bg); border-color: var(--text-muted); color: var(--text); font-weight: 600; }
	.shelf-n { font-weight: 400; opacity: .75; margin-left: .15rem; font-variant-numeric: tabular-nums; }
	select {
		font: inherit;
		font-size: 12px;
		padding: .2rem .4rem;
		border: 1px solid var(--border);
		border-radius: var(--radius);
		background: var(--bg-card);
		color: var(--text);
	}
	.visually-hidden { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }

	/* Rows, not columns: the order reads left to right and every tile is the same shape. */
	.book-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(9.5rem, 1fr)); gap: var(--gap); }
	.book-list { display: flex; flex-direction: column; gap: .4rem; max-width: 46rem; }

	@media (max-width: 768px) and (orientation: portrait) {
		.book-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
		.shelf-bar button, select { font-size: 14px; min-height: 40px; padding: .3rem .8rem; }
	}
</style>
