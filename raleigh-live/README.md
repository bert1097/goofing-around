# Raleigh Live

Raleigh in 3D with live buses, trains, flights and weather, plus 195 of the city's and county's own map layers. Inspired by
[a similar map of Charlotte](https://x.com/_SmurfyMurphy/status/2137673924754203089).

Run it: `node dev.mjs`, then open http://localhost:8788. Tests: `npm test` (no network needed). Node 22 or newer, no dependencies to install.

## What it does
- **Buildings**: 184,825 inside Raleigh with roof heights from the city's 2024 LiDAR, and about 342,000 more across the
  surrounding towns from OpenStreetMap, where many heights are guesses. The city gives one height per footprint, so a tower on a
  wide podium reads short; 12 mapped tower parts from OpenStreetMap fix the worst of those, PNC Plaza included.
- **Live**: GoRaleigh and GoTriangle buses, Amtrak, planes around RDU at their real altitude, rain radar, stream levels, weather and
  Wake County alerts. Tap a bus, train or plane and choose **Ride along**.
- **City layers**: police and fire reports, crashes, greenways, permits, flood zones, zoning, trees and more, read live when switched on.
- **Light** follows the real sun. The address bar keeps the view, so a link shares exactly what you see.

## Layout
- `public/` the page. `layers.json` is the layer list, `tiles/` the buildings, `vendor/` MapLibre GL 6.23.1.
- `src/feeds.js` the live feeds, served at `/api/<feed>` by `functions/api/[feed].js` on Cloudflare Pages, or by `dev.mjs` locally.
- `tools/` rebuilds the data: `download_buildings.py` then `build_buildings.mjs`; `build_transit.py` for GoRaleigh's schedule;
  `vet_layers.py` re-checks every layer against the live servers.

## Upkeep and limits
- GoRaleigh's schedule file runs out on **January 31, 2027**. Rerun `build_transit.py` with the new one, or destinations and delays go blank.
- GoTriangle's live feed has no route names, so its buses are marked "GoT".
- Police and fire dots are rounded to about a block. Sexual, juvenile, family and simple-assault reports are left out, as are military
  and privacy-listed aircraft.
- Not included: power outages (Duke Energy's public layer stopped updating on January 8, 2026) and NCDOT traffic incidents
  (the open feed closed; the new one needs a key).
- adsb.fi flight data is for personal, non-commercial use.
- It is not deployed. Publishing it needs Cloudflare Pages with Functions.
