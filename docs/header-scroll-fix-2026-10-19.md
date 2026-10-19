# Web header scrolling regression

Cause: the shared `overflow-x:hidden` rule on body, #app and the main shell
implicitly computed `overflow-y:auto`. Sticky elements consequently followed
non-scrolling ancestors instead of the scrolling document. On the live library,
scrolling 627px put the header at -627px.

The web-only override uses `overflow-x:clip;overflow-y:visible`, leaving document
scrolling intact. Mini App and admin layouts are not affected. A single header
height variable aligns the desktop sidebar and reading-progress bar; the lesson
outline retains its offset. CSS version 2 invalidates the previous cached asset.

Verified:

- Isolated browser at 1280px: scrollY 215, header top 0, bottom/sidebar top 76.
- Isolated browser at 375px: scrollY 215, header top 0, height 65, controls within
  the header, no horizontal overflow.
- Production browser at 1280px after deployment: scrollY 622, header top 0,
  bottom/sidebar top 76, no horizontal overflow.
- 15 workspace and website tests passed. Actual physical phones were not tested.

Deployment replaces only workspace_upgrade.py and learning_workspace.css, with
live-file hash guards and automatic code rollback. No database changes. Backup:
`/opt/nastaunik-backups/header-scroll-20261019-101131`.
