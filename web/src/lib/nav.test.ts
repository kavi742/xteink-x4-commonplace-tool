/**
 * Tests for the shared navigation model.
 *
 * The sidebar and the phone bar were once separate lists, and four pages ended
 * up with no link on the phone. The first test is the guard against that: it
 * reads the route folders from disk, so adding a page without a way to reach
 * it fails here rather than going unnoticed.
 */
import { describe, it, expect } from 'vitest';
import { NAV_GROUPS, NAV_TABS, groupFor, itemFor, moreGroups, sectionFor, tabFor } from '$lib/nav';

const pageRoutes = Object.keys(import.meta.glob('/src/routes/*/+page.svelte')).map(
	(file) => '/' + file.split('/')[3],
);

describe('navigation model', () => {
	it('gives every page route a link on both the phone and the desktop', () => {
		expect(pageRoutes.length).toBeGreaterThan(5);

		const tabs = NAV_TABS.map((t) => t.href);
		const onMore = moreGroups().flatMap((g) => g.items.map((i) => i.href));
		const inSidebar = NAV_GROUPS.flatMap((g) => g.items.map((i) => i.href));

		for (const route of pageRoutes) {
			expect([...tabs, ...onMore], `${route} on the phone`).toContain(route);
			// Search is the sidebar's search box and More is the phone's overflow page.
			if (route !== '/search' && route !== '/more') {
				expect(inSidebar, `${route} in the sidebar`).toContain(route);
			}
		}
	});

	it('keeps the bottom bar to five tabs and lists each destination once', () => {
		expect(NAV_TABS).toHaveLength(5);
		const hrefs = NAV_GROUPS.flatMap((g) => g.items.map((i) => i.href));
		expect(new Set(hrefs).size).toBe(hrefs.length);
	});

	it('lights the tab that owns the current page', () => {
		expect(tabFor('/books')?.id).toBe('library');
		expect(tabFor('/books/Life-of-Pi')?.id).toBe('library');
		expect(tabFor('/tbr')?.id).toBe('library');
		expect(tabFor('/review')?.id).toBe('passages');
		expect(tabFor('/search')?.id).toBe('search');
		expect(tabFor('/trash')?.id).toBe('more');
		expect(tabFor('/more')?.id).toBe('more');
	});

	it('lights only the deepest destination a path sits within', () => {
		expect(itemFor('/log/new')?.href).toBe('/log/new');
		expect(itemFor('/log')?.href).toBe('/log');
		expect(tabFor('/log/new')?.id).toBe('log');
		expect(itemFor('/books/Life-of-Pi')?.href).toBe('/books');
	});

	it('does not mistake the server log viewer for the reading log', () => {
		expect(tabFor('/log')?.id).toBe('log');
		expect(tabFor('/logs')?.id).toBe('more');
		expect(groupFor('/logs')?.id).toBe('maintenance');
	});

	it('offers sibling tabs on a section landing page only', () => {
		expect(sectionFor('/clippings')?.items.map((i) => i.label)).toEqual([
			'Highlights', 'Clippings', 'Review',
		]);
		// A book page is a step down from Books, not a sibling of Articles.
		expect(sectionFor('/books/Life-of-Pi')).toBeNull();
		// Logging a paper book sits beside the log it adds to, on both pages.
		expect(sectionFor('/log')?.items.map((i) => i.href)).toEqual(['/log', '/stats', '/log/new']);
		expect(sectionFor('/log/new')?.id).toBe('activity');
	});

	it('puts on More exactly what the bar does not open directly', () => {
		const labels = moreGroups().flatMap((g) => g.items.map((i) => i.label));
		expect(labels).toEqual([
			'Articles', 'TBR', 'Clippings', 'Review', 'Stats', 'Log a paper book', 'Aliases', 'Trash', 'Logs',
		]);
	});
});
