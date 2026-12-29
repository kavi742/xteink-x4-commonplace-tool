<script lang="ts">
	import { sectionFor } from '$lib/nav';

	let { pathname }: { pathname: string } = $props();

	let section = $derived(sectionFor(pathname));
</script>

<!-- Phone only: the sidebar already lists a section's pages on wider screens. -->
{#if section}
	<nav class="section-tabs" aria-label={section.label}>
		{#each section.items as item (item.href)}
			<a
				href={item.href}
				class:active={item.href === pathname}
				aria-current={item.href === pathname ? 'page' : undefined}
				data-sveltekit-reload={item.reload ? true : undefined}
			>
				{item.label}
			</a>
		{/each}
	</nav>
{/if}

<style>
	.section-tabs { display: none; }

	@media (max-width: 768px) and (orientation: portrait) {
		.section-tabs {
			display: flex;
			gap: .4rem;
			margin-bottom: 1rem;
			overflow-x: auto;
			scrollbar-width: none;
		}
		.section-tabs a {
			flex-shrink: 0;
			display: flex;
			align-items: center;
			min-height: 40px;
			padding: 0 .9rem;
			border: 1px solid var(--border);
			border-radius: 999px;
			font-size: 14px;
			color: var(--text-muted);
		}
		.section-tabs a.active {
			background: var(--active-bg);
			border-color: var(--text-muted);
			color: var(--text);
			font-weight: 600;
		}
	}
</style>
