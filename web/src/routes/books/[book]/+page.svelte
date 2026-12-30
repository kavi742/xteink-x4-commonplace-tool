<script lang="ts">
	import DateGroup from '$lib/components/DateGroup.svelte';
	import ReadingCalendar from '$lib/components/ReadingCalendar.svelte';
	import ClippingCard from '$lib/components/ClippingCard.svelte';
	import CoverEditor from '$lib/components/CoverEditor.svelte';
	import ExportMenu from '$lib/components/ExportMenu.svelte';
	import HighlightEntry from '$lib/components/HighlightEntry.svelte';
	import { api, type Screenshot, type Clipping, type HighlightWithMeta } from '$lib/api';
	import { undo } from '$lib/undo.svelte';

	let { data } = $props();
	let { book, screenshots, calendar, readingStats } = $derived(data);
	// The route carries the book's title; the layout's list knows its cover.
	let entry = $derived(data.books.find((b) => b.book_title === book || b.slug === book) ?? null);
	let coverOpen = $state(false);
	let filterQ = $state('');
	let tab = $state<'screenshots' | 'highlights' | 'clippings'>('screenshots');

	let highlights = $state<HighlightWithMeta[]>([]);
	let clippings = $state<Clipping[]>([]);
	// Kept in local state so a delete updates the list without a page reload.
	$effect(() => { highlights = data.highlights; });
	$effect(() => { clippings = data.clippings; });

	async function removeHighlight(id: number) {
		const res = await api.highlights.delete(id);
		highlights = highlights.filter(h => h.id !== id);
		undo.offerToken(res.undo_token);
	}

	async function removeClipping(id: number) {
		const res = await api.clippings.delete(id);
		clippings = clippings.filter(c => c.id !== id);
		undo.offerToken(res.undo_token);
	}

	let grouped = $derived.by(() => {
		const q = filterQ.toLowerCase().trim();
		const filtered = q
			? screenshots.filter(s =>
				(s.ocr_text ?? '').toLowerCase().includes(q) ||
				(s.ocr_corrected ?? '').toLowerCase().includes(q) ||
				(s.user_notes ?? '').toLowerCase().includes(q))
			: screenshots;

		const map = new Map<string, Screenshot[]>();
		for (const s of filtered) {
			const d = s.sync_date || 'Unknown';
			if (!map.has(d)) map.set(d, []);
			map.get(d)!.push(s);
		}
		return [...map.entries()].sort((a, b) => b[0].localeCompare(a[0]));
	});

	let allIds = $derived(screenshots.map(s => s.id));
	let visibleCount = $derived(grouped.reduce((n, [, s]) => n + s.length, 0));

	let hasProgress = $derived(!!readingStats && readingStats.current_pct > 0);
	let hasAside = $derived(hasProgress || calendar.length > 0);
	// Closed by default where the pane sits above the content (a phone); on a
	// wide window it is a column of its own and CSS shows it regardless.
	let asideOpen = $state(false);
	let asideSummary = $derived.by(() => {
		if (!readingStats || !hasProgress) return 'Reading calendar';
		const parts: string[] = [];
		if (readingStats.total_pages) {
			const approx = readingStats.page_source === 'paper' ? '' : '~';
			parts.push(`p${readingStats.current_page} / ${approx}${readingStats.total_pages}`);
		}
		parts.push(`${readingStats.current_pct}%`);
		parts.push(`${readingStats.days_read} day${readingStats.days_read === 1 ? '' : 's'} read`);
		return parts.join(' · ');
	});
</script>

