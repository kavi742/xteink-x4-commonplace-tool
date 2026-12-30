<script lang="ts">
	import ActivityHeatmap from '$lib/components/ActivityHeatmap.svelte';
	import { measure, monthsOfYear, recentDays } from '$lib/activity';

	let { data } = $props();
	let { activity, stats } = $derived(data);

	let unit = $derived(activity ? measure(activity.days) : 'pages');
	function amount(value: { pages: number; percent: number }): string {
		return unit === 'pages' ? value.pages.toLocaleString() : `${value.percent}%`;
	}

	let todayRead = $derived(
		activity?.days.find((d) => d.date === activity.today) ?? { pages: 0, percent: 0 }
	);

	const RECENT = 30;
	let recent = $derived(activity ? recentDays(activity.days, activity.today, RECENT) : []);
	let recentMax = $derived(Math.max(1, ...recent.map((d) => d[unit])));

	let months = $derived(activity ? monthsOfYear(activity.days, activity.today) : []);
	let monthMax = $derived(Math.max(1, ...months.map((m) => m[unit])));

	// The library names a book by its screenshot folder when it has one; use
	// that name so the link lands on the same page as its card does.
	function shelfTitle(book: { title: string; slug: string }): string {
		return data.books.find((b) => b.slug === book.slug)?.book_title ?? book.title;
	}

	function shortDate(iso: string): string {
		return new Date(iso + 'T00:00').toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
	}
</script>

<svelte:head><title>Stats — xteink</title></svelte:head>

<h1 class="page-title">Stats</h1>

