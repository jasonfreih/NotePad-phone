<?php
/**
 * Notepad server storage API
 * -----------------------------------------------------------------------------
 * Drop this next to index.html on an Apache (or any PHP-capable) web server and
 * the notepad can keep its workspace on the server instead of in the browser.
 * Nothing here is required when index.html is opened straight from disk — the
 * page probes for this file and only switches on the option if it answers.
 *
 * Data lives in ./notepad-data/ :
 *   notepad.json          the workspace (same shape the folder backend writes)
 *   files/<note>/<file>   attachments, one subfolder per note
 *   backups/              the last few versions of notepad.json
 *
 * Actions (all under ?action=):
 *   ping    GET   – does the API work, is there data, is a key required
 *   load    GET   – the workspace JSON (or {} when nothing is stored yet)
 *   save    POST  – body is the workspace JSON; honours an X-Notepad-Rev guard
 *   upload  POST  – body is raw file bytes; ?folder=&name= ; returns its path
 *   file    GET   – ?path=<folder/file> streams an attachment back
 *
 * Optional access key: create notepad-config.php beside this file returning
 *   <?php return ['key' => 'something-long'];
 * and every request must then carry that value in an X-Notepad-Key header. The
 * page asks for it once and remembers it per browser.
 */

declare(strict_types=1);

const DATA_DIR_NAME  = 'notepad-data';
const NOTES_FILE     = 'notepad.json';
const REV_FILE       = 'notepad.rev';
const FILES_DIR_NAME = 'files';
const BACKUP_DIR     = 'backups';
const BACKUP_KEEP    = 8;
const BACKUP_MIN_INTERVAL = 300;    // seconds between kept snapshots
const MAX_JSON_BYTES = 134217728;   // 128 MB of workspace JSON
const MAX_FILE_BYTES = 268435456;   // 256 MB per attachment

// -----------------------------------------------------------------------------
// Plumbing
// -----------------------------------------------------------------------------

header('X-Content-Type-Options: nosniff');
header('Cache-Control: no-store, no-cache, must-revalidate');
header('Referrer-Policy: same-origin');

function fail(int $status, string $message, array $extra = []): void {
    http_response_code($status);
    header('Content-Type: application/json; charset=utf-8');
    echo json_encode(array_merge(['ok' => false, 'error' => $message], $extra));
    exit;
}

function send_json(array $payload): void {
    header('Content-Type: application/json; charset=utf-8');
    echo json_encode($payload);
    exit;
}

function config_value(string $name, string $default = ''): string {
    static $config = null;
    if ($config === null) {
        $file = __DIR__ . '/notepad-config.php';
        $config = is_file($file) ? (array) require $file : [];
    }
    $value = $config[$name] ?? getenv('NOTEPAD_' . strtoupper($name));
    return is_string($value) && $value !== '' ? $value : $default;
}

/** Reads a request header regardless of how the SAPI exposes it. */
function request_header(string $name): string {
    $key = 'HTTP_' . strtoupper(str_replace('-', '_', $name));
    if (isset($_SERVER[$key])) return (string) $_SERVER[$key];
    if (function_exists('getallheaders')) {
        foreach (getallheaders() as $header => $value) {
            if (strcasecmp($header, $name) === 0) return (string) $value;
        }
    }
    return '';
}

/**
 * When a key is configured every request must present it. Compared with
 * hash_equals so a wrong key can't be narrowed down by timing.
 */
function require_key(): void {
    $expected = config_value('key');
    if ($expected === '') return;
    $given = request_header('X-Notepad-Key');
    if ($given === '' || !hash_equals($expected, $given)) {
        fail(401, 'This notepad server needs an access key.', ['needsKey' => true]);
    }
}

/** Where the data lives — without creating anything (ping must stay read-only). */
function data_dir_path(): string {
    return __DIR__ . '/' . DATA_DIR_NAME;
}

function data_dir(): string {
    $dir = data_dir_path();
    if (!is_dir($dir) && !@mkdir($dir, 0775, true) && !is_dir($dir)) {
        fail(500, 'Could not create ' . DATA_DIR_NAME . '/. Give the web server write access to ' . __DIR__ . '.');
    }
    protect_dir($dir);
    return $dir;
}

/**
 * Notes and attachments are served through this script, which checks the access
 * key; without these files a web server would happily hand out notepad.json to
 * anyone who guessed the URL.
 *
 * Both Apache dialects are covered, each inside its own IfModule, because a
 * 2.4-only directive on a 2.2 server doesn't fail quietly — it takes the whole
 * directory down with a 500. (None of this applies if the vhost says
 * `AllowOverride None`; the page checks for that from the browser and says so.)
 */
