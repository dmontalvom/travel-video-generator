# Travel video generator

Creates a vertical video (1080 × 1920) that animates your trips of the year on a map. It can follow the real route from your Google Maps Timeline or draw lines between places.

For now, the map covers Peru and its surroundings. On-screen texts are available in Spanish and English.

## Requirements

Python 3.10 or later, FFmpeg and Cairo.

| System | Installation |
| --- | --- |
| Linux (Ubuntu or Debian) | `sudo apt install python3 python3-venv ffmpeg libcairo2` |
| macOS ([Homebrew](https://brew.sh)) | `brew install python ffmpeg cairo` |
| Windows | Install [WSL](https://learn.microsoft.com/windows/wsl/install) with `wsl --install`, open Ubuntu and use the Linux command |

The [Poppins](https://fonts.google.com/specimen/Poppins) font is optional but recommended: without it the system font is used, and some symbols, such as "≈", may look like a box.

## Installation

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Run `source .venv/bin/activate` again in every new terminal. If you see `ModuleNotFoundError: No module named 'cairocffi'`, the environment is not active.

## Try the example

```bash
cp examples/example_routes.json data/example.json
python video.py data/example.json
```

The video is saved to `videos/example.mp4`. The first run downloads the map, about 50 MB, and stores it in `cache/`.

To check a single frame without exporting everything, for example the one at second 15:

```bash
python video.py data/example.json --preview 15   # creates videos/preview.png
```

The example simulates the visit of Pope Leo XIV to Peru in November 2026. Dates and places are public; the exact routes are made up and some coordinates are approximate. Change `"language"` to `"en"` to see it in English.

## Use your own trips

1. Copy the example as `data/trips2026.json` and edit its trips, legs and stops.
2. If you want the real route, export your Timeline from your Android phone and extract its GPS points:

   ```bash
   python add_route.py data/trips2026.json Rutas.json
   ```

   That is all `add_route.py` does: it takes the points between the `start` and `end` of each trip from the Timeline and stores them in your JSON. After that you no longer need the Timeline.
3. Create the video with `python video.py data/trips2026.json`.

### General fields

| Field | What it is |
| --- | --- |
| `year`, `trips` | Year of the video and list of trips |
| `language` | Optional: `es` (default) or `en` |
| `theme` | Optional: name of a file in `themes/`; `classic` by default |
| `timezone` | Optional: [IANA name](https://en.wikipedia.org/wiki/List_of_tz_database_time_zones) of the zone in which you write the times, such as `America/Bogota`; `America/Lima` by default |
| `title`, `subtitle`, `closing` | Optional: texts for the beginning and the end |
| `summary` | Optional: up to 4 final figures, such as `["7", "viajes"]` |
| `places` | Optional: your own places, such as `{"Home": [-12.05, -77.04]}` |

### Fields of each trip

| Field | What it is |
| --- | --- |
| `name` | Title of the trip |
| `label`, `date` | Optional: by default, "TRIP 1 OF 7" and the dates between `start` and `end` |
| `km` | Optional: distance to show |
| `start`, `end` | Period of the trip, as `MM-DDTHH:MM` in the time of `timezone` |
| `seconds` | Duration in the video |
| `width` | Optional: visible degrees of longitude; less means closer |
| `legs` | `[transport, departure, arrival]`; see below |
| `stops` | Place and side of its label: `R` right, `L` left, `T` top, `B` bottom, `TR` top right |
| `route` | Optional: GPS points added by `add_route.py` |

The transport of a leg is `car`, `train`, `plane` or `helicopter`:

- **Between two times** (`["car", "01-04T12:56", "01-04T14:39"]`): follows the GPS route. Only for car and train.
- **Between two places** (`["plane", "Lima", "Cusco"]`): draws an arc. It needs no GPS.

Planes depart from and arrive at the airport of each city, listed in `airports.py`. The leg right before or after a flight is joined to that airport, also when it belongs to another trip less than 24 hours away. A city without an airport in the list uses its center; to choose the exact point, add the place to `places`.

If no leg of a trip has data, its stops are joined with lines, in the order in which they are written. Places come from `cities.py` or from `places`.

Without `width`, the framing is automatic, and a trip that fits in 50 km is shown up close.

Each point in `route` has its own date. If you change the dates in `start`, `end` or `legs`, the points must match them; to change only what is shown on screen, edit `date`.

### Languages

The texts of the video are in `labels/labels.<language>.json`. To add a language, copy one of those files and translate it. Your own texts can also have one version per language:

```json
"title": {"es": "Mi año en ruta", "en": "My year on the road"}
```

### Colors

Copy `themes/classic.json` as `themes/my_theme.json`, change what you want and set `"theme": "my_theme"`. You can delete the fields you do not change: they are taken from `classic`. Vehicles are drawn with the color of their route.

## Tests

```bash
pip install pytest
pytest
```

## Privacy

Your Timeline reveals where you live, where you work and what your routines are. Everything is processed on your computer, and git ignores the contents of `data/` and `videos/`. Do not publish those files.

## To do

- [ ] Support the Timeline exported from iPhone.
- [ ] Suggest the seconds of each trip according to its number of legs.
- [ ] Detect trips automatically from the Timeline.
- [ ] Extend the map to other countries. Cities in Chile, Ecuador, Colombia and Argentina are already included, but the ones outside the map cannot be used yet.
- [ ] Visual styles for vehicles and video: flat, 3D, classic, futuristic.

## Credits and license

Map: [Natural Earth](https://www.naturalearthdata.com), public domain. Airports: [OurAirports](https://ourairports.com/data/), public domain. Some of the cities: [GeoNames](https://www.geonames.org), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Some places in the example: © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL.

Code under the [MIT](LICENSE) license.
