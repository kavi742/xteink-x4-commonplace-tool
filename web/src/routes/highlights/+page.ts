import { api } from '$lib/api';
export async function load() {
	// The random strategy is seeded with the date when no seed is given, so
	// one pick from it is the same passage all day.
	const [highlights, daily] = await Promise.all([
		api.highlights.listAll(200).catch(() => []),
		api.review({ strategy: 'random', limit: 1 }).catch(() => null),
	]);
	return { highlights, passageOfDay: daily?.items[0] ?? null };
}