function protect_dir(string $dir): void {
    $htaccess = $dir . '/.htaccess';
    if (!is_file($htaccess)) {
        @file_put_contents($htaccess,
            "<IfModule mod_authz_core.c>\n  Require all denied\n</IfModule>\n" .
            "<IfModule !mod_authz_core.c>\n  Order allow,deny\n  Deny from all\n</IfModule>\n");
    }
    $webconfig = $dir . '/web.config';
    if (!is_file($webconfig)) {
        @file_put_contents($webconfig,
            "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<configuration><system.webServer><security>" .
            "<authorization><deny users=\"*\" /></authorization></security></system.webServer></configuration>\n");
    }
}

function notes_path(): string { return data_dir() . '/' . NOTES_FILE; }
function rev_path(): string { return data_dir_path() . '/' . REV_FILE; }

function files_dir(bool $create = false): string {
    $dir = data_dir() . '/' . FILES_DIR_NAME;
    if (!is_dir($dir) && $create && !@mkdir($dir, 0775, true) && !is_dir($dir)) {
        fail(500, 'Could not create ' . DATA_DIR_NAME . '/' . FILES_DIR_NAME . '/.');
    }
    return $dir;
}

/**
 * The identity of the stored workspace. Sent back on load and quoted on save,
 * so two people with the same notepad open can't silently overwrite each other
 * — the second save is refused and the page offers to reload first.
 *
 * A fresh token is written beside the notes on every save rather than derived
 * from mtime and size: two saves in the same second that happen to produce the
 * same byte count would otherwise look identical, and that is exactly the case
 * a conflict check exists to catch.
 */
function notes_rev(): string {
    $notes = data_dir_path() . '/' . NOTES_FILE;
    if (!is_file($notes)) return '';
    $rev = @file_get_contents(rev_path());
    if (is_string($rev) && preg_match('/^[a-f0-9]{16,32}$/', trim($rev))) return trim($rev);
    clearstatcache(true, $notes);
    return substr(md5(filemtime($notes) . ':' . filesize($notes)), 0, 16);
}

function stamp_new_rev(): string {
    $rev = bin2hex(random_bytes(8));
    @file_put_contents(rev_path(), $rev);
    return $rev;
}

/** One path segment, made safe to sit in a folder name on any OS. */
function safe_segment(string $name, string $fallback = 'file'): string {
    $clean = preg_replace('/[\\\\\\/:*?"<>|]/', '_', $name);
    $clean = preg_replace('/[\x00-\x1f\x7f]/', '', (string) $clean);
    $clean = trim(preg_replace('/\s+/', ' ', (string) $clean));
    $clean = ltrim($clean, '.');                  // no dotfiles, no "..", no "."
    if ($clean === '') return $fallback;
    // Cut by characters, not bytes: half a multi-byte character is a filename
    // some filesystems (Windows especially) refuse outright.
    return function_exists('mb_substr') ? mb_substr($clean, 0, 90, 'UTF-8') : substr($clean, 0, 90);
}

/**
 * Is this a path segment we are willing to open? Deliberately a separate test
 * from safe_segment(): that one *shortens* names, and a stored file whose name
 * is longer than the cap is still perfectly legitimate to read back.
 */
function valid_segment(string $s): bool {
    if ($s === '' || $s === '.' || $s === '..' || strlen($s) > 200) return false;
    if ($s[0] === '.') return false;                                  // no dotfiles
    return !preg_match('/[\\\\\\/:*?"<>|\x00-\x1f\x7f]/', $s);
}

/**
 * Resolve a stored attachment path ("<note folder>/<file>", or a bare name for
 * attachments predating per-note folders) to a real path inside files/.
 * Rejects anything that climbs out, both by inspecting the segments and by
 * checking the resolved path afterwards.
 */
function resolve_stored_path(string $stored): string {
    $segments = array_values(array_filter(explode('/', str_replace('\\', '/', $stored)), 'strlen'));
    if (!$segments || count($segments) > 4) fail(400, 'Bad attachment path.');
    foreach ($segments as $segment) {
        if (!valid_segment($segment)) fail(400, 'Bad attachment path.');
    }
    $base = files_dir();
    $full = $base . '/' . implode('/', $segments);
    $real = realpath($full);
    $realBase = realpath($base);
    if ($real === false || $realBase === false || strpos($real, $realBase . DIRECTORY_SEPARATOR) !== 0) {
        fail(404, 'That attachment is not on the server.');
    }
    return $real;
}

/**
 * Read the request body, refusing anything oversized. A body shorter than the
 * declared length almost always means PHP's post_max_size cut it off, which is
 * worth saying plainly — a truncated save would otherwise be written as if it
 * were the whole workspace.
 */
