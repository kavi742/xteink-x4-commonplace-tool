<script lang="ts">
	import StatusWidget from '$lib/components/StatusWidget.svelte';
	import { moreGroups } from '$lib/nav';

	const groups = moreGroups();
</script>

<svelte:head><title>More — xteink</title></svelte:head>

<h1 class="page-title">More</h1>

<StatusWidget />

{#each groups as group (group.id)}
	<section class="more-group">
		<p class="section-label">{group.label}</p>
		<ul>
			{#each group.items as item (item.href)}
				<li>
					<a href={item.href} data-sveltekit-reload={item.reload ? true : undefined}>
						<span>{item.label}</span>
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
		justify-content: space-between;
		min-height: 48px;
		padding: 0 .9rem;
		font-size: 15px;
		color: var(--text);
	}
	.more-group a:hover { background: var(--active-bg); }
	.more-chevron { color: var(--text-muted); font-size: 18px; }
</style>
