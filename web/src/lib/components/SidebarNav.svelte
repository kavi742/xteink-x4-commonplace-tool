<script lang="ts">
	import { NAV_GROUPS, countFor, groupFor, itemFor } from '$lib/nav';
	import type { NavGroup } from '$lib/nav';
	import type { NavCounts } from '$lib/api';

	let { pathname, counts }: { pathname: string; counts?: NavCounts } = $props();

	let currentGroup = $derived(groupFor(pathname));
	let current = $derived(itemFor(pathname));
</script>

{#snippet links(group: NavGroup)}
	<ul class="nav-links">
		{#each group.items as item (item.href)}
			{@const n = countFor(item, counts)}
			<li>
				<a
					href={item.href}
					class:active={item === current}
					aria-current={item === current ? 'page' : undefined}
					data-sveltekit-reload={item.reload ? true : undefined}
				>
					<span>{item.label}</span>
					{#if n !== null}
						<span class="nav-count" title={item.countOf ? `${n} ${item.countOf}` : undefined}>{n}</span>
					{/if}
				</a>
			</li>
		{/each}
	</ul>
{/snippet}

<nav aria-label="Main">
	{#each NAV_GROUPS as group (group.id)}
		{#if group.collapsed}
			<!-- Opens itself while one of its pages is showing, so the active link is never hidden. -->
			<details class="nav-group" open={currentGroup?.id === group.id}>
				<summary class="nav-group-label">{group.label}</summary>
				{@render links(group)}
			</details>
		{:else}
			<div class="nav-group">
				<p class="nav-group-label">{group.label}</p>
				{@render links(group)}
			</div>
		{/if}
	{/each}
</nav>

<style>
	.nav-group { margin-bottom: .6rem; }
	.nav-group :global(.nav-links a) { display: flex; justify-content: space-between; align-items: baseline; gap: .5rem; }
	.nav-count { font-size: 11px; font-weight: 400; color: var(--text-muted); font-variant-numeric: tabular-nums; }
	.nav-group :global(.nav-links) { margin-bottom: 0; }
	.nav-group-label {
		padding: 0 .5rem;
		margin-bottom: .15rem;
		font-size: 10px;
		font-weight: 700;
		text-transform: uppercase;
		letter-spacing: .1em;
		color: var(--text-muted);
	}
	summary.nav-group-label { cursor: pointer; list-style-position: inside; }
	summary.nav-group-label:hover { color: var(--text); }

	/* A phone on its side keeps the sidebar but has no height to spare for headings. */
	@media (max-height: 500px) and (orientation: landscape) {
		.nav-group { margin-bottom: 0; }
		p.nav-group-label { display: none; }
	}
</style>