<div style="display:flex;align-items:baseline;gap:.75rem;margin-bottom:1.25rem">
	<h1 class="page-title" style="margin-bottom:0;flex:1">{book}</h1>
	<span style="font-size:12px;color:var(--text-muted)">{visibleCount} / {screenshots.length}</span>
	<a class="cover-btn log-link" href="/log/new?book={encodeURIComponent(entry?.book_title ?? book)}" title="Log a page or photograph a passage from a physical copy">Log</a>
	<button class="cover-btn" onclick={() => (coverOpen = true)}>
		{#if entry?.cover_url}<img src={entry.cover_url} alt="" />{/if}
		Cover
	</button>
	<ExportMenu slug={book} />
</div>

{#if coverOpen}
	<CoverEditor
		slug={book}
		title={entry?.book_title ?? book}
		coverUrl={entry?.cover_url ?? null}
		source={entry?.cover_source ?? null}
		onclose={() => (coverOpen = false)}
	/>
{/if}

<div class="book-layout" class:has-aside={hasAside}>
{#if hasAside}
<aside class="book-aside" aria-label="Reading progress">
	<button
		class="aside-toggle"
		aria-expanded={asideOpen}
		aria-controls="book-aside-body"
		onclick={() => (asideOpen = !asideOpen)}
	>
		<span>{asideSummary}</span>
		<span aria-hidden="true">{asideOpen ? '▴' : '▾'}</span>
	</button>
	<div id="book-aside-body" class="aside-body" class:closed={!asideOpen}>
{#if readingStats && hasProgress}
	<section class="reading-stats">
		{#if readingStats.total_pages}
			<div class="rs-stat">
				<span class="rs-num">
					{readingStats.current_page}<span class="rs-sub"> / {readingStats.page_source === 'paper' ? '' : '~'}{readingStats.total_pages}</span>
				</span>
				<span class="rs-cap">page{readingStats.page_source === 'estimate' ? ' (est.)' : ''}</span>
			</div>
		{/if}
		<div class="rs-stat">
			<span class="rs-num">{readingStats.current_pct}%</span>
			<span class="rs-cap">{readingStats.finished ? 'finished' : 'read'}</span>
		</div>
		<div class="rs-stat">
			<span class="rs-num">{readingStats.days_read}</span>
			<span class="rs-cap">day{readingStats.days_read === 1 ? '' : 's'} read</span>
		</div>
		<div class="rs-stat">
			<span class="rs-num">{readingStats.sessions}</span>
			<span class="rs-cap">session{readingStats.sessions === 1 ? '' : 's'}</span>
		</div>
	</section>
{/if}

{#if calendar.length > 0}
	<section>
		<div class="section-label">Reading calendar</div>
		<ReadingCalendar days={calendar} />
	</section>
{/if}
	</div>
</aside>
{/if}

<div class="book-main">
<div class="tabs" role="tablist">
	<button role="tab" aria-selected={tab === 'screenshots'} class:active={tab === 'screenshots'}
		onclick={() => (tab = 'screenshots')}>Screenshots <span class="tab-n">{screenshots.length}</span></button>
	<button role="tab" aria-selected={tab === 'highlights'} class:active={tab === 'highlights'}
		onclick={() => (tab = 'highlights')}>Highlights <span class="tab-n">{highlights.length}</span></button>
	<button role="tab" aria-selected={tab === 'clippings'} class:active={tab === 'clippings'}
		onclick={() => (tab = 'clippings')}>Clippings <span class="tab-n">{clippings.length}</span></button>
</div>

{#if tab === 'screenshots'}
	<div style="margin-bottom:1rem">
		<input
			type="text"
			bind:value={filterQ}
			placeholder="Filter by OCR text or notes…"
			style="font-size:13px"
		/>
	</div>

	{#if screenshots.length === 0}
		<p class="empty">No screenshots for this book.</p>
	{:else if visibleCount === 0}
		<p class="empty">No screenshots match "{filterQ}".</p>
	{:else}
		{#each grouped as [date, shots]}
			<DateGroup {date} screenshots={shots} siblings={allIds} />
		{/each}
	{/if}
{:else if tab === 'highlights'}
	{#if highlights.length === 0}
		<p class="empty">No highlights for this book. Open a screenshot and select text to highlight.</p>
	{:else}
		<div class="passage-col" style="display:flex;flex-direction:column;gap:.5rem">
			{#each highlights as h (h.id)}
				<HighlightEntry
					highlight={h}
					siblings={highlights.map((x) => x.screenshot_id)}
					onDelete={() => removeHighlight(h.id)}
				/>
			{/each}
		</div>
	{/if}
{:else}
	{#if clippings.length === 0}
		<p class="empty">
			No clippings for this book. Save an excerpt on the reader, then turn on
			Settings &rsaquo; KOReader Sync &rsaquo; Sync Clippings and sync.
		</p>
	{:else}
		<div class="passage-col" style="display:flex;flex-direction:column;gap:.5rem">
			{#each clippings as c}
				<ClippingCard clipping={c} onDelete={() => removeClipping(c.id)} />
			{/each}
		</div>
	{/if}
{/if}
</div>
</div>

<style>
	.cover-btn { display: inline-flex; align-items: center; gap: .35rem; font-size: 12px; padding: .25rem .6rem; }
	.cover-btn img { width: 12px; height: auto; border-radius: 1px; }
	.log-link { border: 1px solid var(--border); border-radius: var(--radius); background: var(--bg-card); color: var(--text); }
	.log-link:hover { border-color: var(--text-muted); color: var(--text); }

	/* What was captured from the book comes first. Progress and the calendar
	   are context: a column beside it on a wide window, one folded line above
	   it otherwise. */
	.book-main { min-width: 0; }
	.aside-toggle {
		display: flex;
		justify-content: space-between;
		gap: .75rem;
		width: 100%;
		margin-bottom: 1rem;
		font-size: 13px;
		text-align: left;
		color: var(--text-muted);
	}
	.aside-body.closed { display: none; }
	@media (min-width: 1100px) {
		.book-layout.has-aside { display: grid; grid-template-columns: minmax(0, 1fr) 18rem; gap: 0 2rem; align-items: start; }
		.book-aside { grid-column: 2; grid-row: 1; }
		.book-main { grid-column: 1; grid-row: 1; }
		.aside-toggle { display: none; }
		.aside-body.closed { display: block; }
	}

	.reading-stats { display: flex; flex-wrap: wrap; gap: 1.75rem; margin-bottom: 1.5rem; padding: 1rem 1.1rem; background: var(--bg-card); border: 1px solid var(--border); border-radius: 8px; }
	.rs-stat { display: flex; flex-direction: column; }
	.rs-num { font-size: 22px; font-weight: 700; color: var(--text); line-height: 1.15; }
	.rs-sub { font-size: 14px; font-weight: 500; color: var(--text-muted); }
	.rs-cap { font-size: 10px; color: var(--text-muted); text-transform: uppercase; letter-spacing: .05em; }

	.tabs { display: flex; gap: .25rem; border-bottom: 1px solid var(--border); margin-bottom: 1.25rem; }
	.tabs button {
		background: none;
		border: none;
		border-bottom: 2px solid transparent;
		color: var(--text-muted);
		font-size: 13px;
		padding: .5rem .8rem;
		cursor: pointer;
		margin-bottom: -1px;
	}
	.tabs button:hover { color: var(--text); }
	.tabs button.active { color: var(--text); border-bottom-color: var(--text); }
	.tab-n { font-size: 11px; color: var(--text-muted); margin-left: .15rem; }
</style>
