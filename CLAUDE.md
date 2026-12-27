# Project instructions

## Commit and push workflow

At the end of every turn in which files were created, edited, or deleted, make a professional git commit. A Stop hook (configured in `.claude/settings.json`) will automatically push to the remote if an upstream branch is configured.

### Commit checklist
1. Run `git status` to see what changed.
2. Run `git diff` and/or `git diff --cached` to review the actual changes.
3. Stage only the relevant files with explicit paths — avoid `git add -A` or `git add .` so unrelated files or secrets don't get swept in.
4. Write a concise 1–2 sentence commit message explaining the **why**, not the **what**. Use imperative mood ("Add font color picker", not "Added font color picker").
5. If nothing has actually changed, skip the commit — don't create empty commits.
6. Create a new commit; don't amend previous ones.

### Notes
- If no remote is configured, the push hook silently no-ops. Commits stack up locally and will push on the next turn after a remote is added.
- The standard `Co-Authored-By: Claude …` trailer is added automatically by the harness; don't add it by hand.

## Versioning

Every change to the application bumps its version by 0.001 (1.53 → 1.531 → 1.532 …). Do this in the same commit as the change. (Versions 1.5 through 1.53 were bumped by 0.01 under the earlier rule.)

- The version lives in two places in `index.html`, and both must match: the `APP_VERSION` constant at the top of the app script, and the `application-version` meta tag in `<head>`. The footer of every note shows it as `v<version>`.
- After committing, tag the commit `v<version>` (annotated, e.g. `git tag -a v1.531 -m "Notepad version 1.531"`) and push the tag with `git push origin v<version>`, so every version is a rollback point. The push hook only pushes the branch, not tags.
- One bump per turn: if a turn makes several edits to the app, they share a single bump. Changes that don't touch the application (docs, settings, tooling) don't bump it.
