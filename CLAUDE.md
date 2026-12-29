# Travel video generator

Python generator of vertical videos (1080 × 1920, 30 fps) that animate the trips of a year on a map. The input is a JSON per year, optionally with the GPS route from the Google Maps Timeline; the output is an MP4 without audio.

## Commands

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt               # also: FFmpeg and Cairo on the system

python video.py data/example.json --preview 15              # one frame (second 15) -> videos/preview.png
python video.py data/example.json                           # full video -> videos/example.mp4
python add_route.py data/trips2026.json Rutas.json          # copies the GPS points into the JSON

pip install pytest && pytest
```

Check visual changes with `--preview` at several seconds before exporting: a 67 s video takes about a minute and a half. The tests do not cover the drawing of frames. When refactoring, compare frames before and after.

## Architecture

| File | Responsibility |
| --- | --- |
| `video.py` | `Video` class: prepares legs, computes the camera, draws each frame and sends it to FFmpeg |
| `vehicles.py` | Draws car, train, plane and helicopter with the colors of the theme |
| `basemap.py` | Downloads Natural Earth, draws the base map and the detailed sheets for close-ups |
| `config.py` | Reads, validates and saves the JSON of the video |
| `localization.py` | Resolves on-screen texts in the chosen language |
| `theme.py` | Loads colors and font from `themes/` |
| `gps.py` | Reads the Timeline, discards GPS jumps and splits the points by trip |
| `add_route.py` | Copies the GPS points of the Timeline into the JSON of the video |
| `cities.py` | `(lat, lon)` coordinates of cities |
| `airports.py` | `(lat, lon)` coordinates of the main airport of each city |
| `labels/labels.<language>.json` | On-screen texts |
| `themes/<name>.json` | Colors and font; whatever is missing comes from `classic` |
| `data/*.json` | Videos of each person. Ignored by git |
| `examples/example_routes.json` | Public example; it is copied to `data/example.json` |

Flow: `Rutas.json` → `add_route.py` → `data/tripsYYYY.json` → `config.read` → `localize` → `Video._prepare` (resampling and timing) → `_compute_camera` → `frame(f)` → FFmpeg.

The fields of the JSON are documented in the README. Not obvious there:

- `config.read` returns the raw configuration, because `add_route.py` saves it again. Only `Video` calls `localize`.
- Below `CLOSE_WIDTH` (2 degrees) the base map would look blurry: `basemap.load_details` redraws the area in sharp sheets, kept only while they are needed. The camera first arrives and then zooms in; when leaving, the other way around.
- `flight_links` joins each flight with the legs around it: planes use the airport, and so does the city label in that trip. Trips more than `JOIN_HOURS` apart are not joined, so as not to make up a route from the airport.
- The zoom is decided per trip, not per leg, to avoid a dizzying camera. A flight and a city tour go in separate trips.

## Timeline format

It is exported from the phone. The code has only been tested with an **Android** export, which has `semanticSegments` at the root. Each segment has `startTime`, `endTime` and one of these blocks:

- `timelinePath`: list of `{point, time}`. Main source of the route.
- `activity`: a movement with `start.latLng`, `end.latLng` and `topCandidate.type`.
- `visit`: a stay with `topCandidate.placeLocation.latLng` and `hierarchyLevel`. Not used yet.
- `timelineMemory`: trips detected by Google. Not used yet.

Coordinates are text: `"-12.05°, -77.04°"`. iPhone exports may have another structure; get a sample before supporting them.

## Lessons learned

- **Google's transport type is not reliable.** Some flights were marked as car and some trains as ferry. Check speed and distance, and let the person correct it.
- **The nearest city is not always where they were.** Check the distance between the stop and the route.
- **Kilometers come out inflated** in long stays, because they add local trips and GPS noise.
- **Do not animate all the GPS of a long trip.** Local trips fill the video; that is why legs are chosen.
- **The base map cache depends on the map colors of the theme.** If you change something else in `basemap.py`, delete `cache/basemap-*.npy`. It takes about 250 MB, so only the last one is kept.
- **Cairo keeps the current point after `show_text`.** Without `new_path()`, the next `arc` draws a stray line.
- **Nearby labels overlap.** For now it is solved by hand with the side of the label.
- **`*.json` is ignored by git.** Any new JSON that must be published needs an exception in `.gitignore`.

## What is tied to Peru

- `basemap.py`: limits `LON0`, `LON1`, `LAT_N`, `LAT_S` and highlighted country (`ADM0_A3 == "PER"`).
- `video.py`: opening and closing framing in `_compute_camera`.
- `gps.py`: `America/Lima` is only the default of `timezone`. There is one zone per video: trips across zones are not handled.
- `cities.py`: fixed catalog. `config.py` rejects places outside the map.

## Proposed roadmap

It is a proposal; confirm the scope before starting each stage.

1. **Ready to share (done):** made-up example, tests, clear errors and license.
2. **Configuration without code (done):** JSON with validation, languages, themes, own places and time zone are done. JSON is the only format for now (TOML was discarded). Moved to other stages: country (4) and home city (3).
3. **Automatic detection:** a script, and a skill on top of it, that reads the Timeline and proposes trips for the person to review.
4. **Other countries:** framing, highlighted country and trips across time zones.
5. **More options:** visual styles (flat, 3D, classic, futuristic), 16:9 and 1:1 formats, music, photos.
6. **Interface:** command line or web. If web, process the JSON on each person's computer.

## Project rules

- **Privacy first.** The Timeline reveals home, work and routines. Never commit a real Timeline, a real file from `data/` or personal videos, and do not use them in tests, examples or screenshots.
- Do not send locations to external services without warning and asking for permission.
- No brand logos in the repository. Vehicles are drawn in `vehicles.py`.
- Code, comments, messages, documentation and JSON fields in English. On-screen texts only in `labels/` or in the JSON of the video, in Spanish by default.
- Keep the current visual style (`classic` theme) unless asked otherwise.
- Keep the credits in the README: Natural Earth, GeoNames, OurAirports and OpenStreetMap.
