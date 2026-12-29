<script lang="ts">
	import { onMount } from 'svelte';
	import { invalidateAll } from '$app/navigation';
	import { api } from '$lib/api';
	import type { CoverCandidate, CoverSource, CoverState } from '$lib/api';

	let {
		slug,
		title,
		coverUrl,
		source,
		onclose,
	}: {
		slug: string;
		title: string;
		coverUrl: string | null;
		source: CoverSource | null;
		onclose: () => void;
	} = $props();

	let query = $state('');
	let results = $state<CoverCandidate[]>([]);
	let editions = $state<CoverCandidate[]>([]);
	// The search result whose editions are being browsed, if any.
	let work = $state<CoverCandidate | null>(null);
	let loading = $state(false);
	let searched = $state(false);
	// Open Library answers a cover id it has no scan for with a blank pixel,
	// which the backend 404s; such a candidate is dropped rather than drawn empty.
	let unusable = $state<Record<number, true>>({});

	let url = $state('');
	let busy = $state(false);
	let error = $state<string | null>(null);
	let dialog = $state<HTMLElement | null>(null);

	let shown = $derived((work ? editions : results).filter((c) => !unusable[c.cover_id]));

	let status = $derived.by(() => {
		if (coverUrl) {
			return source === 'manual' ? 'Chosen by you.' : 'Picked automatically from Open Library.';
		}
		if (source === 'manual') return 'Removed by you. It stays removed until you pick another.';
		if (source === 'openlibrary') return 'Open Library had no cover for this title.';
		return 'No cover yet.';
	});

	function reason(e: unknown) {
		return e instanceof Error ? e.message : String(e);
	}

	// Screenshot folders hyphenate their titles ("The-Hidden-Keys"), which reads
	// badly in a search box the reader is expected to edit.
	function searchable(text: string) {
		return text.replace(/[-_]+/g, ' ').replace(/\s+/g, ' ').trim();
	}

	// Only the newest lookup may fill the grid, or a slow early answer would
	// overwrite the one the reader asked for after it.
	let lookup = 0;

	async function load(fetchCandidates: () => Promise<CoverCandidate[]>) {
		const mine = ++lookup;
		loading = true;
		error = null;
		try {
			const found = await fetchCandidates();
			if (mine === lookup) return found;
		} catch (e) {
			if (mine === lookup) error = reason(e);
		} finally {
			if (mine === lookup) loading = false;
		}
		return null;
	}

	async function search(e?: Event) {
		e?.preventDefault();
		const q = query.trim();
		if (!q) return;
		work = null;
		const found = await load(() => api.covers.search(q));
		if (found) {
			results = found;
			searched = true;
		}
	}

	async function showEditions(candidate: CoverCandidate) {
		if (!candidate.work) return;
		work = candidate;
		editions = [];
		const found = await load(() => api.covers.editions(candidate.work!));
		if (found) editions = found;
	}

	function backToResults() {
		lookup++;
		loading = false;
		work = null;
	}

	async function change(action: () => Promise<CoverState>) {
		if (busy) return;
		busy = true;
		error = null;
		try {
			await action();
			// The book list is loaded by the layout and the page; rerunning both
			// is what puts the new cover on the cards and in the sidebar.
			await invalidateAll();
			onclose();
		} catch (e) {
			error = reason(e);
		} finally {
			busy = false;
		}
	}

	const pick = (c: CoverCandidate) =>
		change(() => api.books.setCover(slug, { cover_id: c.cover_id }));
	const remove = () => change(() => api.books.removeCover(slug));
	const reset = () => change(() => api.books.resetCover(slug));

	function useUrl(e: Event) {
		e.preventDefault();
		if (url.trim()) change(() => api.books.setCover(slug, { url: url.trim() }));
	}

	function upload(e: Event) {
		const input = e.currentTarget as HTMLInputElement;
		const file = input.files?.[0];
		// Cleared so choosing the same file again after an error still fires.
		input.value = '';
		if (file) change(() => api.books.uploadCover(slug, file));
	}

	function caption(c: CoverCandidate) {
		return [c.author || c.publisher, c.year].filter(Boolean).join(' · ');
	}

	onMount(() => {
		query = searchable(title);
		dialog?.focus();
		search();
		const onKeydown = (event: KeyboardEvent) => {
			if (event.key === 'Escape') onclose();
		};
		document.addEventListener('keydown', onKeydown);
		return () => document.removeEventListener('keydown', onKeydown);
	});
