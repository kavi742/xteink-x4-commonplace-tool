<script lang="ts">
	import { panel } from '$lib/panel.svelte';
	import type { ReviewItem } from '$lib/api';

	let { item, due = 0 }: { item: ReviewItem | null; due?: number } = $props();

	let bookHref = $derived(
		item?.book_title ? `/books/${encodeURIComponent(item.book_title)}` : '/books'
	);
</script>

{#if item || due > 0}
	<section class="potd">
		{#if item}
			<p class="section-label">Passage of the day</p>
			<blockquote class="potd-text">{item.text}</blockquote>
			<p class="potd-meta">
				<a href={bookHref}>{item.book_title || 'Unmapped book'}</a>
				{#if item.date}<span>· {item.date}</span>{/if}
				{#if item.screenshot_id !== null}
					<button class="potd-open" type="button" onclick={() => panel.open(item.screenshot_id as number, [])}>
						Open page
					</button>
				{/if}
			</p>
		{/if}
		{#if due > 0}
			<a class="potd-review" href="/review">
				<span>Review {due} passage{due === 1 ? '' : 's'} due today</span>
				<span aria-hidden="true">→</span>
			</a>
		{/if}
	</section>
{/if}

<style>
	.potd {
		max-width: var(--passage-col);
		margin-bottom: 2rem;
		padding: 1rem 1.1rem;
		border: 1px solid var(--border);
		border-left: 3px solid var(--mark-stroke);
		border-radius: var(--radius);
		background: var(--bg-card);
	}
	.potd-text {
		max-width: var(--measure);
		font-family: var(--font-serif);
		font-size: 16px;
		line-height: 1.65;
		white-space: pre-wrap;
		/* A clipping can run to a page; the rest is one tap away. */
		display: -webkit-box;
		-webkit-line-clamp: 10;
		line-clamp: 10;
		-webkit-box-orient: vertical;
		overflow: hidden;
	}
	.potd-meta {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: .4rem;
		margin-top: .7rem;
		font-size: 12px;
		color: var(--text-muted);
	}
	.potd-open { margin-left: auto; font-size: 12px; padding: .2rem .55rem; min-height: 0; }
	.potd-review {
		display: flex;
		justify-content: space-between;
		gap: .75rem;
		margin-top: .9rem;
		padding-top: .75rem;
		border-top: 1px solid var(--border);
		font-size: 13px;
		font-weight: 600;
	}
	.potd-review:first-child { margin-top: 0; padding-top: 0; border-top: none; }
</style>
