# Parts Bin tests

Browser tests for `parts-bin/index.html`: fit-check scenarios, the firearm → setup → parts flow,
share links, example builds, the rear view, photos, backup/restore and the phone layout.

```
node parts-bin/tests/run.js            # everything
node parts-bin/tests/run.js --only share   # tests whose name contains "share"
```

Needs Playwright with Chromium. It's preinstalled in Claude Code cloud sessions; elsewhere run
`npm i -D playwright && npx playwright install chromium` first. Run these before every deploy.
