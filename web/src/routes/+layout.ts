export const ssr = false;
export const prerender = false;

import { api } from '$lib/api';
import type { NavCounts } from '$lib/api';

export async function load() {
	const [books, served] = await Promise.all([
		api.books.list().catch(() => []),
		api.navCounts().catch((): NavCounts => ({})),
	]);
	// The book list is already here, so its two counts need no second query.
	const counts: NavCounts = {
		...served,
		books: books.filter((b) => b.kind === 'book').length,
		articles: books.find((b) => b.kind === 'articles')?.article_count ?? 0,
	};
	return { books, counts };
}
