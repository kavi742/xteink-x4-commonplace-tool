/**
 * Tests for the Stats page's date arithmetic.
 *
 * The heatmap is a grid of calendar days, so an off-by-one shows up as reading
 * drawn on the wrong weekday, or as today missing from the last column.
 */
import { describe, it, expect } from 'vitest';
import { heatmapWeeks, measure, monthsOfYear, recentDays } from '$lib/activity';
import type { ReadingActivityDay } from '$lib/api';

function day(date: string, pages: number, percent = pages / 2): ReadingActivityDay {
	return { date, pages, percent, books: 1 };
}

// 2026-12-29 is a Tuesday.
const TODAY = '2026-12-29';

describe('heatmapWeeks', () => {
	it('ends on the week holding today, Monday first, with later days left blank', () => {
		const weeks = heatmapWeeks([], TODAY, 3);

		expect(weeks).toHaveLength(3);
		expect(weeks[0].cells[0]?.date).toBe('2026-12-14');
		expect(weeks[2].cells.map((c) => c?.date ?? null)).toEqual([
			'2026-12-28', '2026-12-29', null, null, null, null, null,
		]);
	});

	it('grades each day in quarters, and shows a day whose amount rounds to nothing', () => {
		const weeks = heatmapWeeks(
			[day('2026-12-21', 80), day('2026-12-22', 10), day('2026-12-23', 0, 0)],
			TODAY,
			2,
		);
		expect(weeks[0].cells.map((c) => c?.level)).toEqual([4, 1, 1, 0, 0, 0, 0]);
	});

	it('does not let one outlying day flatten the rest', () => {
		// Nineteen ordinary days and the day a half-read book first synced.
		const ordinary = Array.from({ length: 19 }, (_, i) => day(`2026-12-${String(i + 1).padStart(2, '0')}`, 20 + i));
		const weeks = heatmapWeeks([...ordinary, day('2026-12-20', 400)], TODAY, 5);
		const level = (date: string) => weeks.flatMap((w) => w.cells).find((c) => c?.date === date)?.level;

		expect(level('2026-12-20')).toBe(4);
		expect(level('2026-12-19')).toBe(4);
		expect(level('2026-12-01')).toBe(3);
	});

	it('labels the first week of each month, unless the next label would run into it', () => {
		// The strip opens on the last two weeks of November: no room to name them.
		const weeks = heatmapWeeks([], TODAY, 6);
		expect(weeks.map((w) => w.month)).toEqual([null, null, 'Dec', null, null, null]);

		expect(heatmapWeeks([], TODAY, 9).map((w) => w.month).filter(Boolean)).toEqual(['Nov', 'Dec']);
	});
});

describe('measure', () => {
	it('falls back to percent when no book has a page count', () => {
		expect(measure([day('2026-12-01', 0, 4)])).toBe('percent');
		expect(measure([day('2026-12-01', 0, 4), day('2026-12-02', 12)])).toBe('pages');
	});
});

describe('recentDays', () => {
	it('fills in the days nothing was read', () => {
		const days = recentDays([day('2026-12-27', 30)], TODAY, 4);
		expect(days.map((d) => [d.date, d.pages])).toEqual([
			['2026-12-26', 0], ['2026-12-27', 30], ['2026-12-28', 0], ['2026-12-29', 0],
		]);
	});
});

describe('monthsOfYear', () => {
	it('totals this year only, from the first month read up to the current one', () => {
		const months = monthsOfYear(
			[day('2025-12-31', 99), day('2026-02-02', 10), day('2026-02-03', 5), day('2026-04-09', 7)],
			'2026-05-10',
		);
		expect(months.map((m) => [m.month, m.pages, m.days])).toEqual([
			['Feb', 15, 2], ['Mar', 0, 0], ['Apr', 7, 1], ['May', 0, 0],
		]);
	});
});
