<script lang="ts">
	import { onMount } from 'svelte';
	import { invalidateAll } from '$app/navigation';
	import { api } from '$lib/api';
	import type { BookCandidate, PaperEntry, PaperLogResult, PhotoResult, TbrBook } from '$lib/api';
	import BarcodeScanner from '$lib/components/BarcodeScanner.svelte';
	import { normalizeIsbn } from '$lib/isbn';
	import { panel } from '$lib/panel.svelte';

	let { data } = $props();
	let { paperBooks, entries, tbr } = $derived(data);

	function today() {
		const d = new Date();
		const two = (n: number) => String(n).padStart(2, '0');
		return `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}`;
	}

	// The book
	let title = $state('');
	let author = $state('');
	let totalPages = $state('');
	let tbrId = $state<number | null>(null);
	let coverId = $state<number | null>(null);
	let lastPage = $state<number | null>(null);

	// The reading
	let page = $state('');
	let date = $state(today());
	let photo = $state<File | null>(null);

	// Finding a book
	let query = $state('');
	let candidates = $state<BookCandidate[]>([]);
	let searching = $state(false);
	let searched = $state(false);
	let scanning = $state(false);

	let busy = $state(false);
	let error = $state<string | null>(null);
	let done = $state<{ entry: PaperLogResult | null; photo: PhotoResult | null } | null>(null);

	const same = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase();
	const reason = (e: unknown) => (e instanceof Error ? e.message : String(e));

	// To-be-read books that have not been started on paper yet; the ones that
	// have are already offered, with their page, as paper books.
	let unstarted = $derived(
		tbr.filter((b) => b.status !== 'done' && !paperBooks.some((p) => same(p.title, b.title))),
	);
	let canSave = $derived(!busy && title.trim() !== '' && (page.trim() !== '' || photo !== null));

	function choose(book: { title: string; author: string }) {
		const known = paperBooks.find((p) => same(p.title, book.title));
		title = book.title;
		// A link from a book page carries the title alone.
		author = book.author || known?.author || '';
		tbrId = null;
		coverId = null;
		totalPages = known?.total_pages ? String(known.total_pages) : '';
		lastPage = known?.page ?? null;
		candidates = [];
		searched = false;
		done = null;
		error = null;
	}

	function pickTbr(book: TbrBook) {
		choose(book);
		tbrId = book.id;
	}

	function pickCandidate(found: BookCandidate) {
		choose(found);
		// A page count typed for this book before outranks the catalogue's.
		if (!totalPages && found.total_pages) totalPages = String(found.total_pages);
		coverId = found.cover_id;
		query = '';
	}

	async function find(e?: Event) {
		e?.preventDefault();
		const text = query.trim();
		if (!text) return;
		searching = true;
		error = null;
		try {
			const isbn = normalizeIsbn(text);
			const found = isbn ? await api.paper.lookupIsbn(isbn) : await api.paper.search(text);
			// An ISBN names one edition, so there is nothing to choose between.
			if (isbn && found.length === 1) pickCandidate(found[0]);
			else {
				candidates = found;
				searched = true;
			}
		} catch (err) {
			error = reason(err);
		} finally {
			searching = false;
		}
	}

	function scanned(isbn: string) {
		scanning = false;
		query = isbn;
		find();
	}

	async function save(e: Event) {
		e.preventDefault();
		if (!canSave) return;
		const pageNumber = page.trim() ? Number(page) : null;
		const total = totalPages.trim() ? Number(totalPages) : undefined;
		if (pageNumber !== null && !(Number.isInteger(pageNumber) && pageNumber > 0)) {
			error = 'The page must be a whole number.';
			return;
		}
		if (total !== undefined && !(Number.isInteger(total) && total > 0)) {
			error = 'The page count must be a whole number.';
			return;
		}
		const when = date && date !== today() ? date : undefined;
		busy = true;
		error = null;
		let entry: PaperLogResult | null = null;
		let shot: PhotoResult | null = null;
		try {
			if (pageNumber !== null) {
				entry = await api.paper.log({
					title: title.trim(),
					page: pageNumber,
					author: author.trim() || undefined,
					total_pages: total,
					date: when,
					tbr_id: tbrId ?? undefined,
					cover_id: coverId ?? undefined,
				});
			}
			if (photo) shot = await api.paper.uploadPhoto(entry?.title ?? title.trim(), photo, when);
		} catch (err) {
			// The page may already be stored when only the photo was refused.
			error = reason(err);
		}
		if (entry || shot) {
			done = { entry, photo: shot };
			if (entry) lastPage = entry.page;
			page = '';
			if (shot) photo = null;
			await invalidateAll();
		}
		busy = false;
	}

	async function undo() {
		const entry = done?.entry;
		if (!entry) return;
		busy = true;
		error = null;
		try {
			await api.paper.removeEntry(entry.id);
			page = String(entry.page);
			done = done?.photo ? { entry: null, photo: done.photo } : null;
			// Undo is the exact inverse of the save, TBR move included. Removing
			// an entry from the list below is not: it only deletes the entry.
			if (entry.tbr?.changed) await api.tbr.update(entry.tbr.id, { status: entry.tbr.previous });
		} catch (err) {
			error = reason(err);
		}
		// Even after a failure, so the page shows whatever did get through.
		await invalidateAll();
		busy = false;
	}

	async function removeEntry(entry: PaperEntry) {
		try {
			await api.paper.removeEntry(entry.id);
			if (done?.entry?.id === entry.id) done = null;
			await invalidateAll();
		} catch (err) {
			error = reason(err);
		}
	}

	function attach(e: Event) {
		const input = e.currentTarget as HTMLInputElement;
		photo = input.files?.[0] ?? null;
		// Cleared so picking the same file again after removing it still fires.
		input.value = '';
	}

	onMount(() => {
		const { tbrId: id, book } = data.preset;
		const row = id ? data.tbr.find((b) => b.id === id) : null;
		if (row) pickTbr(row);
		else if (book) choose({ title: book, author: '' });
	});
