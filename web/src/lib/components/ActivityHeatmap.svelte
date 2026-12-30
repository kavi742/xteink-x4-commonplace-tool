<script lang="ts">
	import { heatmapWeeks } from '$lib/activity';
	import type { ReadingActivityDay } from '$lib/api';

	let {
		days,
		today,
		unit,
	}: { days: ReadingActivityDay[]; today: string; unit: 'pages' | 'percent' } = $props();

	let weeks = $derived(heatmapWeeks(days, today));

	function tip(cell: { date: string; pages: number; percent: number; level: number }): string {
		const label = new Date(cell.date + 'T00:00').toLocaleDateString(undefined, {
			weekday: 'short', month: 'short', day: 'numeric', year: 'numeric',
		});
		if (cell.level === 0) return `${label} · nothing read`;
		return unit === 'pages'
			? `${label} · ${cell.pages} page${cell.pages === 1 ? '' : 's'}`
			: `${label} · ${cell.percent}%`;
	}
</script>

<div class="heat">
	<div class="heat-grid" role="img" aria-label="Reading on each day of the last twelve months">
		{#each weeks as week}
			<div class="heat-week">
				<span class="heat-month">{week.month ?? ''}</span>
				{#each week.cells as cell}
					{#if cell}
						<span class="heat-cell l{cell.level}" title={tip(cell)}></span>
					{:else}
						<span class="heat-cell blank"></span>
					{/if}
				{/each}
			</div>
		{/each}
	</div>
</div>
<div class="heat-legend" aria-hidden="true">
	<span>Less</span>
	{#each [0, 1, 2, 3, 4] as level}<span class="heat-cell l{level}"></span>{/each}
	<span>More</span>
</div>

<style>
	/* A year is wider than a phone. Reversing the row puts the scroll origin at
	   the right, so the strip opens on the recent end, where today is, without
	   script and whatever the zoom. */
	.heat { display: flex; flex-direction: row-reverse; overflow-x: auto; padding-bottom: .3rem; scrollbar-width: thin; }
	.heat-grid { display: flex; gap: 3px; flex: 0 0 auto; margin-right: auto; }
	.heat-week { display: flex; flex-direction: column; gap: 3px; }
	.heat-month { height: 14px; width: 12px; font-size: 10px; line-height: 14px; color: var(--text-muted); white-space: nowrap; overflow: visible; }
	.heat-cell { display: block; width: 12px; height: 12px; border-radius: 2px; background: var(--heat-0); }
	.heat-cell.blank { background: transparent; }
	.heat-cell.l1 { background: var(--heat-1); }
	.heat-cell.l2 { background: var(--heat-2); }
	.heat-cell.l3 { background: var(--heat-3); }
	.heat-cell.l4 { background: var(--heat-4); }
	.heat-legend { display: flex; align-items: center; gap: 3px; margin-top: .5rem; font-size: 10px; color: var(--text-muted); }
	.heat-legend .heat-cell { width: 10px; height: 10px; }
</style>
