import type { ReadingActivityDay } from '$lib/api';

export interface HeatCell {
	date: string;
	pages: number;
	percent: number;
	/** 0 = nothing read, 1 to 4 = quarters of a busy day (the 90th percentile shown). */
	level: number;
}

export interface HeatWeek {
	/** Set on the first week that starts in a new month. */
	month: string | null;
	/** Monday first. Null for days after today. */
	cells: (HeatCell | null)[];
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

export function isoDate(d: Date): string {
	const pad = (n: number) => String(n).padStart(2, '0');
	return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

function parse(iso: string): Date {
	const [y, m, d] = iso.split('-').map(Number);
	return new Date(y, m - 1, d);
}

function addDays(d: Date, n: number): Date {
	return new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
}

/** Pages when any book has a page count, else percentage points: what a day's reading is measured in. */
export function measure(days: ReadingActivityDay[]): 'pages' | 'percent' {
	return days.some((d) => d.pages > 0) ? 'pages' : 'percent';
}

/**
 * The last `weeks` weeks as columns, ending with the week that holds `today`.
 *
 * Weeks start on Monday, matching the "this week" totals from the backend.
 */
export function heatmapWeeks(days: ReadingActivityDay[], today: string, weeks = 53): HeatWeek[] {
	const unit = measure(days);
	const byDate = new Map(days.map((d) => [d.date, d]));
	const end = parse(today);
	const monday = addDays(end, -((end.getDay() + 6) % 7));
	const first = addDays(monday, -7 * (weeks - 1));

	// Graded against a busy day rather than the busiest: the day a device first
	// syncs a half-read book counts hundreds of pages, and measured against that
	// every ordinary day would be the palest shade.
	const amounts = days
		.filter((d) => d.date >= isoDate(first) && d.date <= today && d[unit] > 0)
		.map((d) => d[unit])
		.sort((a, b) => a - b);
	const busy = amounts.length ? amounts[Math.ceil(amounts.length * 0.9) - 1] : 0;

	const out: HeatWeek[] = [];
	let lastMonth = -1;
	for (let w = 0; w < weeks; w++) {
		const start = addDays(first, w * 7);
		const cells: (HeatCell | null)[] = [];
		for (let i = 0; i < 7; i++) {
			const date = isoDate(addDays(start, i));
			if (date > today) {
				cells.push(null);
				continue;
			}
			const day = byDate.get(date);
			const amount = day ? day[unit] : 0;
			// A day that was read always shows, even when its amount rounds to nothing.
			const level = !day ? 0 : busy <= 0 ? 1 : Math.min(4, Math.max(1, Math.ceil((amount / busy) * 4)));
			cells.push({ date, pages: day?.pages ?? 0, percent: day?.percent ?? 0, level });
		}
		const month = start.getMonth() !== lastMonth ? MONTHS[start.getMonth()] : null;
		lastMonth = start.getMonth();
		out.push({ month, cells });
	}
	// A month that starts a week or two before the next one (the tail of last
	// December, at the left edge) has no room for its name.
	const labelled = out.flatMap((week, i) => (week.month ? [i] : []));
	labelled.forEach((i, n) => {
		if (n + 1 < labelled.length && labelled[n + 1] - i < 3) out[i].month = null;
	});
	return out;
}

/** The last `count` days ending today, oldest first, with the days nothing was read filled in. */
export function recentDays(days: ReadingActivityDay[], today: string, count: number): ReadingActivityDay[] {
	const byDate = new Map(days.map((d) => [d.date, d]));
	const end = parse(today);
	return Array.from({ length: count }, (_, i) => {
		const date = isoDate(addDays(end, i - (count - 1)));
		return byDate.get(date) ?? { date, pages: 0, percent: 0, books: 0 };
	});
}

export interface MonthTotal {
	month: string;
	pages: number;
	percent: number;
	days: number;
}

/** One row per month of `today`'s year, from the first month with any reading up to the current one. */
export function monthsOfYear(days: ReadingActivityDay[], today: string): MonthTotal[] {
	const year = today.slice(0, 4);
	const upTo = Number(today.slice(5, 7));
	const rows: MonthTotal[] = MONTHS.slice(0, upTo).map((month) => ({ month, pages: 0, percent: 0, days: 0 }));
	for (const d of days) {
		if (!d.date.startsWith(year)) continue;
		const row = rows[Number(d.date.slice(5, 7)) - 1];
		if (!row) continue;
		row.pages += d.pages;
		row.percent += d.percent;
		row.days += 1;
	}
	const first = rows.findIndex((row) => row.days > 0);
	return first < 0 ? [] : rows.slice(first);
}
