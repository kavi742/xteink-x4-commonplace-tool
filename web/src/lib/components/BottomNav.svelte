<script lang="ts">
	import { NAV_TABS, tabFor } from '$lib/nav';

	let { pathname }: { pathname: string } = $props();

	let current = $derived(tabFor(pathname));
</script>

<nav class="bottom-nav" aria-label="Main">
	{#each NAV_TABS as tab (tab.id)}
		<a
			href={tab.href}
			class:active={current?.id === tab.id}
			aria-current={current?.id === tab.id ? 'page' : undefined}
		>
			<span class="bottom-nav-icon" aria-hidden="true">{tab.icon}</span>
			<span>{tab.label}</span>
		</a>
	{/each}
</nav>
