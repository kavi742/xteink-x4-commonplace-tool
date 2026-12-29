import { api } from '$lib/api';

export async function load({ url }) {
	const [paperBooks, entries, tbr] = await Promise.all([
		api.paper.books().catch(() => []),
		api.paper.entries().catch(() => []),
		api.tbr.list().catch(() => []),
	]);
	// /log/new?tbr=3 starts from a to-be-read row, ?book=Title from a book page.
	const tbrId = Number(url.searchParams.get('tbr'));
	return {
		paperBooks,
		entries,
		tbr,
		preset: {
			tbrId: Number.isInteger(tbrId) && tbrId > 0 ? tbrId : null,
			book: url.searchParams.get('book'),
		},
	};
}
