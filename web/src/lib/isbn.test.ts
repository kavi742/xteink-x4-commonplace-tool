import { describe, it, expect } from 'vitest';
import { normalizeIsbn } from '$lib/isbn';

describe('normalizeIsbn', () => {
	it('accepts a book barcode and strips the separators', () => {
		expect(normalizeIsbn('9780141439549')).toBe('9780141439549');
		expect(normalizeIsbn(' 978-0-14-143954-9 ')).toBe('9780141439549');
	});

	it('accepts an ISBN-10, including an X check digit', () => {
		expect(normalizeIsbn('0-14-143954-8')).toBe('0141439548');
		expect(normalizeIsbn('080442957x')).toBe('080442957X');
	});

	it('refuses a misread whose check digit is wrong', () => {
		expect(normalizeIsbn('9780141439548')).toBeNull();
		expect(normalizeIsbn('0141439544')).toBeNull();
	});

	it('refuses a valid barcode that is not a book', () => {
		// A well-formed EAN-13 outside the 978/979 ranges: a grocery item.
		expect(normalizeIsbn('4006381333931')).toBeNull();
	});

	it('refuses a title', () => {
		expect(normalizeIsbn('Middlemarch')).toBeNull();
		expect(normalizeIsbn('')).toBeNull();
	});
});