</script>

<div
	class="cover-backdrop"
	role="presentation"
	onclick={(e) => { if (e.target === e.currentTarget) onclose(); }}
>
	<div
		class="cover-dialog"
		role="dialog"
		aria-modal="true"
		aria-label={`Cover for ${title}`}
		tabindex="-1"
		bind:this={dialog}
	>
		<header class="cover-head">
			<div>
				<p class="cover-label">Cover</p>
				<h2 class="cover-title">{title}</h2>
			</div>
			<button class="cover-close" type="button" aria-label="Close" onclick={onclose}>×</button>
		</header>

		<section class="cover-current">
			{#if coverUrl}
				<img class="cover-current-img" src={coverUrl} alt="Current cover" />
			{:else}
				<div class="cover-current-none">No cover</div>
			{/if}
			<div class="cover-current-body">
				<p class="cover-status">{status}</p>
				<div class="cover-actions">
					{#if coverUrl}
						<button class="cover-danger" type="button" onclick={remove} disabled={busy}>
							Remove cover
						</button>
					{/if}
					{#if source === 'manual'}
						<button type="button" onclick={reset} disabled={busy}>Reset to automatic</button>
					{/if}
				</div>
			</div>
		</section>

		<section>
			<p class="cover-label">Find another on Open Library</p>
			<form class="cover-row" onsubmit={search}>
				<input
					type="text"
					bind:value={query}
					aria-label="Search Open Library"
					placeholder="Title, author…"
				/>
				<button type="submit" disabled={loading || !query.trim()}>Search</button>
			</form>

			{#if work}
				<p class="cover-crumb">
					<button class="cover-link" type="button" onclick={backToResults}>← All results</button>
					Editions of “{work.title}”
				</p>
			{/if}

			{#if loading}
				<p class="cover-hint">Searching…</p>
			{:else if shown.length > 0}
				<ul class="cover-grid">
					{#each shown as c (c.cover_id)}
						<li>
							<button
								class="cover-option"
								type="button"
								onclick={() => pick(c)}
								disabled={busy}
								aria-label={`Use cover: ${[c.title, caption(c)].filter(Boolean).join(', ')}`}
							>
								<img
									src={c.preview_url}
									alt=""
									loading="lazy"
									decoding="async"
									onerror={() => (unusable[c.cover_id] = true)}
								/>
							</button>
							<span class="cover-caption">{c.title}</span>
							{#if caption(c)}<span class="cover-sub">{caption(c)}</span>{/if}
							{#if !work && c.work && (c.editions ?? 0) > 1}
								<button class="cover-link" type="button" onclick={() => showEditions(c)}>
									{c.editions} editions
								</button>
							{/if}
						</li>
					{/each}
				</ul>
				<p class="cover-hint">Pick a cover to use it.</p>
			{:else if work}
				<p class="cover-hint">None of this work's editions has a cover scan.</p>
			{:else if searched}
				<p class="cover-hint">No covers found. Try a shorter title, or add the author.</p>
			{/if}
		</section>

		<section>
			<p class="cover-label">Or use your own image</p>
			<form class="cover-row" onsubmit={useUrl}>
				<input
					type="text"
					bind:value={url}
					aria-label="Direct image URL"
					placeholder="https://.../cover.jpg"
					disabled={busy}
				/>
				<button type="submit" disabled={busy || !url.trim()}>Use URL</button>
			</form>
			<p class="cover-hint">
				Must be an https link straight to the image. Links that redirect are refused.
			</p>
			<label class="cover-upload">
				<span>Upload a JPEG, PNG or WEBP</span>
				<input
					type="file"
					accept="image/jpeg,image/png,image/webp"
					onchange={upload}
					disabled={busy}
				/>
			</label>
		</section>

		{#if busy}<p class="cover-hint" role="status">Saving…</p>{/if}
		{#if error}<p class="cover-error" role="alert">{error}</p>{/if}
	</div>
</div>

<style>
	.cover-backdrop {
		position: fixed;
		inset: 0;
		z-index: 400;
		display: flex;
		align-items: flex-start;
		justify-content: center;
		padding: 4vh 1rem;
		background: oklch(0% 0 0 / 0.55);
		overflow-y: auto;
	}
	.cover-dialog {
		width: 40rem;
		max-width: 100%;
		display: flex;
		flex-direction: column;
		gap: 1.1rem;
		padding: 1rem;
		background: var(--bg-card);
		border: 1px solid var(--border);
		border-radius: var(--radius);
		box-shadow: 0 8px 28px var(--shadow-color);
		text-align: left;
	}
	.cover-dialog:focus { outline: none; }

	.cover-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 1rem; }
	.cover-title { font-size: 15px; font-weight: 700; line-height: 1.3; overflow-wrap: anywhere; }
	.cover-close {
		flex-shrink: 0;
		min-height: 0;
		padding: 0 0.5rem;
		font-size: 18px;
		line-height: 1.5;
	}
	.cover-label {
		font-size: 10px;
		font-weight: 700;
		text-transform: uppercase;
		letter-spacing: 0.1em;
		color: var(--text-muted);
		margin-bottom: 0.4rem;
	}

	.cover-current { display: flex; gap: 0.9rem; align-items: flex-start; }
	.cover-current-img,
	.cover-current-none {
		flex-shrink: 0;
		width: 84px;
		border: 1px solid var(--border);
		border-radius: var(--radius);
	}
	.cover-current-none {
		display: flex;
		align-items: center;
		justify-content: center;
		aspect-ratio: 2 / 3;
		border-style: dashed;
		font-size: 11px;
		color: var(--text-muted);
	}
	.cover-current-body { min-width: 0; }
	.cover-status { font-size: 13px; }
	.cover-actions { display: flex; gap: 0.4rem; margin-top: 0.6rem; flex-wrap: wrap; }
	.cover-actions button { font-size: 12px; }
	.cover-danger { color: var(--danger); }
	.cover-danger:hover { border-color: var(--danger); }

	.cover-row { display: flex; gap: 0.4rem; }
	.cover-row input { flex: 1; min-width: 0; }
	.cover-row button { flex-shrink: 0; font-size: 12px; }

	.cover-crumb { font-size: 12px; color: var(--text-muted); margin-top: 0.6rem; }
	.cover-link {
		min-height: 0;
		padding: 0;
		border: none;
		background: none;
		font-size: 11px;
		color: var(--link);
		text-align: left;
	}
	.cover-link:hover { color: var(--link-hover); }

	.cover-grid {
		list-style: none;
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(96px, 1fr));
		gap: 0.75rem;
		margin-top: 0.75rem;
	}
	.cover-grid li { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
	.cover-option {
		min-height: 0;
		padding: 0;
		overflow: hidden;
		background: var(--bg);
		margin-bottom: 0.2rem;
	}
	.cover-option img { width: 100%; height: auto; }
	.cover-option:hover:not(:disabled),
	.cover-option:focus-visible { border-color: var(--link); outline: 1px solid var(--link); }
	.cover-option:disabled { opacity: 0.5; cursor: default; }
	.cover-caption {
		font-size: 11px;
		font-weight: 600;
		line-height: 1.3;
		display: -webkit-box;
		-webkit-line-clamp: 2;
		line-clamp: 2;
		-webkit-box-orient: vertical;
		overflow: hidden;
	}
	.cover-sub { font-size: 10px; color: var(--text-muted); line-height: 1.3; overflow-wrap: anywhere; }

	.cover-hint { font-size: 11px; color: var(--text-muted); margin-top: 0.4rem; }
	.cover-error { font-size: 12px; color: var(--danger); }
	.cover-upload {
		display: flex;
		flex-direction: column;
		gap: 0.3rem;
		margin-top: 0.7rem;
		font-size: 12px;
		color: var(--text-muted);
	}
	.cover-upload input { font-size: 12px; color: var(--text); }

	@media (max-width: 768px) and (orientation: portrait) {
		.cover-backdrop { padding: 0; }
		.cover-dialog { min-height: 100%; border: none; border-radius: 0; }
		.cover-grid { grid-template-columns: repeat(3, 1fr); }
	}
</style>
