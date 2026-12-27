# Running the notepad from a web server

`index.html` works four ways, and you pick which with the storage button at the
bottom of the sidebar:

| Where data goes | Needs | Good for |
| --- | --- | --- |
| 💻 **This browser** | nothing | opening `index.html` straight from disk |
| 📁 **A folder on this computer** | Chrome or Edge | one machine, own backups, large attachments |
| ☁ **This web server** | the page served over http(s) + `api.php` + PHP | several machines or people sharing one notepad |
| ☁ **OneDrive** | the page served over http(s) + a free app registration (see `ONEDRIVE-SETUP.md`) | your own notes on every computer you sign in on |

Opened as `file:///…/index.html`, the server and OneDrive options are greyed out —
there is no server to talk to, and Microsoft can't send a sign-in back to a
`file://` page — and everything behaves exactly as it did before.

## Putting it on Apache

1. Copy **`index.html`** and **`api.php`** into a folder Apache serves, e.g.
   `/var/www/html/notepad/` (Linux) or `C:\Apache24\htdocs\notepad\` (Windows).
2. Make sure **PHP 7.0 or newer is enabled** for that folder. Quick check: open
   `http://your-server/notepad/api.php?action=ping` in a browser.
   * JSON containing `"api":"notepad"` → ready.
   * The browser downloads `api.php`, or shows its source → PHP isn't running.
     Install `libapache2-mod-php` / enable `php_module` in `httpd.conf`.
3. Open `http://your-server/notepad/`, click the storage button, choose
   **☁ This web server**.

The first save creates everything else:

```
notepad/
├─ index.html
├─ api.php
└─ notepad-data/          ← created automatically, needs to be writable
   ├─ notepad.json        the whole workspace
   ├─ notepad.rev         change marker used for conflict detection
   ├─ files/<note>/…      attachments, one folder per note
   ├─ backups/            the last 8 snapshots (at most one per 5 minutes)
   └─ .htaccess           denies direct web access to all of the above
```

If the first save reports a permission error, give Apache write access to the
notepad folder — on Debian/Ubuntu that is usually:

```sh
sudo chown -R www-data:www-data /var/www/html/notepad
```

### If Apache ignores .htaccess

The `.htaccess` in `notepad-data/` is what stops the notes being downloadable at
`http://your-server/notepad/notepad-data/notepad.json` by anyone who guesses the
URL. Many Apache configurations set `AllowOverride None`, which makes Apache
ignore `.htaccess` files completely — so the notepad checks from the browser
and pops up a warning if it finds the folder readable. Fix it in the Apache
config (`apache2.conf`, `httpd.conf`, or the vhost) with:

```apache
<Directory /var/www/html/notepad/notepad-data>
    Require all denied
</Directory>
```

and restart Apache. Either that, or set `AllowOverride All` for the notepad
directory so the bundled `.htaccess` takes effect.

## Switching between machines

Whichever machine opens the page picks up the same notes, because the notepad
now reads them from the server on load. The choice is remembered per browser, so
each browser is asked once.

When two browsers have the same notepad open, the second one to save is told the
copy on the server changed underneath it and asked whether to overwrite it or
drop its own changes — it never silently wins. Editing from two places at once
still isn't a merge; the notepad is single-writer by design.

## Protecting it with an access key

Anything reachable at a URL is reachable by anyone who finds the URL. If the
server is exposed beyond your own network, create **`notepad-config.php`** next
to `api.php`:

```php
<?php return ['key' => 'a-long-random-string'];
```

Every request then needs that key; the page asks for it once (storage button →
the key box) and remembers it in that browser. `notepad-config.php` is
git-ignored so the key doesn't end up in a commit.

The key is sent as a plain header, so **serve the page over HTTPS** if it leaves
your network — otherwise the key and the notes travel in clear text. For a
notepad on the public internet, put Apache's own authentication
(`AuthType Basic`, or whatever your organisation already uses) in front of the
whole folder as well; the key is a lock on the API, not a user system.

## Large attachments

Attachments are POSTed whole, so PHP's own limits apply. The defaults (2 MB)
reject most files. In `php.ini`:

```ini
post_max_size = 256M
upload_max_filesize = 256M
memory_limit = 512M
```

then restart Apache. `api.php` caps a single upload at 256 MB and a workspace at
128 MB; if PHP truncates a request the notepad says so rather than saving half a
workspace over a whole one.

## Trying it without Apache

PHP's built-in server is enough to test the whole thing:

```sh
cd /path/to/Notepad
php -S localhost:8080
```

then open `http://localhost:8080/index.html`.

## Notes and limitations

* **Switching backends doesn't move attachment files.** Notes and settings
  transfer (the server is offered your current workspace when you connect), but
  a file that was written into a storage folder stays in that folder; opening it
  from the server says so instead of failing silently. Copy `files/` into
  `notepad-data/files/` on the server to bring them across.
* **Deleting a note doesn't delete its files** from `notepad-data/files/` — the
  same as the folder backend. Prune it by hand if it matters.
* **If the server is unreachable**, the storage button turns into a warning and
  edits keep going into this browser's own storage instead, so nothing is lost;
  they go back to the server as soon as it answers again. It will not merge what
  changed on the server meanwhile — reload the page to pick that up.
* **Attachments always download** rather than opening in a browser tab: they are
  files someone uploaded, and rendering them on the notepad's own origin would
  hand any uploader a way to run scripts there.
* **`kanban.py` and `tools/` are unrelated** to this and aren't needed on the
  server.
