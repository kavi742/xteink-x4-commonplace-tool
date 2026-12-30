/**
 * The one list of destinations behind the desktop sidebar, the phone bottom
 * bar, the phone section tabs and the More page.
 *
 * The sidebar and the bottom bar used to be two hand-written lists. They
 * drifted: Clippings, Review, Aliases and Trash had no link on the phone at
 * all. Everything navigational now derives from NAV_GROUPS and NAV_TABS, and
 * nav.test.ts fails if a page route is added without a way to reach it.
 */

import type { NavCounts } from '$lib/api';

export type NavCountKey = keyof NavCounts;

export interface NavItem {
	href: string;
	label: string;
	/** Which count to show beside the link. */
	count?: NavCountKey;
	/** What that count is of, when it is not simply "how many": "due", "unmapped". */
	countOf?: string;
	/** Served by the backend rather than the SPA router, so it needs a full load. */
	reload?: boolean;
}

export interface NavGroup {
	id: string;
	label: string;
	items: NavItem[];
	/** Folded away in the sidebar until opened or visited. */
	collapsed?: boolean;
}

export interface NavTab {
	id: string;
	label: string;
	icon: string;
	href: string;
	/** Groups whose pages keep this tab lit. */
	owns: string[];
}

export const NAV_GROUPS: NavGroup[] = [
	{
		id: 'library',
		label: 'Library',
		items: [
			{ href: '/books', label: 'Books', count: 'books' },
			{ href: '/articles', label: 'Articles', count: 'articles' },
			{ href: '/tbr', label: 'TBR', count: 'tbr', countOf: 'to read' },
		],
	},
	{
		id: 'passages',
		label: 'Passages',
		items: [
			{ href: '/highlights', label: 'Highlights', count: 'highlights' },
			{ href: '/clippings', label: 'Clippings', count: 'clippings' },
			{ href: '/review', label: 'Review', count: 'review', countOf: 'due' },
		],
	},
	{
		id: 'activity',
		label: 'Activity',
		items: [
			{ href: '/log', label: 'Reading Log' },
			{ href: '/stats', label: 'Stats' },
			{ href: '/log/new', label: 'Log a paper book' },
		],
	},
	{
		id: 'maintenance',
		label: 'Maintenance',
		collapsed: true,
		items: [
			{ href: '/aliases', label: 'Aliases', count: 'aliases', countOf: 'unmapped' },
			{ href: '/trash', label: 'Trash', count: 'trash' },
			{ href: '/logs', label: 'Logs', reload: true },
		],
	},
];

// Five, the most a bottom bar should hold. Anything else is one tap further,
// through a section tab or the More page.
export const NAV_TABS: NavTab[] = [
	{ id: 'library', label: 'Library', icon: '◧', href: '/books', owns: ['library'] },
	{ id: 'passages', label: 'Passages', icon: '✦', href: '/highlights', owns: ['passages'] },
	{ id: 'log', label: 'Log', icon: '◈', href: '/log', owns: ['activity'] },
	{ id: 'search', label: 'Search', icon: '⌕', href: '/search', owns: [] },
	{ id: 'more', label: 'More', icon: '⋯', href: '/more', owns: ['maintenance'] },
];

/** True on `href` itself and on anything beneath it; `/logs` is not within `/log`. */
export function isWithin(pathname: string, href: string): boolean {
	return pathname === href || pathname.startsWith(href + '/');
}

/**
 * The one destination a path belongs to: the deepest item it sits within, so
 * `/log/new` lights "Log a paper book" and not "Reading Log" as well.
 */
export function itemFor(pathname: string): NavItem | null {
	const within = NAV_GROUPS.flatMap((g) => g.items).filter((i) => isWithin(pathname, i.href));
	return within.sort((a, b) => b.href.length - a.href.length)[0] ?? null;
}

/** The group a path belongs to, including pages beneath one of its items. */
export function groupFor(pathname: string): NavGroup | null {
	return NAV_GROUPS.find((g) => g.items.some((i) => isWithin(pathname, i.href))) ?? null;
}

/** The bottom-bar tab to light for a path. */
export function tabFor(pathname: string): NavTab | null {
	const group = groupFor(pathname);
	return (
		NAV_TABS.find((t) => isWithin(pathname, t.href)) ??
		NAV_TABS.find((t) => group !== null && t.owns.includes(group.id)) ??
		null
	);
}

/**
 * The sibling pages to offer as tabs at the top of a page on the phone.
 *
 * Only on a section's own landing pages: a book's detail page is a step down
 * from Books, not a sibling of Articles, so it gets none.
 */
export function sectionFor(pathname: string): NavGroup | null {
	const group = NAV_GROUPS.find((g) => g.items.some((i) => i.href === pathname));
	return group && group.items.length > 1 ? group : null;
}

/** What the More page lists: every destination the bottom bar does not open directly. */
export function moreGroups(): NavGroup[] {
	const direct = new Set(NAV_TABS.map((t) => t.href));
	return NAV_GROUPS.map((g) => ({ ...g, items: g.items.filter((i) => !direct.has(i.href)) })).filter(
		(g) => g.items.length > 0,
	);
}

/** The number to show beside a link, or null when there is nothing to show. */
export function countFor(item: NavItem, counts: NavCounts | undefined): number | null {
	const n = item.count ? counts?.[item.count] : undefined;
	return typeof n === 'number' && n > 0 ? n : null;
}
