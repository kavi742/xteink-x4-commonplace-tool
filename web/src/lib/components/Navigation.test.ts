/**
 * Tests for the three components that render the shared navigation model.
 */
import { describe, it, expect, afterEach } from 'vitest';
import { render, screen, cleanup } from '@testing-library/svelte';
import BottomNav from './BottomNav.svelte';
import SectionTabs from './SectionTabs.svelte';
import SidebarNav from './SidebarNav.svelte';

afterEach(cleanup);

describe('BottomNav', () => {
	it('shows five tabs and marks the one that owns the page', () => {
		render(BottomNav, { props: { pathname: '/review' } });

		expect(screen.getAllByRole('link').map((a) => a.textContent?.replace(/\s+/g, ' ').trim())).toEqual([
			'◧ Library', '✦ Passages', '◈ Log', '⌕ Search', '⋯ More',
		]);
		expect(screen.getByRole('link', { current: 'page' })).toHaveAttribute('href', '/highlights');
	});
});

describe('SectionTabs', () => {
	it('lists the sibling pages with the current one marked', () => {
		render(SectionTabs, { props: { pathname: '/clippings' } });

		expect(screen.getAllByRole('link').map((a) => a.getAttribute('href'))).toEqual([
			'/highlights', '/clippings', '/review',
		]);
		expect(screen.getByRole('link', { current: 'page' })).toHaveTextContent('Clippings');
	});

	it('renders nothing on a page that is not a section landing page', () => {
		const { container } = render(SectionTabs, { props: { pathname: '/books/Life-of-Pi' } });
		expect(container.querySelector('nav')).toBeNull();
	});
});

describe('SidebarNav', () => {
	it('keeps Maintenance folded until one of its pages is showing', () => {
		const { container, unmount } = render(SidebarNav, { props: { pathname: '/books/Life-of-Pi' } });
		expect(container.querySelector('details')).not.toHaveAttribute('open');
		expect(screen.getByRole('link', { current: 'page' })).toHaveTextContent('Books');
		unmount();

		const again = render(SidebarNav, { props: { pathname: '/trash' } });
		expect(again.container.querySelector('details')).toHaveAttribute('open');
	});

	it('marks one link as current on a page nested under another', () => {
		render(SidebarNav, { props: { pathname: '/log/new' } });
		expect(screen.getAllByRole('link', { current: 'page' }).map((a) => a.textContent?.trim())).toEqual([
			'Log a paper book',
		]);
	});

	it('sends the server log viewer through a full page load', () => {
		const { container } = render(SidebarNav, { props: { pathname: '/books' } });
		const logs = container.querySelector('a[href="/logs"]');
		expect(logs).toHaveAttribute('data-sveltekit-reload');
		expect(container.querySelector('a[href="/log"]')).not.toHaveAttribute('data-sveltekit-reload');
	});
});