{#if !activity}
	<p class="empty">Reading stats could not be loaded.</p>
{:else if activity.days.length === 0}
	<p class="empty">No reading yet. Stats appear once a device syncs progress or you log a page.</p>
{:else}
	<div class="tiles">
		<section class="tile-group">
			<p class="section-label">{unit === 'pages' ? 'Pages read' : 'Read'}</p>
			<div class="tile-row">
				<div class="tile"><span class="tile-num">{amount(todayRead)}</span><span class="tile-cap">today</span></div>
				<div class="tile"><span class="tile-num">{amount(activity.totals.week)}</span><span class="tile-cap">week</span></div>
				<div class="tile"><span class="tile-num">{amount(activity.totals.month)}</span><span class="tile-cap">month</span></div>
				<div class="tile"><span class="tile-num">{amount(activity.totals.year)}</span><span class="tile-cap">year</span></div>
				<div class="tile"><span class="tile-num">{amount(activity.totals.all_time)}</span><span class="tile-cap">all-time</span></div>
			</div>
		</section>
		<section class="tile-group">
			<p class="section-label">Streak</p>
			<div class="tile-row">
				<div class="tile"><span class="tile-num">{activity.streak.current}</span><span class="tile-cap">day{activity.streak.current === 1 ? '' : 's'} now</span></div>
				<div class="tile"><span class="tile-num">{activity.streak.longest}</span><span class="tile-cap">longest</span></div>
			</div>
		</section>
		<section class="tile-group">
			<p class="section-label">Days read</p>
			<div class="tile-row">
				<div class="tile"><span class="tile-num">{activity.totals.week.days}</span><span class="tile-cap">week</span></div>
				<div class="tile"><span class="tile-num">{activity.totals.month.days}</span><span class="tile-cap">month</span></div>
				<div class="tile"><span class="tile-num">{activity.totals.year.days}</span><span class="tile-cap">year</span></div>
			</div>
		</section>
		{#if stats}
			<section class="tile-group">
				<p class="section-label">Books</p>
				<div class="tile-row">
					<div class="tile"><span class="tile-num">{stats.books.in_progress}</span><span class="tile-cap">reading</span></div>
					<div class="tile"><span class="tile-num">{stats.books_read.year}</span><span class="tile-cap">finished this year</span></div>
					<div class="tile"><span class="tile-num">{stats.books_read.all_time}</span><span class="tile-cap">all-time</span></div>
				</div>
			</section>
		{/if}
	</div>

	<section class="block">
		<p class="section-label">Last twelve months</p>
		<ActivityHeatmap days={activity.days} today={activity.today} {unit} />
	</section>

	<section class="block">
		<p class="section-label">Last {RECENT} days</p>
		<div class="bars" role="img" aria-label="{unit === 'pages' ? 'Pages' : 'Percent'} read on each of the last {RECENT} days">
			{#each recent as day (day.date)}
				<span
					class="bar"
					class:none={day[unit] <= 0}
					style="height:{day[unit] > 0 ? Math.max(4, (day[unit] / recentMax) * 100) : 0}%"
					title="{shortDate(day.date)} · {amount(day)}{unit === 'pages' ? ' pages' : ''}"
				></span>
			{/each}
		</div>
		<div class="bars-axis"><span>{shortDate(recent[0].date)}</span><span>today</span></div>
	</section>

	<div class="pair">
		<section class="block">
			<p class="section-label">{activity.today.slice(0, 4)} by month</p>
			<table class="months">
				<tbody>
					{#each months as m (m.month)}
						<tr>
							<th scope="row">{m.month}</th>
							<td class="months-bar"><span style="width:{(m[unit] / monthMax) * 100}%"></span></td>
							<td class="months-num">{unit === 'pages' ? Math.round(m.pages).toLocaleString() : `${Math.round(m.percent * 10) / 10}%`}</td>
							<td class="months-days">{m.days} day{m.days === 1 ? '' : 's'}</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</section>

		{#if activity.top_books.length > 0}
			<section class="block">
				<p class="section-label">Most read this year</p>
				<ol class="top">
					{#each activity.top_books as book (book.slug)}
						{@const title = shelfTitle(book)}
						<li>
							<a href="/books/{encodeURIComponent(title)}">{title}</a>
							<span class="top-meta">
								{unit === 'pages' && book.pages > 0 ? `${book.pages.toLocaleString()} pages` : `${book.percent}%`}
								· {book.days} day{book.days === 1 ? '' : 's'}
							</span>
						</li>
					{/each}
				</ol>
			</section>
		{/if}
	</div>
{/if}

<style>
	.tiles {
		display: flex;
		flex-wrap: wrap;
		gap: 1.25rem 2.25rem;
		margin-bottom: 1.75rem;
		padding: 1rem 1.25rem;
		background: var(--bg-card);
		border: 1px solid var(--border);
		border-radius: 8px;
	}
	.tile-row { display: flex; flex-wrap: wrap; gap: .6rem 1.2rem; }
	.tile { display: flex; flex-direction: column; }
	.tile-num { font-size: 22px; font-weight: 700; line-height: 1.15; font-variant-numeric: tabular-nums; }
	.tile-cap { font-size: 10px; color: var(--text-muted); text-transform: uppercase; letter-spacing: .05em; }

	.block { margin-bottom: 1.75rem; min-width: 0; }
	.pair { display: grid; grid-template-columns: repeat(auto-fit, minmax(18rem, 1fr)); gap: 0 2.5rem; max-width: 60rem; }

	.bars { display: flex; align-items: flex-end; gap: 3px; height: 6rem; max-width: 40rem; border-bottom: 1px solid var(--border); }
	.bar { flex: 1; min-width: 0; background: var(--heat-3); border-radius: 2px 2px 0 0; }
	.bar.none { background: none; }
	.bars-axis { display: flex; justify-content: space-between; max-width: 40rem; margin-top: .25rem; font-size: 10px; color: var(--text-muted); }

	.months { width: 100%; border-collapse: collapse; font-size: 12px; }
	.months th { width: 2.5rem; text-align: left; font-weight: 400; color: var(--text-muted); padding: .2rem 0; }
	.months-bar { width: 100%; padding: .2rem .6rem .2rem 0; }
	.months-bar span { display: block; height: 8px; min-width: 0; border-radius: 2px; background: var(--heat-3); }
	.months-num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; padding-right: .75rem; }
	.months-days { color: var(--text-muted); white-space: nowrap; text-align: right; }

	.top { list-style: none; display: flex; flex-direction: column; }
	.top li { display: flex; justify-content: space-between; align-items: baseline; gap: 1rem; padding: .4rem 0; border-bottom: 1px solid var(--border); font-size: 13px; }
	.top a { min-width: 0; overflow-wrap: anywhere; }
	.top-meta { flex-shrink: 0; font-size: 12px; color: var(--text-muted); }
</style>
