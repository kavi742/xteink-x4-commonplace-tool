/**
 * Tests for the barcode scanner.
 *
 * The camera and the browser's BarcodeDetector are both faked. What matters
 * here is what the component does with them: report only a real ISBN, let go
 * of the camera afterwards, and say why when it cannot scan at all.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, cleanup, waitFor } from '@testing-library/svelte';
import BarcodeScanner from './BarcodeScanner.svelte';

const globals = globalThis as Record<string, unknown>;

function fakeCamera() {
	const track = { stop: vi.fn() };
	const getUserMedia = vi.fn(async () => ({ getTracks: () => [track] }));
	Object.defineProperty(navigator, 'mediaDevices', { value: { getUserMedia }, configurable: true });
	return { track, getUserMedia };
}

function fakeDetector(...frames: string[][]) {
	const detect = vi.fn(async () => (frames.shift() ?? []).map((rawValue) => ({ rawValue })));
	globals.BarcodeDetector = class {
		detect = detect;
	};
	return detect;
}

beforeEach(() => {
	vi.spyOn(HTMLMediaElement.prototype, 'play').mockResolvedValue(undefined);
});
afterEach(() => {
	cleanup();
	vi.restoreAllMocks();
	delete globals.BarcodeDetector;
	Reflect.deleteProperty(navigator, 'mediaDevices');
});

describe('BarcodeScanner', () => {
	it('reports the first real ISBN and releases the camera', async () => {
		const { track, getUserMedia } = fakeCamera();
		// A grocery barcode and a misread come first; neither is a book.
		fakeDetector(['4006381333931', '9780141439548'], ['9780141439549']);
		const onresult = vi.fn();
		render(BarcodeScanner, { props: { onresult, onclose: vi.fn() } });

		await waitFor(() => expect(onresult).toHaveBeenCalledWith('9780141439549'));

		expect(onresult).toHaveBeenCalledTimes(1);
		expect(track.stop).toHaveBeenCalled();
		expect(getUserMedia).toHaveBeenCalledWith(
			expect.objectContaining({ video: { facingMode: { ideal: 'environment' } } }),
		);
	});

	it('releases the camera when it is closed without a result', async () => {
		const { track } = fakeCamera();
		const detect = fakeDetector();
		const { unmount } = render(BarcodeScanner, { props: { onresult: vi.fn(), onclose: vi.fn() } });
		await waitFor(() => expect(detect).toHaveBeenCalled());

		unmount();

		expect(track.stop).toHaveBeenCalled();
	});

	it('says so when the browser cannot read barcodes, without opening the camera', async () => {
		const { getUserMedia } = fakeCamera();
		render(BarcodeScanner, { props: { onresult: vi.fn(), onclose: vi.fn() } });

		expect(await screen.findByRole('alert')).toHaveTextContent(/cannot read barcodes/i);
		expect(getUserMedia).not.toHaveBeenCalled();
	});

	it('explains a refused camera permission', async () => {
		fakeDetector();
		const getUserMedia = vi.fn(async () => {
			throw new DOMException('denied', 'NotAllowedError');
		});
		Object.defineProperty(navigator, 'mediaDevices', { value: { getUserMedia }, configurable: true });
		render(BarcodeScanner, { props: { onresult: vi.fn(), onclose: vi.fn() } });

		expect(await screen.findByRole('alert')).toHaveTextContent(/camera is blocked/i);
	});
});
