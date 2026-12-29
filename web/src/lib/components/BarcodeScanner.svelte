<script lang="ts">
	import { onMount } from 'svelte';
	import { normalizeIsbn } from '$lib/isbn';

	let {
		onresult,
		onclose,
	}: {
		onresult: (isbn: string) => void;
		onclose: () => void;
	} = $props();

	// Not in TypeScript's DOM types yet: Chrome on Android and the Android
	// WebView ship it, most desktop browsers do not.
	type Detector = { detect(source: HTMLVideoElement): Promise<{ rawValue: string }[]> };
	type DetectorClass = new (options: { formats: string[] }) => Detector;

	const SCAN_INTERVAL_MS = 250;

	let video = $state<HTMLVideoElement | null>(null);
	let problem = $state<string | null>(null);
	let ready = $state(false);

	onMount(() => {
		let stream: MediaStream | null = null;
		let timer: ReturnType<typeof setTimeout> | undefined;
		let stopped = false;

		// The camera light stays on until every track is stopped, so this runs
		// on a result, on close and on unmount alike.
		const stop = () => {
			stopped = true;
			clearTimeout(timer);
			stream?.getTracks().forEach((track) => track.stop());
		};

		(async () => {
			const BarcodeDetector = (globalThis as { BarcodeDetector?: DetectorClass }).BarcodeDetector;
			if (!BarcodeDetector) {
				problem = 'This browser cannot read barcodes. Type the ISBN instead.';
				return;
			}
			if (!navigator.mediaDevices?.getUserMedia) {
				problem = 'The camera is only available over https.';
				return;
			}
			try {
				stream = await navigator.mediaDevices.getUserMedia({
					video: { facingMode: { ideal: 'environment' } },
					audio: false,
				});
			} catch (e) {
				problem =
					e instanceof DOMException && e.name === 'NotAllowedError'
						? 'The camera is blocked. Allow it for this app, or install the app build that includes the scanner.'
						: 'No camera could be opened.';
				return;
			}
			if (stopped || !video) return stop();

			video.srcObject = stream;
			try {
				await video.play();
			} catch {
				// Autoplay refused; the frames still arrive once the reader taps.
			}
			ready = true;

			const detector = new BarcodeDetector({ formats: ['ean_13'] });
			const scan = async () => {
				if (stopped || !video) return;
				try {
					for (const code of await detector.detect(video)) {
						const isbn = normalizeIsbn(code.rawValue);
						if (isbn) {
							stop();
							onresult(isbn);
							return;
						}
					}
				} catch {
					// A frame that is not ready yet; the next one will be.
				}
				timer = setTimeout(scan, SCAN_INTERVAL_MS);
			};
			scan();
		})();

		const onKeydown = (event: KeyboardEvent) => {
			if (event.key === 'Escape') onclose();
		};
		document.addEventListener('keydown', onKeydown);
		return () => {
			stop();
			document.removeEventListener('keydown', onKeydown);
		};
	});
</script>

<div class="scan" role="dialog" aria-modal="true" aria-label="Scan a book's barcode">
	<div class="scan-head">
		<p class="scan-title">Scan the barcode on the back cover</p>
		<button type="button" onclick={onclose}>Cancel</button>
	</div>

	{#if problem}
		<p class="scan-problem" role="alert">{problem}</p>
	{:else}
		<div class="scan-view">
			<!-- svelte-ignore a11y_media_has_caption -->
			<video bind:this={video} playsinline muted></video>
			<div class="scan-guide" aria-hidden="true"></div>
		</div>
		<p class="scan-hint" role="status">
			{ready ? 'Hold the ISBN barcode inside the frame.' : 'Starting the camera…'}
		</p>
	{/if}
</div>

<style>
	.scan {
		position: fixed;
		inset: 0;
		z-index: 400;
		display: flex;
		flex-direction: column;
		gap: 0.75rem;
		padding: 1rem;
		background: var(--bg);
	}
	.scan-head { display: flex; align-items: center; justify-content: space-between; gap: 1rem; }
	.scan-title { font-size: 15px; font-weight: 700; }
	.scan-view {
		position: relative;
		flex: 1;
		min-height: 0;
		overflow: hidden;
		border: 1px solid var(--border);
		border-radius: var(--radius);
		background: #000;
	}
	.scan-view video { width: 100%; height: 100%; object-fit: cover; }
	.scan-guide {
		position: absolute;
		inset: 35% 8%;
		border: 2px solid var(--link);
		border-radius: var(--radius);
		box-shadow: 0 0 0 100vmax oklch(0% 0 0 / 0.35);
	}
	.scan-hint { font-size: 13px; color: var(--text-muted); text-align: center; }
	.scan-problem { font-size: 14px; color: var(--danger); padding: 2rem 0; }
</style>
