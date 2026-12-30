<script lang="ts">
	import '../styles/app.css';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { onMount } from 'svelte';
	import { panel } from '$lib/panel.svelte';
	import { undo } from '$lib/undo.svelte';
	import { api } from '$lib/api';
	import type { Book, HighlightWithMeta } from '$lib/api';
	import { recentBooks } from '$lib/books';
	import BottomNav from '$lib/components/BottomNav.svelte';
	import ScreenshotPanel from '$lib/components/ScreenshotPanel.svelte';
	import SectionTabs from '$lib/components/SectionTabs.svelte';
	import SidebarNav from '$lib/components/SidebarNav.svelte';
	import StatusWidget from '$lib/components/StatusWidget.svelte';
	import FontSizeControl from '$lib/components/FontSizeControl.svelte';
	import UndoToast from '$lib/components/UndoToast.svelte';

	let { children, data } = $props();
	let { books, counts } = $derived(data);
	let recentHighlights = $state<HighlightWithMeta[]>([]);

	let notedCount = $state(0);

	onMount(async () => {
		recentHighlights = await api.highlights.listAll(5).catch(() => []);
		undo.rehydrate();
		try {
			const s = await api.status();
			notedCount = (s as any).screenshots?.noted_count ?? 0;
		} catch {}
	});

	// The sidebar shows what is being read now, not the whole shelf: the full
	// list is the Books page, and repeating it here would not survive a few
	// hundred titles.
	const RECENT_BOOKS = 8;
	let recent = $derived(recentBooks(books, RECENT_BOOKS));

	function entryHref(book: Book) {
		return book.kind === 'articles' ? '/articles' : `/books/${encodeURIComponent(book.book_title)}`;
	}

	function entryCount(book: Book) {
		return book.kind === 'articles' ? (book.article_count ?? 0) : book.screenshot_count;
	}

	// Keyed by URL so one unreachable cover never hides the thumbnails of the other books.
	let brokenCovers = $state<Record<string, true>>({});

	let searchQ = $state('');

	function submitSearch(e: Event) {
		e.preventDefault();
		if (searchQ.trim()) goto(`/search?q=${encodeURIComponent(searchQ.trim())}`, { invalidateAll: true });
	}
</script>

<div class="app">
	<aside class="sidebar">
		<div class="sidebar-top">
			<a href="/books" class="sidebar-home" title="Home">
				<span class="sidebar-home-name">xteink</span>
				<span class="sidebar-home-sub">commonplace</span>
			</a>
			<form onsubmit={submitSearch} style="display:flex;gap:.35rem;margin-bottom:.6rem">
				<input
					type="text"
					bind:value={searchQ}
					placeholder="Search…"
					style="flex:1;font-size:12px;padding:.3rem .5rem"
				/>
				<button type="submit" style="font-size:12px;padding:.3rem .5rem">↵</button>
			</form>
			<SidebarNav pathname={page.url.pathname} {counts} />
			<StatusWidget />
		</div>
		<div class="sidebar-scroll">
			<p class="section-label">Recent</p>
			<ul class="book-index">
				{#each recent as book (book.slug)}
					<li>
						<a
							href={entryHref(book)}
							class:active={page.url.pathname === entryHref(book)}
							style="gap:.4rem;align-items:center"
						>
							{#if book.cover_url && !brokenCovers[book.cover_url]}
								{@const cover = book.cover_url}
								<img
									class="book-index-cover"
									src={cover}
									alt=""
									loading="lazy"
									decoding="async"
									onerror={() => (brokenCovers[cover] = true)}
								/>
							{/if}
							<span style="flex:1;min-width:0">{book.book_title}</span>
							<span class="count">{entryCount(book)}</span>
						</a>
					</li>
				{/each}
			</ul>
			{#if books.length > recent.length}
				<a href="/books" style="display:block;font-size:11px;color:var(--text-muted);padding:.2rem .5rem">All books →</a>
			{/if}

			{#if recentHighlights.length > 0}
				<p class="section-label" style="margin-top:1rem">Recent highlights</p>
				<div style="display:flex;flex-direction:column;gap:4px">
					{#each recentHighlights as h}
						<button
							class="sidebar-highlight"
							onclick={() => panel.open(h.screenshot_id, [])}
							title={h.book_title}
						>
							<mark class="sidebar-mark">{h.selected_text.slice(0, 60)}{h.selected_text.length > 60 ? '…' : ''}</mark>
							<span class="sidebar-hl-book">{h.book_title}</span>
						</button>
					{/each}
					<a href="/highlights" style="font-size:11px;color:var(--text-muted);padding:.2rem .5rem">All highlights →</a>
				</div>
			{/if}

			{#if notedCount > 0}
				<a
					href="/search?notes_only=1"
					class:active={page.url.pathname === '/search' && page.url.searchParams.get('notes_only') === '1'}
					style="display:flex;align-items:center;justify-content:space-between;padding:.2rem .5rem;border-radius:var(--radius);font-size:12px;color:var(--text-muted);margin-top:.75rem"
				>
					<span>📝 With notes</span>
					<span class="count">{notedCount}</span>
				</a>
			{/if}
		</div>
	</aside>

	<main class="main">
		<SectionTabs pathname={page.url.pathname} />
		{@render children()}
	</main>
</div>

<BottomNav pathname={page.url.pathname} />

<FontSizeControl />

<UndoToast />

{#if panel.id !== null}
	<div class="panel-overlay">
		<ScreenshotPanel />
	</div>
{/if}

