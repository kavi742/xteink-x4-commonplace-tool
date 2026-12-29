package com.xteink.commonplace;

import android.net.Uri;
import android.os.Bundle;
import android.util.Log;
import android.webkit.HttpAuthHandler;
import android.webkit.ValueCallback;
import android.webkit.WebView;
import android.widget.Toast;

import androidx.activity.result.ActivityResult;
import androidx.activity.result.ActivityResultLauncher;
import androidx.activity.result.IntentSenderRequest;
import androidx.activity.result.contract.ActivityResultContracts;
import androidx.core.content.FileProvider;

import com.getcapacitor.Bridge;
import com.getcapacitor.BridgeActivity;
import com.getcapacitor.BridgeWebChromeClient;
import com.getcapacitor.BridgeWebViewClient;
import com.google.android.gms.common.moduleinstall.ModuleInstall;
import com.google.android.gms.common.moduleinstall.ModuleInstallRequest;
import com.google.mlkit.vision.documentscanner.GmsDocumentScanner;
import com.google.mlkit.vision.documentscanner.GmsDocumentScannerOptions;
import com.google.mlkit.vision.documentscanner.GmsDocumentScanning;
import com.google.mlkit.vision.documentscanner.GmsDocumentScanningResult;

import java.io.File;
import java.util.Arrays;
import java.util.List;

public class MainActivity extends BridgeActivity {

    private static final String TAG = "PageScanner";

    private GmsDocumentScanner pageScanner;
    private ActivityResultLauncher<IntentSenderRequest> pageScanLauncher;
    // The web page's file input waiting for a scanned page. A WebView opens no
    // further file chooser until the previous one has been answered, so every
    // path out of a scan must call onReceiveValue, with null for "nothing".
    private ValueCallback<Uri[]> pendingPageScan;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        // Must be registered before the activity starts.
        pageScanLauncher = registerForActivityResult(
            new ActivityResultContracts.StartIntentSenderForResult(), this::onPageScanned);

        pageScanner = GmsDocumentScanning.getClient(new GmsDocumentScannerOptions.Builder()
            // The scanner's own crop tool then also works on a photo taken earlier.
            .setGalleryImportAllowed(true)
            // The form attaches one image per passage.
            .setPageLimit(1)
            .setResultFormats(GmsDocumentScannerOptions.RESULT_FORMAT_JPEG)
            // Crop and rotate, filters, and shadow/stain/finger removal.
            .setScannerMode(GmsDocumentScannerOptions.SCANNER_MODE_FULL)
            .build());
        // The scanner is downloaded by Google Play services on demand, and a
        // scan asked for before that finishes fails. Asking now means it is
        // there by the time "Take photo" is tapped, not on the second try.
        ModuleInstall.getClient(this)
            .installModules(ModuleInstallRequest.newBuilder().addApi(pageScanner).build())
            .addOnFailureListener(error -> Log.w(TAG, "Could not request the page scanner module", error));

