# Using the notepad on a phone

This is the phone version of the notepad. It reads and writes the same
`notepad.json` as the desktop version, in the same format.

## The Android app

`Notepad.apk` is the same notepad as an installed app. It works offline and edits
`notepad.json` in place.

1. Copy the APK to the phone and tap it. Allow the app you opened it from to
   install unknown apps when Android asks.
2. In Notepad, tap **☰**, then the storage button.
3. Choose **A folder on this phone** for a folder holding `notepad.json` (this also
   stores attachments and backups), or **Open a notepad.json file** for the file alone.

Install a newer APK over the old one; removing the app first would delete notes
kept under **This phone only**. The app has no OneDrive or web server storage.

To build it, see `android/build.sh`. Updates must be signed with the same key.

## Opening it in a browser instead

A phone needs the page at an `https://` address. GitHub Pages is the simplest:
in the repository, open **Settings → Pages**, choose **Deploy from a branch**,
pick **main** and **/ (root)**, and save. After a minute or so the page shows its
address. Open it on the phone and use the browser's **Add to Home Screen**.

The page holds only the app. Your notes are never uploaded to it.

## Opening your notes

Tap **☰**, then the storage button.

| Phone | Choose | What happens |
| --- | --- | --- |
| Android, Chrome 132 or newer | **A folder on this phone** | Pick the folder your sync app keeps on the phone. Every change is saved straight to `notepad.json`. |
| iPhone, or any phone | **OneDrive** | Saves to `notepad.json` in OneDrive. Needs the one-off setup in `ONEDRIVE-SETUP.md`. |
| iPhone, or any phone | **Open a notepad.json file** | Edits a copy. Tap **💾** to save the file back; on an iPhone choose **Save to Files** and replace the original. |

## Editing on more than one device

Changes are merged note by note. If the same note was edited in two places, the
newer version is kept and the older one is added beside it as "(other copy)".
Other settings, such as column names, come from the file. The desktop version
doesn't merge, so reload it before editing there after using the phone.

## Not in the phone version

* The Board and Timeline views. Their settings stay in `notepad.json` for the
  desktop version. A note's status can be changed in the note itself (**⋯**), but
  statuses are added, renamed and removed on the desktop's Board.
* Showing files in Windows Explorer, and saving a note's files to its own folder.
  Links to files saved that way are kept, and still work on the computer.
* Dragging in files or Outlook emails (use **📎 Attach**), and dragging column edges.
* Moving attachments that are embedded in notes out into `files/`.