function read_body(int $limit): string {
    $declared = (int) ($_SERVER['CONTENT_LENGTH'] ?? 0);
    if ($declared > $limit) {
        fail(413, 'That is larger than this server accepts (' . round($limit / 1048576) . ' MB).');
    }
    $body = file_get_contents('php://input', false, null, 0, $limit + 1);
    if ($body === false) fail(400, 'Could not read the request body.');
    if (strlen($body) > $limit) {
        fail(413, 'That is larger than this server accepts (' . round($limit / 1048576) . ' MB).');
    }
    if ($declared > 0 && strlen($body) < $declared) {
        fail(413, 'The upload was cut short by PHP. Raise post_max_size and upload_max_filesize in php.ini ' .
                  '(currently ' . ini_get('post_max_size') . ' / ' . ini_get('upload_max_filesize') . ').');
    }
    return $body;
}

/** Write via a temp file and rename, so a failed write can't shred the data. */
function write_atomic(string $path, string $contents): void {
    $tmp = $path . '.tmp' . bin2hex(random_bytes(4));
    $handle = @fopen($tmp, 'wb');
    if (!$handle) fail(500, 'Could not write to ' . DATA_DIR_NAME . '/. Check the web server has write permission.');
    $written = fwrite($handle, $contents);
    if ($written === false || $written !== strlen($contents)) {
        fclose($handle);
        @unlink($tmp);
        fail(500, 'Writing to disk failed — the server may be out of space.');
    }
    fflush($handle);
    fclose($handle);
    if (!@rename($tmp, $path)) {
        @unlink($tmp);
        fail(500, 'Could not replace ' . NOTES_FILE . '.');
    }
    @chmod($path, 0664);
}

/**
 * Keep the last few versions around; a bad client save shouldn't be final.
 * Rate-limited because the page saves on a 400ms debounce — copying the whole
 * workspace on every keystroke burst would be far more disk traffic than the
 * notes themselves, and eight copies of the last minute protect nothing.
 */
function rotate_backup(): void {
    $notes = notes_path();
    if (!is_file($notes) || filesize($notes) === 0) return;
    $dir = data_dir() . '/' . BACKUP_DIR;
    if (!is_dir($dir) && !@mkdir($dir, 0775, true) && !is_dir($dir)) return;
    $latest = 0;
    foreach (glob($dir . '/notepad-*.json') ?: [] as $file) $latest = max($latest, (int) filemtime($file));
    if ($latest && time() - $latest < BACKUP_MIN_INTERVAL) return;
    @copy($notes, $dir . '/notepad-' . gmdate('Ymd-His') . '.json');
    $existing = glob($dir . '/notepad-*.json') ?: [];
    if (count($existing) > BACKUP_KEEP) {
        sort($existing);
        foreach (array_slice($existing, 0, count($existing) - BACKUP_KEEP) as $old) @unlink($old);
    }
}

function require_post(): void {
    if (($_SERVER['REQUEST_METHOD'] ?? 'GET') !== 'POST') fail(405, 'This action needs a POST.');
}

// -----------------------------------------------------------------------------
// Actions
// -----------------------------------------------------------------------------

$action = isset($_GET['action']) ? (string) $_GET['action'] : 'ping';

if ($action === 'ping') {
    // Answered before the key check so the page can tell "no server here" from
    // "server here, needs a key" and ask for one instead of hiding the option.
    $expected = config_value('key');
    $given = request_header('X-Notepad-Key');
    $authed = $expected === '' || ($given !== '' && hash_equals($expected, $given));
    $notes = __DIR__ . '/' . DATA_DIR_NAME . '/' . NOTES_FILE;
    $savedAt = null;
    if ($authed && is_file($notes)) {
        $head = (string) file_get_contents($notes, false, null, 0, 400);
        if (preg_match('/"savedAt"\s*:\s*"([^"]{1,40})"/', $head, $m)) $savedAt = $m[1];
    }
    send_json([
        'ok'        => true,
        'api'       => 'notepad',
        'version'   => 1,
        'needsKey'  => $expected !== '',
        'authed'    => $authed,
        'hasData'   => $authed && is_file($notes) && filesize($notes) > 2,
        'bytes'     => $authed && is_file($notes) ? filesize($notes) : 0,
        'savedAt'   => $savedAt,
        'rev'       => $authed ? notes_rev() : '',
        'writable'  => is_writable(is_dir(__DIR__ . '/' . DATA_DIR_NAME) ? __DIR__ . '/' . DATA_DIR_NAME : __DIR__),
        'host'      => (string) ($_SERVER['HTTP_HOST'] ?? ''),
        'maxUpload' => MAX_FILE_BYTES,
    ]);
}

require_key();

