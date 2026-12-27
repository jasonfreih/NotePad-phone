package com.jasonfreih.notepad;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.ContentResolver;
import android.content.Context;
import android.content.DialogInterface;
import android.content.Intent;
import android.content.UriPermission;
import android.database.Cursor;
import android.net.Uri;
import android.os.Bundle;
import android.provider.DocumentsContract;
import android.provider.DocumentsContract.Document;
import android.util.Base64;
import android.webkit.JavascriptInterface;
import android.webkit.JsPromptResult;
import android.webkit.JsResult;
import android.webkit.MimeTypeMap;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.EditText;
import android.widget.Toast;
import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileNotFoundException;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.HashMap;
import java.util.Locale;
import java.util.Map;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * Shows the notepad page from the app's own assets and gives it what a web page
 * can't have on Android: a folder or file it may read and write directly.
 * The page's side of this is assets/android.js.
 */
public class MainActivity extends Activity {
    // An address reserved for app content. Being https, the page may use storage
    // and the clipboard; every request for it is answered below, not online.
    private static final String HOST = "appassets.androidplatform.net";
    private static final String HOME = "https://" + HOST + "/index.html";
    private static final int PICK_FOLDER = 1, PICK_FILE = 2, SAVE_AS = 3, UPLOAD = 4;
    private static final int READ_WRITE = Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION;

