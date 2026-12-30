import { api } from '$lib/api';
export async function load() {
	const [activity, stats] = await Promise.all([
		api.readingLog.activity().catch(() => null),
		api.readingLog.stats().catch(() => null),
	]);
	return { activity, stats };
}
