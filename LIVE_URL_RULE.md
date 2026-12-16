# Standing rule — code updates go to the live URL, not only local files
**Locked:** 16 December 2026. Survives windows. Orient loads this file.

## The rule

When a job updates code that the packet uses, local files are not the finished job.

Push the change to the GitHub repo (`cakilmer/ch7-generate`). Deploy it so the live URL serves the new files:
- Generate service: Render (`ch7-generate.onrender.com`)
- Shell: Cloudflare Workers (`weathered-field-caa2.ckilmer.workers.dev`)

A job is not done until the live URL files match the local change. Do not call a code job done on a local-only edit.

## What counts as a code update

- Stamp engine, drawers, joins, form fillers (including Form 121 button removal and any later official-blank filler)
- Shell pages, questionnaires, completeness status
- Generate service (`app.py` and what it imports)
- Any file the live shell or the live generate service reads

A pure check that changes no code (for example, confirming a blank has no push buttons) does not need a deploy. Record that fact. Do not treat the record as a code push.

## How to apply it

1. Make the local change.
2. Push to GitHub.
3. Deploy to Render and/or Cloudflare so the URL that Charles or counsel would open serves the new files.
4. Only then call the job done.
5. In the handoff, name the commit or the deploy, not only the local file.

Do this without waiting to be asked.
