# Viajes en ruta

Genera un video vertical (1080 × 1920) que anima tus viajes del año sobre un mapa. Puede usar el recorrido real de tu Cronología de Google Maps o dibujar líneas entre ciudades.

Por ahora el mapa cubre Perú y sus alrededores.

## Requisitos

Python 3.10 o superior, FFmpeg y Cairo.

| Sistema | Instalación |
| --- | --- |
| Linux (Ubuntu o Debian) | `sudo apt install python3 python3-venv ffmpeg libcairo2` |
| macOS ([Homebrew](https://brew.sh)) | `brew install python ffmpeg cairo` |
| Windows | Instala [WSL](https://learn.microsoft.com/es-es/windows/wsl/install) con `wsl --install`, abre Ubuntu y usa el comando de Linux |

La fuente [Poppins](https://fonts.google.com/specimen/Poppins) es opcional, pero recomendable: sin ella se usa la del sistema y algún símbolo, como «≈», puede verse como un cuadro.

## Instalación

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Prueba con el ejemplo

```bash
cp examples/example_routes.json data/example.json
python video.py data/example.json
```

El video queda en `videos/example.mp4`. La primera vez se descarga el mapa, unos 50 MB, y se guarda en `cache/`.

Para revisar un solo cuadro sin exportar todo, por ejemplo el del segundo 15:

```bash
python video.py data/example.json --preview 15   # crea videos/preview.png
```

El ejemplo simula la visita del papa León XIV al Perú en noviembre de 2026. Las fechas y ciudades son públicas; los recorridos por tierra son inventados y los lugares de Lima, aproximados.

## Usa tus propios viajes

1. Copia el ejemplo como `data/trips2026.json` y edita los textos, viajes, tramos y paradas.
2. Si quieres el recorrido real, exporta tu Cronología desde el teléfono Android y extrae sus puntos GPS:

   ```bash
   python add_route.py data/trips2026.json Rutas.json
   ```

   `add_route.py` solo sirve para eso: toma de `Rutas.json` los puntos entre `start` y `end` de cada viaje y los guarda en tu JSON. Después ya no necesitas `Rutas.json`.
3. Genera el video con `python video.py data/trips2026.json`.

### Campos generales

| Campo | Qué es |
| --- | --- |
| `year` | Año del video |
| `title`, `subtitle`, `closing` | Textos del inicio y del cierre |
| `summary` | Hasta 4 datos finales, como `["7", "viajes"]` |
| `icons` | Opcional: imágenes para `car` y `plane` |
| `trips` | Lista de viajes |

### Campos de cada viaje

| Campo | Qué es |
| --- | --- |
| `label`, `name`, `date`, `km` | Lo que se muestra arriba; se escriben a mano |
| `start`, `end` | Periodo del viaje, como `MM-DDTHH:MM` en hora de Perú |
| `width` | Opcional: grados de longitud visibles; menos es más zoom |
| `seconds` | Duración en el video |
| `legs` | Tramos: `["car", salida, llegada]`; ver abajo |
| `stops` | Ciudad y lado del rótulo: `R` derecha, `L` izquierda, `T` arriba, `B` abajo, `TR` arriba a la derecha |
| `route` | Opcional: puntos GPS que agrega `add_route.py` |

El transporte de un tramo es `car`, `train` o `plane`:

- **Entre dos horas** (`["car", "01-04T12:56", "01-04T14:39"]`): sigue el recorrido GPS. Solo para auto y tren.
- **Entre dos ciudades** (`["plane", "Lima", "Cusco"]`): dibuja un arco. No necesita GPS.

Si ningún tramo de un viaje tiene datos, se unen sus paradas con líneas, en el orden en que están escritas. Las ciudades disponibles están en `cities.py`.

Sin `width`, el encuadre se calcula solo, y un viaje que cabe en 50 km se muestra de cerca.

Cada punto de `route` lleva su fecha. Si cambias las fechas de `start`, `end` o `legs`, los puntos deben coincidir con ellas; para cambiar solo lo que se lee en pantalla, edita `date`.

### Íconos

```json
"icons": {"car": "icons/car.png", "plane": "icons/plane.png"}
```

Usa imágenes de hasta 256 px por lado y 200 KB, mejor con fondo transparente. La del avión debe mirar a la derecha, porque gira según el rumbo. Sin `icons` se dibujan figuras genéricas.

Los colores y la fuente se cambian en `style.py`; si cambias los del mapa, borra `cache/basemap.npy`.

## Pruebas

```bash
pip install pytest
pytest
```

## Privacidad

Tu Cronología revela dónde vives, trabajas y qué rutinas tienes. Todo se procesa en tu equipo, y git ignora el contenido de `data/` y `videos/`. No publiques esos archivos.

## Pendientes

- [ ] Admitir la Cronología exportada desde iPhone.
- [ ] Sugerir los segundos de cada viaje según su cantidad de tramos.
- [ ] Detectar los viajes automáticamente a partir de la Cronología.
- [ ] Ampliar el mapa a otros países. Ya hay ciudades de Chile, Ecuador, Colombia y Argentina, pero las que quedan fuera del mapa todavía no se pueden usar.

## Créditos y licencia

Mapa: [Natural Earth](https://www.naturalearthdata.com), dominio público. Parte de las ciudades: [GeoNames](https://www.geonames.org), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Código bajo licencia [MIT](LICENSE).
