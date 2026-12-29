/**
 * ISBN validation for a scanned barcode or a typed number.
 *
 * The check digit matters for the scanner: a camera frame that is half a
 * barcode still decodes to thirteen digits often enough, and looking up a
 * misread would offer the reader the wrong book with full confidence.
 */

function isIsbn13(digits: string): boolean {
	// 978 and 979 are the book ranges of EAN-13; anything else is groceries.
	if (!/^97[89]\d{10}$/.test(digits)) return false;
	let sum = 0;
	for (let i = 0; i < 13; i++) sum += Number(digits[i]) * (i % 2 === 0 ? 1 : 3);
	return sum % 10 === 0;
}

function isIsbn10(chars: string): boolean {
	if (!/^\d{9}[\dX]$/.test(chars)) return false;
	let sum = 0;
	for (let i = 0; i < 10; i++) sum += (chars[i] === 'X' ? 10 : Number(chars[i])) * (10 - i);
	return sum % 11 === 0;
}

/** The ISBN with separators removed if `raw` is a valid ISBN-10 or ISBN-13, else null. */
export function normalizeIsbn(raw: string): string | null {
	const compact = (raw ?? '').replace(/[\s-]/g, '').toUpperCase();
	return isIsbn13(compact) || isIsbn10(compact) ? compact : null;
}
