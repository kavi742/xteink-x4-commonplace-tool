<script lang="ts">
	import BookCard from '$lib/components/BookCard.svelte';
	import CoverEditor from '$lib/components/CoverEditor.svelte';
	import CoversToggle from '$lib/components/CoversToggle.svelte';
	import OnThisDay from '$lib/components/OnThisDay.svelte';
	let { data } = $props();
	let { books, onThisDay } = $derived(data);
	let showCovers = $state(true);

	let editing = $state(false);
	// Held by slug, not by object, so the open editor follows the reloaded list.
	let pickedSlug = $state<string | null>(null);
	let picked = $derived(books.find((b) => b.slug === pickedSlug) ?? null);
	let hasBooks = $derived(books.some((b) => b.kind === 'book'));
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

{#if onThisDay}
	<OnThisDay data={onThisDay} />
{/if}

{#if books.length === 0}
	<p class="empty">No books yet. Sync reading progress from a device, or press File Transfer on the X4 to archive screenshots.</p>
{:else}
	<div class="gallery">
		{#each books as book}
			<div class="gallery-item">
				<BookCard
					{book}
					showCover={showCovers || editing}
					onpick={editing ? (b) => (pickedSlug = b.slug) : undefined}
				/>
			</div>
		{/each}
	</div>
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
</style>