    private WebView web;
    private ValueCallback<Uri[]> uploadCallback;
    private String pickRequest;
    private File saveAsSource;

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        web = new WebView(this);
        web.setBackgroundColor(0xFF181825);
        setContentView(web);
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setDatabaseEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(true);   // files picked with "Attach"
        web.addJavascriptInterface(new Bridge(), "NotepadNative");
        web.setWebViewClient(new Pages());
        web.setWebChromeClient(new Dialogs());
        web.loadUrl(HOME);
    }

    @Override protected void onDestroy() {
        web.destroy();
        super.onDestroy();
    }

    // Back closes an open note first (the page adds a history entry for it).
    @Override public void onBackPressed() {
        if (web.canGoBack()) web.goBack();
        else moveTaskToBack(true);
    }

    // ---- The page and its files ------------------------------------------------

    private class Pages extends WebViewClient {
        @Override public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
            Uri url = request.getUrl();
            if (!HOST.equals(url.getHost())) return null;
            String path = url.getPath();
            try {
                if ("/__doc".equals(path)) {
                    InputStream in = getContentResolver().openInputStream(Uri.parse(url.getQueryParameter("u")));
                    if (in == null) throw new FileNotFoundException();
                    return reply(200, "OK", "application/octet-stream", null, in);
                }
                String name = path == null || path.length() < 2 ? "index.html" : path.substring(1);
                String mime = mimeOf(name);
                return reply(200, "OK", mime, mime.startsWith("text/") ? "utf-8" : null, getAssets().open(name));
            } catch (Exception e) {
                return reply(404, "Not Found", "text/plain", "utf-8", new ByteArrayInputStream(new byte[0]));
            }
        }

        private WebResourceResponse reply(int code, String reason, String mime, String charset, InputStream body) {
            Map<String, String> headers = new HashMap<String, String>();
            headers.put("Cache-Control", "no-store");
            return new WebResourceResponse(mime, charset, code, reason, headers, body);
        }

        // Links go to the browser, mail app and so on, never into this window.
        @Override public boolean shouldOverrideUrlLoading(WebView view, String url) {
            if (url.startsWith("https://" + HOST + "/")) return false;
            openLink(url);
            return true;
        }
    }

    private void openLink(String url) {
        String scheme = Uri.parse(url).getScheme();
        if (scheme == null) return;
        scheme = scheme.toLowerCase(Locale.ROOT);
        if (!scheme.equals("https") && !scheme.equals("http") && !scheme.equals("mailto") && !scheme.equals("tel")) return;
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
        } catch (ActivityNotFoundException e) {
            say("No app on this phone can open that link.");
        }
    }

    private void say(final String text) {
        runOnUiThread(new Runnable() {
            @Override public void run() { Toast.makeText(MainActivity.this, text, Toast.LENGTH_LONG).show(); }
        });
    }

    static File sharedDir(Context context) {
        File dir = new File(context.getCacheDir(), "shared");
        dir.mkdirs();
        return dir;
    }

    static String mimeOf(String name) {
        int dot = name == null ? -1 : name.lastIndexOf('.');
        String ext = dot < 0 ? "" : name.substring(dot + 1).toLowerCase(Locale.ROOT);
        if (ext.equals("js")) return "text/javascript";
        if (ext.equals("json")) return "application/json";
        String mime = MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext);
        return mime == null ? "application/octet-stream" : mime;
    }

    // ---- alert, confirm, prompt and the file chooser -----------------------------

    private class Dialogs extends WebChromeClient {
        private void show(String message, EditText input, boolean cancellable, final JsResult result, final EditText answer) {
            AlertDialog.Builder box = new AlertDialog.Builder(MainActivity.this).setMessage(message);
            if (input != null) box.setView(input);
            box.setPositiveButton(android.R.string.ok, new DialogInterface.OnClickListener() {
                @Override public void onClick(DialogInterface d, int which) {
                    if (answer != null) ((JsPromptResult) result).confirm(answer.getText().toString());
                    else result.confirm();
                }
            });
            if (cancellable) {
                box.setNegativeButton(android.R.string.cancel, new DialogInterface.OnClickListener() {
                    @Override public void onClick(DialogInterface d, int which) { result.cancel(); }
                });
            }
            box.setOnCancelListener(new DialogInterface.OnCancelListener() {
                @Override public void onCancel(DialogInterface d) { result.cancel(); }
            });
            box.show();
        }

        @Override public boolean onJsAlert(WebView v, String url, String message, JsResult result) {
            show(message, null, false, result, null);
            return true;
        }

        @Override public boolean onJsConfirm(WebView v, String url, String message, JsResult result) {
            show(message, null, true, result, null);
            return true;
        }

        @Override public boolean onJsPrompt(WebView v, String url, String message, String value, JsPromptResult result) {
            EditText input = new EditText(MainActivity.this);
            input.setText(value);
            input.setSelectAllOnFocus(true);
            show(message, input, true, result, input);
            return true;
        }

        @Override public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> callback, FileChooserParams params) {
            if (uploadCallback != null) uploadCallback.onReceiveValue(null);
            uploadCallback = callback;
            Intent intent = new Intent(Intent.ACTION_GET_CONTENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*");
            if (!launch(intent, UPLOAD)) {
                uploadCallback = null;
                return false;
            }
            return true;
        }
    }

    private boolean launch(Intent intent, int request) {
        try {
            startActivityForResult(intent, request);
            return true;
        } catch (ActivityNotFoundException e) {
            say("This phone has no file picker that can do that.");
            return false;
        }
    }

    @Override protected void onActivityResult(int request, int code, Intent data) {
        Uri uri = code == RESULT_OK && data != null ? data.getData() : null;
        if (request == UPLOAD) {
            if (uploadCallback != null) uploadCallback.onReceiveValue(uri == null ? null : new Uri[] { uri });
            uploadCallback = null;
        } else if (request == SAVE_AS) {
            final File source = saveAsSource;
            saveAsSource = null;
            if (source == null) return;
            if (uri == null) { source.delete(); return; }
            final Uri target = uri;
            new Thread(new Runnable() {
                @Override public void run() {
                    try {
                        copy(new FileInputStream(source), getContentResolver().openOutputStream(target, "wt"));
                        say("Saved");
                    } catch (Exception e) {
                        say("Couldn't save the file: " + e.getMessage());
                    }
                    source.delete();
                }
            }).start();
        } else if (request == PICK_FOLDER || request == PICK_FILE) {
            String answer = "";
            if (uri != null) {
                try {
                    // Kept across restarts, so the folder is chosen only once.
                    getContentResolver().takePersistableUriPermission(uri, READ_WRITE);
                    boolean folder = request == PICK_FOLDER;
                    Uri doc = folder ? DocumentsContract.buildDocumentUriUsingTree(uri, DocumentsContract.getTreeDocumentId(uri)) : uri;
                    JSONObject info = describe(doc);
                    if (info != null) answer = info.put("grant", uri.toString()).put("single", !folder).toString();
                } catch (Exception e) {
                    say("That location can't be edited. Choose one in the phone's own storage.");
                }
            }
            String id = pickRequest;
            pickRequest = null;
            if (id != null) web.evaluateJavascript("notepadAndroid.picked(" + JSONObject.quote(id) + "," + JSONObject.quote(answer) + ")", null);
        }
    }

    // ---- Documents ---------------------------------------------------------------

    private static final String[] COLUMNS = {
        Document.COLUMN_DOCUMENT_ID, Document.COLUMN_DISPLAY_NAME, Document.COLUMN_MIME_TYPE,
        Document.COLUMN_SIZE, Document.COLUMN_LAST_MODIFIED };

    private static JSONObject row(Cursor c, Uri uri) throws JSONException {
        return new JSONObject().put("uri", uri.toString()).put("name", c.getString(1))
            .put("dir", Document.MIME_TYPE_DIR.equals(c.getString(2)))
            .put("size", c.isNull(3) ? 0 : c.getLong(3)).put("modified", c.isNull(4) ? 0 : c.getLong(4));
    }

    private JSONObject describe(Uri doc) throws JSONException {
        Cursor c = getContentResolver().query(doc, COLUMNS, null, null, null);
        if (c == null) return null;
        try {
            return c.moveToFirst() ? row(c, doc) : null;
        } finally {
            c.close();
        }
    }

    private Cursor children(Uri dir) {
        Uri list = DocumentsContract.buildChildDocumentsUriUsingTree(dir, DocumentsContract.getDocumentId(dir));
        return getContentResolver().query(list, COLUMNS, null, null, null);
    }

    private static void copy(InputStream in, OutputStream out) throws IOException {
        try {
            if (in == null || out == null) throw new IOException("the file can't be opened");
            byte[] buffer = new byte[65536];
            int n;
            while ((n = in.read(buffer)) > 0) out.write(buffer, 0, n);
            out.flush();
        } finally {
            if (in != null) in.close();
            if (out != null) out.close();
        }
    }

    /** Called from assets/android.js, on a background thread. Failures come back as {"error": …}. */
    private class Bridge {
        private String fail(Exception e) {
            String kind = e instanceof SecurityException ? "NotAllowedError"
                : e instanceof FileNotFoundException || e instanceof IllegalArgumentException ? "NotFoundError" : "UnknownError";
            try {
                return new JSONObject().put("error", kind).put("message", String.valueOf(e.getMessage())).toString();
            } catch (JSONException impossible) {
                return "{\"error\":\"UnknownError\"}";
            }
        }

        private String missing(String what) { return fail(new FileNotFoundException(what + " was not found")); }

        @JavascriptInterface public void pick(final String id, final boolean folder) {
            runOnUiThread(new Runnable() {
                @Override public void run() {
                    pickRequest = id;
                    Intent intent;
                    if (folder) intent = new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
                    else intent = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*");
                    intent.addFlags(READ_WRITE | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
                    if (!launch(intent, folder ? PICK_FOLDER : PICK_FILE)) {
                        pickRequest = null;
                        web.evaluateJavascript("notepadAndroid.picked(" + JSONObject.quote(id) + ",'')", null);
                    }
                }
            });
        }

        @JavascriptInterface public String remembered() {
            return getPreferences(MODE_PRIVATE).getString("location", "");
        }

        @JavascriptInterface public void remember(String location) {
            getPreferences(MODE_PRIVATE).edit().putString("location", location).commit();
        }

        @JavascriptInterface public boolean allowed(String grant) {
            for (UriPermission p : getContentResolver().getPersistedUriPermissions()) {
                if (p.getUri().toString().equals(grant) && p.isReadPermission() && p.isWritePermission()) return true;
            }
            return false;
        }

        @JavascriptInterface public String stat(String uri) {
            try {
                JSONObject info = describe(Uri.parse(uri));
                return info == null ? missing("The file") : info.toString();
            } catch (Exception e) {
                return fail(e);
            }
        }

        @JavascriptInterface public String find(String dir, String name) {
            try {
                Uri parent = Uri.parse(dir);
                Cursor c = children(parent);
                if (c == null) return fail(new IOException("The folder can't be read"));
                try {
                    while (c.moveToNext()) {
                        if (name.equals(c.getString(1))) {
                            return row(c, DocumentsContract.buildDocumentUriUsingTree(parent, c.getString(0))).toString();
                        }
                    }
                } finally {
                    c.close();
                }
                return missing(name);
            } catch (Exception e) {
                return fail(e);
            }
        }

        @JavascriptInterface public String create(String dir, String name, boolean folder) {
            try {
                Uri made = DocumentsContract.createDocument(getContentResolver(), Uri.parse(dir),
                    folder ? Document.MIME_TYPE_DIR : mimeOf(name), name);
                if (made == null) return fail(new IOException("Couldn't create " + name));
                return describe(made).toString();
            } catch (Exception e) {
                return fail(e);
            }
        }

        @JavascriptInterface public String remove(String uri, boolean folder) {
            try {
                Uri doc = Uri.parse(uri);
                if (folder) {   // like the browser, only ever removes an empty one
                    Cursor c = children(doc);
                    if (c == null) return fail(new IOException("The folder can't be read"));
                    try {
                        if (c.getCount() > 0) return fail(new IOException("The folder isn't empty"));
                    } finally {
                        c.close();
                    }
                }
                return DocumentsContract.deleteDocument(getContentResolver(), doc) ? "{}" : fail(new IOException("Couldn't delete it"));
            } catch (Exception e) {
                return fail(e);
            }
        }

        // Bytes arrive in pieces and are gathered in a private file first, so
        // notepad.json is only touched once everything to write is in hand.
        private File incoming(String id) { return new File(getCacheDir(), "in-" + id.replaceAll("[^a-z0-9]", "")); }

        @JavascriptInterface public String append(String id, String base64) {
            try {
                FileOutputStream out = new FileOutputStream(incoming(id), true);
                try { out.write(Base64.decode(base64, Base64.DEFAULT)); } finally { out.close(); }
                return "{}";
            } catch (Exception e) {
                return fail(e);
            }
        }

        @JavascriptInterface public String commit(String id, String uri) {
            File from = incoming(id);
            try {
                Uri doc = Uri.parse(uri);
                copy(new FileInputStream(from), getContentResolver().openOutputStream(doc, "wt"));
                JSONObject info = describe(doc);
                return info == null ? missing("The file") : info.toString();
            } catch (Exception e) {
                return fail(e);
            } finally {
                from.delete();
            }
        }

        @JavascriptInterface public void discard(String id) { incoming(id).delete(); }

        @JavascriptInterface public void saveAs(String id, final String name) {
            final File from = incoming(id);
            runOnUiThread(new Runnable() {
                @Override public void run() {
                    if (saveAsSource != null) saveAsSource.delete();
                    saveAsSource = from;
                    launch(new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                        .setType(mimeOf(name)).putExtra(Intent.EXTRA_TITLE, name), SAVE_AS);
                }
            });
        }

        @JavascriptInterface public void view(String id, String name, String type) {
            String mime = type == null || type.isEmpty() || type.equals("application/octet-stream") ? mimeOf(name) : type;
            if (name.lastIndexOf('.') < 0) {
                String ext = MimeTypeMap.getSingleton().getExtensionFromMimeType(mime);
                if (ext != null) name += "." + ext;
            }
            File[] old = sharedDir(MainActivity.this).listFiles();
            if (old != null) for (File f : old) if (f.lastModified() < System.currentTimeMillis() - 86400000L) f.delete();
            File target = new File(sharedDir(MainActivity.this), name.replaceAll("[/\\\\:*?\"<>|]", "_").replaceAll("^\\.+", "_"));
            target.delete();
            if (!incoming(id).renameTo(target)) { say("Couldn't open the file."); return; }
            final Uri uri = new Uri.Builder().scheme(ContentResolver.SCHEME_CONTENT)
                .authority("com.jasonfreih.notepad.files").appendPath(target.getName()).build();
            try {
                startActivity(new Intent(Intent.ACTION_VIEW).setDataAndType(uri, mime).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION));
            } catch (ActivityNotFoundException e) {
                say("No app on this phone can open this kind of file.");
            }
        }

        @JavascriptInterface public void openLink(final String url) {
            runOnUiThread(new Runnable() {
                @Override public void run() { MainActivity.this.openLink(url); }
            });
        }
    }
}
