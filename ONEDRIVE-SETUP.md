# Keeping the notepad in OneDrive

Pick **☁ OneDrive** from the storage button at the bottom of the sidebar and the
workspace lives in your Microsoft OneDrive instead of this browser: the same
`notepad.json` and `files/` layout the folder and server options use, inside
OneDrive's **Apps** folder. Open the page on any computer, sign in with the same
Microsoft account, and the notes are there.

```
OneDrive/
└─ Apps/
   └─ Notepad/              ← named after your app registration (step 2 below)
      ├─ notepad.json       the whole workspace
      └─ files/<note>/…     attachments, one folder per note
```

The sign-in only grants the page access to that one folder — nothing else in
the OneDrive is visible to it.

## What it needs

1. **The page opened through `http://localhost` or an `https://` address.**
   Microsoft won't send a sign-in back to a `file://` page, so opened straight
   from disk the OneDrive option is greyed out. The quickest local server, run
   in the folder that holds `index.html`:

   ```sh
   python -m http.server 8000
   ```

   then open `http://localhost:8000/index.html`. Any web server works, including
   the Apache setup in `SERVER-SETUP.md`.

2. **A one-off app registration** (free, about five minutes). Microsoft only
   hands out OneDrive access tokens to a registered application, so the page
   needs an *Application (client) ID* of its own.

## Registering the app

1. Go to <https://entra.microsoft.com> and sign in with your Microsoft account
   (a personal account is fine; the first visit may create a default
   directory for you). Open **Identity → Applications → App registrations**
   and click **New registration**. The same screen is reachable from
   <https://portal.azure.com> under *App registrations*.
2. **Name**: `Notepad`. This becomes the folder name under `Apps/` in OneDrive.
3. **Supported account types**: choose *Personal Microsoft accounts only* for a
   personal OneDrive, or *Accounts in any organizational directory and personal
   Microsoft accounts* if a work or school OneDrive should work too.
4. **Redirect URI**: set the platform to **Single-page application (SPA)** and
   paste the exact address the storage chooser shows, e.g.
   `http://localhost:8000/index.html`. It must match character for character,
   and it must be the *SPA* platform — registered as *Web* instead, the sign-in
   ends in a CORS error. Add one URI per address you open the page from.
5. Click **Register** and copy the **Application (client) ID** from the
   overview page (a GUID such as `1234abcd-12ab-34cd-56ef-1234567890ab`).
6. Nothing needs adding under *API permissions*: the page asks for
   `Files.ReadWrite.AppFolder`, `openid`, `profile` and `offline_access` at
   sign-in and you approve them in the popup. Only an organisation that
   requires admin consent needs those added and granted there.

## Connecting the notepad

1. Click the storage button and choose **☁ OneDrive**. A box opens asking for
   the client ID and showing the redirect URI to register.
2. Paste the client ID and click the OneDrive card again.
3. Sign in and approve the permissions in the popup. (If the browser blocks
   the popup, the page itself goes to the sign-in and comes back afterwards.)
4. If the OneDrive already holds notes, you're asked whether to load them or
   replace them with the workspace open here. Whatever was in use before — this
   browser, a folder, a server — is left untouched as a backup.

Attachments already embedded in notes are offered a move into `files/` on
connect, exactly as with a folder or server.

## Day to day

* The sign-in lasts about a day. After that the button reads **⚠ OneDrive: sign
  in** and edits are kept in this browser until you click it and sign in again;
  the next save then goes to OneDrive. Nothing is lost in between.
* Two browsers editing the same notepad can't silently overwrite each other:
  OneDrive tracks a version tag on `notepad.json`, and a save that would clobber
  someone else's asks whether to replace their copy or take it.
* **Sign out of OneDrive** is in the storage chooser. If OneDrive was the
  active store, the notepad goes back to browser storage with the notes it had
  on screen; the OneDrive copy stays where it is.
* Attachments open by downloading from OneDrive, so *Show in Explorer* explains
  there is no local file rather than opening nothing.

## If the sign-in fails

| Message | Cause | Fix |
| --- | --- | --- |
| `AADSTS50011` redirect URI mismatch | the registered URI differs from the page's address | register exactly the URI the chooser shows (scheme, host, port, path) |
| `AADSTS700016` application not found | wrong client ID, or the account type doesn't match step 3 | re-copy the ID; check *Supported account types* |
| CORS error, or "Couldn't reach" during sign-in | the redirect URI was added as *Web* rather than *SPA* | remove it and re-add it under *Single-page application* |
| `AADSTS65001` / consent required | the organisation requires an admin to approve permissions | add the four permissions under *API permissions* and grant admin consent |
| `AADSTS9002326` cross-origin token redemption | same as the CORS case | register the URI as *SPA* |
