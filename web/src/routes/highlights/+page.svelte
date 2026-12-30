<script lang="ts">
	import { api } from '$lib/api';
	import ExportMenu from '$lib/components/ExportMenu.svelte';
	import HighlightEntry from '$lib/components/HighlightEntry.svelte';
	import PassageOfDay from '$lib/components/PassageOfDay.svelte';
	import { undo } from '$lib/undo.svelte';
	import type { HighlightWithMeta } from '$lib/api';

	let { data } = $props();
	let highlights = $state<HighlightWithMeta[]>(data.highlights);
	// Kept in local state so a delete updates the list without a page reload,
	// and resynced so an undo elsewhere in the app is reflected here.
	$effect(() => { highlights = data.highlights; });

	// Group by book
	let grouped = $derived.by(() => {
		const map = new Map<string, HighlightWithMeta[]>();
		for (const h of highlights) {
			const key = h.book_title || 'Unknown';
			if (!map.has(key)) map.set(key, []);
			map.get(key)!.push(h);
		}
		return [...map.entries()].sort((a, b) => a[0].localeCompare(b[0]));
	});

	async function remove(id: number) {
		const res = await api.highlights.delete(id);
		highlights = highlights.filter(h => h.id !== id);
		undo.offerToken(res.undo_token);
	}
</script>

<svelte:head><title>Highlights — xteink</title></svelte:head>

<h1 class="page-title">Highlights</h1>

<PassageOfDay item={data.passageOfDay} due={data.counts?.review ?? 0} />

{#if highlights.length === 0}
	<p class="empty">No highlights yet. Open a screenshot and select text to highlight.</p>
{:else}
	{#each grouped as [book, items]}
		<section class="passage-col" style="margin-bottom:2rem">
			<p class="date-heading group-heading">
				<a href="/books/{encodeURIComponent(book)}" style="color:inherit">{book}</a>
				<span class="group-count">({items.length})</span>
				<span class="group-tools">
					<ExportMenu slug={book} defaultInclude={['highlights']} />
				</span>
			</p>
			<div style="display:flex;flex-direction:column;gap:.5rem">
				{#each items as h (h.id)}
					<HighlightEntry
						highlight={h}
						siblings={items.map((x) => x.screenshot_id)}
						onDelete={() => remove(h.id)}
					/>
				{/each}
			</div>
		</section>
	{/each}
{/if}
