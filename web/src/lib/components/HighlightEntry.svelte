<script lang="ts">
	import { api } from '$lib/api';
	import { panel } from '$lib/panel.svelte';
	import type { HighlightWithMeta } from '$lib/api';

	let {
		highlight: h,
		siblings = [],
		onDelete,
	}: {
		highlight: HighlightWithMeta;
		/** Screenshot ids the panel can step through from here. */
		siblings?: number[];
		onDelete?: () => void;
	} = $props();
</script>

<div
	class="highlight-entry"
	onclick={() => panel.open(h.screenshot_id, siblings)}
	role="button"
	tabindex="0"
	onkeydown={(e) => e.key === 'Enter' && panel.open(h.screenshot_id, [])}
>
	<div class="highlight-thumb">
		{#if h.vault_png_path}
			<img src={api.screenshots.imageUrl(h.screenshot_id)} alt="" loading="lazy" />
		{/if}
	</div>
	<div class="highlight-body">
		<mark class="highlight-text">{h.selected_text}</mark>
		<p class="highlight-meta">{h.sync_date}</p>
	</div>
	{#if onDelete}
		<button
			class="highlight-del"
			onclick={(e) => { e.stopPropagation(); onDelete(); }}
			title="Remove"
		>×</button>
	{/if}
</div>

<style>
	.highlight-entry {
		display: flex;
		gap: .75rem;
		align-items: flex-start;
		background: var(--bg-card);
		border: 1px solid var(--border);
		border-radius: var(--radius);
		padding: .6rem;
		cursor: pointer;
	}
	.highlight-entry:hover { border-color: var(--text-muted); }
	.highlight-thumb {
		flex: 0 0 80px;
		height: 60px;
		overflow: hidden;
		border-radius: 2px;
		background: var(--bg-sidebar);
	}
	.highlight-thumb img { width: 100%; height: 100%; object-fit: cover; }
	.highlight-body { flex: 1; min-width: 0; }
	.highlight-text {
		display: block;
		max-width: var(--measure);
		font-family: var(--font-serif);
		font-size: 13px;
		line-height: 1.5;
		background: #eed49f;
		color: #24273a;
		padding: .15rem .3rem;
		border-radius: 2px;
	}
	.highlight-meta { font-size: 11px; color: var(--text-muted); margin-top: .3rem; }
	.highlight-del {
		border: none;
		background: none;
		color: var(--text-muted);
		font-size: 16px;
		line-height: 1;
		padding: 0 .2rem;
		cursor: pointer;
		align-self: center;
	}
</style>
