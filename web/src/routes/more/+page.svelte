<script lang="ts">
	import { page } from '$app/state';
	import StatusWidget from '$lib/components/StatusWidget.svelte';
	import { countFor, moreGroups } from '$lib/nav';

	const groups = moreGroups();
	// Loaded once by the layout, for the sidebar and for this page.
	let counts = $derived(page.data.counts);
</script>

<svelte:head><title>More — xteink</title></svelte:head>

<h1 class="page-title">More</h1>

<StatusWidget />

{#each groups as group (group.id)}
	<section class="more-group">
		<p class="section-label">{group.label}</p>
		<ul>
			{#each group.items as item (item.href)}
				{@const n = countFor(item, counts)}
				<li>
					<a href={item.href} data-sveltekit-reload={item.reload ? true : undefined}>
						<span class="more-label">{item.label}</span>
						{#if n !== null}
							<span class="more-count">{n}{item.countOf ? ` ${item.countOf}` : ''}</span>
						{/if}
						<span class="more-chevron" aria-hidden="true">›</span>
					</a>
				</li>
			{/each}
		</ul>
	</section>
{/each}

<style>
	.more-group { max-width: 32rem; margin-bottom: 1.5rem; }
	.more-group ul {
		list-style: none;
		border: 1px solid var(--border);
		border-radius: var(--radius);
		background: var(--bg-card);
		overflow: hidden;
	}
	.more-group li + li { border-top: 1px solid var(--border); }
	.more-group a {
		display: flex;
		align-items: center;
		gap: .6rem;
		min-height: 48px;
		padding: 0 .9rem;
		font-size: 15px;
		color: var(--text);
	}
	.more-group a:hover { background: var(--active-bg); }
	.more-label { flex: 1; }
	.more-count { font-size: 13px; color: var(--text-muted); font-variant-numeric: tabular-nums; }
	.more-chevron { color: var(--text-muted); font-size: 18px; }
</style>
