# Football Time on Bounty

Everything needed to list the scoreboard on [Bounty](https://github.com/bert1097/bounty) as a sample product:
the listing, a full sales kit, a picture, a one-pager, a price sheet and three sample deals. It was
first added to Bounty on 2026-12-26; run `add` again to send later changes.

## Change something

| To change | Edit |
| --- | --- |
| Name, prices, commission, sizes, season fee, build time, seller, demo link | `product.json` |
| Any wording | `content.mjs` |
| The picture and logo | The demo (`../index.html`). The picture is taken from it each time |

A new name or price goes in one place, then run `node mancave-scoreboard/site/build.mjs` and republish the site. The scripts, one-pager, price sheet, file names and commission amounts follow.

## Put it on Bounty

Rehearse first. This works on a copy of the Bounty repo and runs all of its tests there (about 2 minutes):

```bash
node mancave-scoreboard/bounty/pack.mjs check ../bounty
```

Then write it into the Bounty repo, on a new branch:

```bash
node mancave-scoreboard/bounty/pack.mjs add ../bounty
```

Run `npm test` there and open a pull request. The site changes only when Brett publishes a new version of the
sample page (see "Publish the sample-data page" in Bounty's README).

`add` stops if the name in `product.json` and the name on the demo differ, if any text is too long for Bounty, or if
Bounty has changed in a way that needs a look. Running it again replaces what it wrote before.

It is for the sample data only. People who already have sample data saved in their browser get the product added
once; if it changes after that, they see the new version after clicking "Start over".

## Made up or guessed

Check these before anyone takes the listing as real:

- The seller (Hollow Oak Scoreworks, Nate Calloway), the customers and the case study are invented. Bounty's
  sample data may not use real people or companies, so the picture and the site also swap the demo's real players and
  teams for made-up players and cities (`../names.mjs`).
- $3,000, $999, 15%, $49 a season, 6 to 8 weeks and the June cutoff are estimates.
- The small board is an idea. It has not been designed.
- League syncing through a browser extension is assumed to work.
- `demoUrl` is the site in `../site/`. It opens only for people Brett has shared that page with.