        // NPM fronts the UI host with an HTTP Basic Auth Access List. A WebView
        // only applies credentials embedded in server.url to the MAIN frame — not
        // to subresources (/_app/* scripts, /api/* calls) — so those were 401'd
        // and the SPA never booted (black screen). Answer the Basic Auth challenge
        // for every request using the user:pass already in the configured URL;
        // the first success primes the WebView's per-origin credential cache so
        // subsequent asset + fetch requests carry Authorization automatically.
        Bridge bridge = getBridge();
        if (bridge != null) {
            final String[] creds = basicAuthFromUrl(bridge.getServerUrl());
            if (creds != null) {
                bridge.getWebView().setWebViewClient(new BridgeWebViewClient(bridge) {
                    @Override
                    public void onReceivedHttpAuthRequest(WebView view, HttpAuthHandler handler, String host, String realm) {
                        handler.proceed(creds[0], creds[1]);
                    }
                });
            }

            // "Take photo" on the Log reading page is a plain
            // <input type="file" capture>. Here it opens Google's document
            // scanner instead of the bare camera, so the page arrives cropped,
            // flattened and cleaned before the server runs OCR on it. Hooked at
            // the file chooser rather than through a Capacitor plugin because
            // the UI is loaded from the server: the web page needs no bridge,
            // and in an ordinary browser the same input still opens the camera.
            bridge.getWebView().setWebChromeClient(new BridgeWebChromeClient(bridge) {
                @Override
                public boolean onShowFileChooser(WebView webView, ValueCallback<Uri[]> callback, FileChooserParams params) {
                    List<String> accept = Arrays.asList(params.getAcceptTypes());
                    if (!params.isCaptureEnabled() || !accept.contains("image/*")) {
                        return super.onShowFileChooser(webView, callback, params);
                    }
                    scanPage(callback, () -> super.onShowFileChooser(webView, callback, params));
                    return true;
                }
            });
        }
    }

    /**
     * Open the document scanner for one page. Runs {@code fallback} (the plain
     * camera) when the scanner cannot start: no Google Play services, a device
     * under its memory floor, or its module not downloaded yet.
     */
    private void scanPage(ValueCallback<Uri[]> callback, Runnable fallback) {
        if (pendingPageScan != null) {
            pendingPageScan.onReceiveValue(null);
        }
        pendingPageScan = callback;

        pageScanner
            .getStartScanIntent(this)
            .addOnSuccessListener(intentSender ->
                pageScanLauncher.launch(new IntentSenderRequest.Builder(intentSender).build()))
            .addOnFailureListener(error -> {
                // Said out loud: a camera opening where a scanner was expected
                // otherwise looks like the feature is simply missing.
                Log.w(TAG, "Page scanner could not start, using the camera", error);
                Toast.makeText(this, "Page scanner not ready, using the camera", Toast.LENGTH_SHORT).show();
                pendingPageScan = null;
                fallback.run();
            });
    }

    private void onPageScanned(ActivityResult result) {
        ValueCallback<Uri[]> callback = pendingPageScan;
        pendingPageScan = null;
        if (callback == null) {
            return;
        }
        Uri[] picked = null;
        if (result.getResultCode() == RESULT_OK) {
            GmsDocumentScanningResult scan = GmsDocumentScanningResult.fromActivityResultIntent(result.getData());
            if (scan != null && scan.getPages() != null && !scan.getPages().isEmpty()) {
                picked = new Uri[] { shareable(scan.getPages().get(0).getImageUri()) };
            }
        }
        callback.onReceiveValue(picked);
    }

    /**
     * The scanner saves into this app's cache and returns a file:// URI. The
     * WebView is handed a content:// URI instead, as Capacitor does for its own
     * camera captures; the cache directory is already exposed in file_paths.xml.
     */
    private Uri shareable(Uri uri) {
        if (!"file".equals(uri.getScheme()) || uri.getPath() == null) {
            return uri;
        }
        try {
            return FileProvider.getUriForFile(this, getPackageName() + ".fileprovider", new File(uri.getPath()));
        } catch (IllegalArgumentException outsideSharedPaths) {
            return uri;
        }
    }

    /** [user, pass] from a URL's userinfo (user:pass@host), or null if absent. */
    private static String[] basicAuthFromUrl(String url) {
        if (url == null) return null;
        String userInfo = Uri.parse(url).getUserInfo();
        if (userInfo == null || !userInfo.contains(":")) return null;
        int i = userInfo.indexOf(':');
        return new String[] { userInfo.substring(0, i), userInfo.substring(i + 1) };
    }

    // Hardware Back walks the WebView history (SvelteKit client-side routes
    // included) instead of closing the app. Capacitor's BridgeActivity does not
    // handle Back itself, so without this every Back press finishes the activity.
    // Falls back to the default (exit) only when there is no page to go back to.
    @Override
    public void onBackPressed() {
        WebView webView = getBridge().getWebView();
        if (webView != null && webView.canGoBack()) {
            webView.goBack();
        } else {
            super.onBackPressed();
        }
    }
}