</script>

<svelte:head><title>Log a paper book — xteink</title></svelte:head>

<h1 class="page-title">Log a paper book</h1>

<div class="log-new">
	{#if done}
		<section class="done" role="status">
			{#if done.entry}
				<p>
					<strong>p.{done.entry.page} of {done.entry.total_pages}</strong>
					· {done.entry.percentage_display}% of
					<a href="/books/{encodeURIComponent(done.entry.title)}">{done.entry.title}</a>
					{#if done.entry.finished} · finished ★{/if}
				</p>
				{#if done.entry.tbr?.changed}
					<p class="muted">
						Marked as {done.entry.tbr.status === 'done' ? 'done' : 'reading'} on your TBR list.
					</p>
				{/if}
			{/if}
			{#if done.photo}
				<p>
					Photo saved{done.photo.duplicate ? ' (it was already here)' : ''}.
					{#if !done.photo.ocr_text}No text could be read from it.{/if}
				</p>
				{#if done.photo.ocr_text}
					<blockquote>{done.photo.ocr_text.slice(0, 220)}{done.photo.ocr_text.length > 220 ? '…' : ''}</blockquote>
				{/if}
			{/if}
			<div class="row">
				{#if done.photo}
					<button type="button" onclick={() => panel.open(done!.photo!.id)}>Open passage</button>
				{/if}
				{#if done.entry}
					<button type="button" onclick={undo} disabled={busy}>Undo entry</button>
				{/if}
			</div>
		</section>
	{/if}

	<section>
		<p class="section-label">Book</p>
		{#if paperBooks.length > 0 || unstarted.length > 0}
			<div class="picks">
				{#each paperBooks as book (book.document)}
					<button type="button" class="pick" class:active={same(book.title, title)} onclick={() => choose(book)}>
						{book.title} {#if book.page}<span class="muted">· p.{book.page}</span>{/if}
					</button>
				{/each}
				{#each unstarted as book (book.id)}
					<button type="button" class="pick" class:active={tbrId === book.id} onclick={() => pickTbr(book)}>
						{book.title} <span class="muted">· TBR</span>
					</button>
				{/each}
			</div>
		{/if}

		<form class="row" onsubmit={find}>
			<input type="text" bind:value={query} aria-label="Find a book by title or ISBN" placeholder="Find by title or ISBN…" />
			<button type="submit" disabled={searching || !query.trim()}>{searching ? 'Searching…' : 'Find'}</button>
			<button type="button" onclick={() => (scanning = true)}>Scan barcode</button>
		</form>

		{#if candidates.length > 0}
			<ul class="found">
				{#each candidates as c}
					<li>
						<button type="button" onclick={() => pickCandidate(c)}>
							<strong>{c.title}</strong>
							<span class="muted">
								{[c.author, c.year, c.total_pages ? `${c.total_pages} pages` : null].filter(Boolean).join(' · ')}
							</span>
						</button>
					</li>
				{/each}
			</ul>
		{:else if searched}
			<p class="muted">Nothing found. Type the title below instead.</p>
		{/if}
	</section>

	<form class="entry" onsubmit={save}>
		<label class="field wide">
			<span>Title</span>
			<input type="text" bind:value={title} />
		</label>
		<label class="field wide">
			<span>Author</span>
			<input type="text" bind:value={author} />
		</label>
		<label class="field">
			<span>Page you are on</span>
			<input type="text" inputmode="numeric" bind:value={page} placeholder={lastPage ? `last: ${lastPage}` : ''} />
		</label>
		<label class="field">
			<span>Pages in your edition</span>
			<input type="text" inputmode="numeric" bind:value={totalPages} />
		</label>
		<label class="field">
			<span>Date</span>
			<input type="date" bind:value={date} max={today()} />
		</label>

		<div class="field wide">
			<span>Photo of a passage (optional)</span>
			<div class="row">
				<label class="file">
					Take photo
					<input type="file" accept="image/*" capture="environment" onchange={attach} />
				</label>
				<label class="file">
					Choose image
					<input type="file" accept="image/*" onchange={attach} aria-label="Choose image" />
				</label>
				{#if photo}
					<span class="muted">{photo.name}</span>
					<button type="button" class="plain" onclick={() => (photo = null)} aria-label="Remove photo">×</button>
				{/if}
			</div>
		</div>

		{#if error}<p class="error wide" role="alert">{error}</p>{/if}
		<div class="wide">
			<button type="submit" class="save" disabled={!canSave}>{busy ? 'Saving…' : 'Save'}</button>
		</div>
	</form>

	{#if entries.length > 0}
		<section>
			<p class="section-label">Recent entries</p>
			{#each entries as entry (entry.id)}
				<div class="log-entry recent">
					<div>
						<div class="log-entry-title">{entry.title}</div>
						<div class="log-entry-detail">
							{entry.total_pages ? `p.${entry.page} of ${entry.total_pages}` : `p.${entry.page}`}
							· {new Date(entry.at).toLocaleDateString()}
						</div>
					</div>
					<button type="button" class="plain" onclick={() => removeEntry(entry)} aria-label="Remove entry: {entry.title} page {entry.page}">×</button>
				</div>
			{/each}
		</section>
	{/if}
</div>

{#if scanning}
	<BarcodeScanner onresult={scanned} onclose={() => (scanning = false)} />
{/if}

<style>
	.log-new { max-width: 36rem; display: flex; flex-direction: column; gap: 1.5rem; }
	.row { display: flex; gap: .4rem; align-items: center; flex-wrap: wrap; }
	.row input[type='text'] { flex: 1; min-width: 10rem; }
	.muted { color: var(--text-muted); font-size: 12px; }
	.error { color: var(--danger); font-size: 13px; }

	.picks { display: flex; flex-wrap: wrap; gap: .4rem; margin-bottom: .75rem; }
	.pick { font-size: 13px; text-align: left; }
	.pick.active { border-color: var(--link); }

	.found { list-style: none; margin-top: .6rem; border: 1px solid var(--border); border-radius: var(--radius); }
	.found li + li { border-top: 1px solid var(--border); }
	.found button {
		display: flex;
		flex-direction: column;
		width: 100%;
		border: none;
		border-radius: 0;
		padding: .5rem .7rem;
		text-align: left;
		font-size: 13px;
	}

	.entry { display: grid; grid-template-columns: repeat(auto-fit, minmax(9rem, 1fr)); gap: .9rem; }
	.wide { grid-column: 1 / -1; }
	.field { display: flex; flex-direction: column; justify-content: flex-end; gap: .25rem; }
	.field > span { font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: .08em; color: var(--text-muted); }
	.field input[type='date'] {
		font: inherit;
		font-size: 13px;
		min-height: 2.1rem;
		padding: .3rem .6rem;
		border: 1px solid var(--border);
		border-radius: var(--radius);
		background: var(--bg);
		color: var(--text);
		color-scheme: inherit;
	}
	.file {
		display: inline-flex;
		align-items: center;
		min-height: 2.1rem;
		padding: .25rem .6rem;
		border: 1px solid var(--border);
		border-radius: var(--radius);
		background: var(--bg-card);
		font-size: 13px;
		cursor: pointer;
	}
	.file:hover { border-color: var(--text-muted); }
	.file input { position: absolute; width: 1px; height: 1px; opacity: 0; }
	.plain { border: none; background: none; min-height: 0; padding: 0 .3rem; font-size: 16px; color: var(--text-muted); }
	.plain:hover { color: var(--danger); }
	.save { min-width: 8rem; border-color: var(--link); color: var(--link); font-weight: 600; }
	.save:disabled { opacity: .5; cursor: default; }

	.done {
		padding: .8rem 1rem;
		border: 1px solid var(--ok);
		border-radius: var(--radius);
		background: var(--bg-card);
		font-size: 14px;
		display: flex;
		flex-direction: column;
		gap: .4rem;
	}
	.done blockquote { font-family: var(--font-serif); font-size: 13px; color: var(--text-muted); border-left: 2px solid var(--border); padding-left: .6rem; }
	.recent { display: flex; align-items: center; justify-content: space-between; gap: 1rem; }

	@media (max-width: 768px) and (orientation: portrait) {
		/* The floating font control sits over the bottom-right corner, exactly
		   where the last entry's remove button would otherwise end up. */
		.log-new { padding-bottom: 4.5rem; }
		.field input[type='date'] { font-size: 16px; min-height: 44px; }
		.file { min-height: 44px; font-size: 15px; }
	}
</style>