if ($action === 'load') {
    $path = notes_path();
    header('Content-Type: application/json; charset=utf-8');
    header('X-Notepad-Rev: ' . notes_rev());
    if (!is_file($path)) { echo '{}'; exit; }
    readfile($path);
    exit;
}

if ($action === 'save') {
    require_post();
    $body = read_body(MAX_JSON_BYTES);
    if ($body === '') fail(400, 'Nothing to save.');
    $decoded = json_decode($body, true);
    if (!is_array($decoded)) fail(400, 'That is not valid workspace JSON, so it was not written.');

    // Guard against a second browser having saved since this one loaded. The
    // page decides what to do — reload the newer copy, or resend with force=1.
    $expectedRev = request_header('X-Notepad-Rev');
    $currentRev = notes_rev();
    if ($expectedRev !== '' && $currentRev !== '' && $expectedRev !== $currentRev && empty($_GET['force'])) {
        $head = (string) @file_get_contents(notes_path(), false, null, 0, 400);
        preg_match('/"savedAt"\s*:\s*"([^"]{1,40})"/', $head, $m);
        fail(409, 'The copy on the server changed since this page loaded it.', [
            'rev'      => $currentRev,
            'savedAt'  => $m[1] ?? null,   // when the server's copy was written
            'conflict' => true,
        ]);
    }

    rotate_backup();
    write_atomic(notes_path(), $body);
    send_json(['ok' => true, 'rev' => stamp_new_rev(), 'bytes' => strlen($body)]);
}

if ($action === 'upload') {
    require_post();
    $folder = safe_segment((string) ($_GET['folder'] ?? ''), '');
    $name   = safe_segment((string) ($_GET['name'] ?? 'file'), 'file');
    $bytes  = read_body(MAX_FILE_BYTES);

    $dir = files_dir(true);
    if ($folder !== '') {
        $dir .= '/' . $folder;
        if (!is_dir($dir) && !@mkdir($dir, 0775, true) && !is_dir($dir)) {
            fail(500, 'Could not create the attachment folder.');
        }
    }
    // Same collision-proofing the folder backend uses: keep the extension, make
    // the stem unique, and leave the name shown in the note untouched.
    $dot = strrpos($name, '.');
    $stem = $dot > 0 ? substr($name, 0, $dot) : $name;
    $ext  = $dot > 0 ? substr($name, $dot) : '';
    $stored = $stem . '-' . bin2hex(random_bytes(5)) . $ext;

    $target = $dir . '/' . $stored;
    if (@file_put_contents($target, $bytes) === false) {
        fail(500, 'Could not save the attachment. Check write permissions on ' . DATA_DIR_NAME . '/' . FILES_DIR_NAME . '/.');
    }
    @chmod($target, 0664);
    send_json(['ok' => true, 'path' => ($folder !== '' ? $folder . '/' : '') . $stored, 'bytes' => strlen($bytes)]);
}

if ($action === 'move') {
    // Renaming a note renames its attachment folder. Done here rather than by
    // re-uploading so a title change doesn't push every attached file back up
    // over the network.
    require_post();
    $from = resolve_stored_path((string) ($_GET['from'] ?? ''));
    $folder = safe_segment((string) ($_GET['folder'] ?? ''), '');
    $keep = !empty($_GET['keep']);          // another note still references it

    $base = files_dir(true);
    $destDir = $folder !== '' ? $base . '/' . $folder : $base;
    if (!is_dir($destDir) && !@mkdir($destDir, 0775, true) && !is_dir($destDir)) {
        fail(500, 'Could not create the attachment folder.');
    }
    $name = basename($from);
    $dest = $destDir . '/' . $name;
    if ($dest !== $from) {
        $moved = $keep ? @copy($from, $dest) : @rename($from, $dest);
        if (!$moved) fail(500, 'Could not move "' . $name . '" on the server.');
    }
    // Tidy up a folder the rename emptied. rmdir refuses non-empty ones, which
    // is exactly the wanted behaviour.
    $oldDir = dirname($from);
    if (!$keep && realpath($oldDir) !== realpath($base)) @rmdir($oldDir);
    send_json(['ok' => true, 'path' => ($folder !== '' ? $folder . '/' : '') . $name]);
}

if ($action === 'file') {
    $stored = (string) ($_GET['path'] ?? '');
    if ($stored === '') fail(400, 'No attachment named.');
    $real = resolve_stored_path($stored);
    $name = basename($real);
    // Always as a download: whatever is in there was uploaded by a user, and
    // nothing good comes of letting the browser render it on this origin.
    header('Content-Type: application/octet-stream');
    header('Content-Length: ' . filesize($real));
    header('Content-Disposition: attachment; filename="' . preg_replace('/["\\\\]/', '', $name) . '"');
    readfile($real);
    exit;
}

fail(400, 'Unknown action.');
