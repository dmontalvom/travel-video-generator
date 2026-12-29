# Viajes en ruta

Generador en Python de videos verticales (1080 × 1920, 30 fps) que animan los viajes de un año sobre un mapa. La entrada es la Cronología exportada de Google Maps y la salida es un MP4 sin audio.


## Comandos

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt               # además: FFmpeg y Cairo en el sistema

python video.py data/example.json --preview 15              # un cuadro (segundo 15) -> videos/preview.png
python video.py data/example.json                          # video completo -> videos/example.mp4
python add_route.py data/trips2026.json Rutas.json  # copia el GPS al JSON del video

pip install pytest && pytest                                # pruebas de gps.py, config.py y video.py
```

Verifica los cambios visuales con `--preview` en varios segundos antes de exportar: un video de 67 s tarda alrededor de minuto y medio. Las pruebas automáticas cubren `gps.py`, `config.py` y el cálculo del encuadre, no el dibujo.

## Arquitectura

| Archivo | Responsabilidad |
| --- | --- |
| `video.py` | Clase `Video`: prepara tramos, calcula la cámara, dibuja cada cuadro y lo envía a FFmpeg |
| `gps.py` | Lee el JSON, descarta saltos de GPS y separa los puntos por viaje |
| `basemap.py` | Descarga Natural Earth, dibuja el mapa base y lo guarda en `cache/` |
| `style.py` | Colores, fuente y aspecto de los íconos |
| `cities.py` | Coordenadas `(lat, lon)` de los lugares rotulados |
| `config.py` | Lee, valida y guarda el JSON del video |
| `add_route.py` | Copia el recorrido GPS de la Cronología al JSON del video |
| `data/*.json` | Configuración de un año: textos, viajes, tramos, paradas, resumen y recorrido. Ignorada por git |
| `examples/example_routes.json` | Ejemplo público; se copia a `data/example.json` |

Flujo: `Rutas.json` → `add_route.py` → `data/tripsAAAA.json` → `config.read` → `Video._prepare` (remuestreo y tiempos) → `_compute_camera` → `frame(f)` → FFmpeg.

Los `viajes_AAAA.py` son el formato anterior: ya nadie los lee y se borrarán cuando se confirme que los videos coinciden.

### Configuración de un viaje

- `start` / `end`: periodo que se lee del GPS y se pinta en la barra de meses. Formato `MM-DDTHH:MM`, hora local.
- `date`: texto libre que se muestra. No se calcula a partir de `start` / `end`.
- `legs`: `["car" | "train", salida, llegada]` usa el GPS real; `["car" | "train" | "plane", ciudad, ciudad]` dibuja una curva.
- `route`: opcional, `[hora ISO, lat, lon]`. Solo cubre de `start` a `end`; si cambian, hay que volver a agregarlo. Sin datos en ningún tramo, se unen las paradas en orden.
- `stops`: ciudad → lado del rótulo (`R`, `L`, `T`, `B`, `TR`). La ciudad debe existir en `cities.py`.
- `width`: opcional, grados de longitud visibles; menor es más zoom. Sin él se calcula solo, y un viaje que cabe en `ZOOM_KM` (50 km) se ve de cerca.
- `seconds`: duración del viaje en el video.
- `km` y `summary`: se escriben a mano. `summary` admite hasta 4 datos.
- `icons` (general): opcional, rutas de imagen para `car` y `plane`.

Por debajo de `CLOSE_WIDTH` (2 grados) el mapa base se vería borroso: `basemap.load_details` redibuja la zona en láminas nítidas. La cámara primero llega y luego se acerca; al salir, al revés.

## Formato de la Cronología

Se exporta desde el teléfono. El código solo se probó con una exportación de **Android**, que tiene `semanticSegments` en la raíz. Cada segmento lleva `startTime`, `endTime` y uno de estos bloques:

- `timelinePath`: lista de `{point, time}`. Es la fuente principal del recorrido.
- `activity`: traslado con `start.latLng`, `end.latLng` y `topCandidate.type`.
- `visit`: estadía con `topCandidate.placeLocation.latLng` y `hierarchyLevel`. El código no la usa todavía.
- `timelineMemory`: viajes detectados por Google. Tampoco se usa todavía.

Las coordenadas vienen como texto: `"-12.05°, -77.04°"`. Las exportaciones de iPhone pueden tener otra estructura; hay que conseguir una muestra antes de darles soporte.

## Cosas que ya nos hicieron tropezar

- **El tipo de transporte de Google no es confiable.** Hubo vuelos marcados como auto y trenes marcados como ferry. Conviene contrastar con velocidad y distancia, y dejar que la persona corrija.
- **La ciudad más cercana no siempre es donde estuvo.** Un geocodificador inverso rotuló pueblos por los que no se pasó. Comprueba la distancia entre la parada y el recorrido.
- **Los kilómetros salen inflados** en estadías largas, porque suman trayectos locales y ruido del GPS.
- **No animes todo el GPS de un viaje largo.** Las idas y vueltas locales llenan el video; por eso se eligen tramos.
- **El mapa queda en caché con sus colores.** Si cambias `SEA`, `LAND` o `PERU`, o algo de `basemap.py`, borra `cache/basemap.npy`. Ese archivo pesa unos 250 MB.
- **Cairo conserva el punto actual después de `show_text`.** Sin `new_path()`, el siguiente `arc` dibuja una línea suelta.
- **Cairo usa alfa premultiplicado** en BGRA; `_load_icon` ya hace la conversión.
- **Los rótulos cercanos se enciman.** Hoy se resuelve a mano con el lado del rótulo.

## Qué está atado a Perú o a una persona

- `basemap.py`: límites `LON0`, `LON1`, `LAT_N`, `LAT_S` y país resaltado (`ADM0_A3 == "PER"`).
- `video.py`: encuadres de inicio y cierre en `_compute_camera`.
- `gps.py`: `UTC_OFFSET = "-05:00"` fijo, sin horario de verano ni cambios de zona.
- `cities.py`: catálogo fijo. Incluye ciudades de Chile, Ecuador, Colombia y Argentina, pero `config.py` rechaza las que quedan fuera del mapa.
- `data/tripsAAAA.json`: hay que deducir a mano viajes, tramos y paradas. Es la mayor barrera para otras personas.
- Textos del video en español, repartidos entre la configuración y `video.py`.

## Hoja de ruta propuesta

Es una propuesta; confirma el alcance antes de empezar cada etapa.

1. **Base para compartir (hecha):** datos de ejemplo inventados, pruebas de `gps.py`, errores claros y licencia.
2. **Configuración sin código:** la configuración ya está en JSON con validación. Falta decidir si también se admite TOML para quien escribe a mano, e incluir país, zona horaria, ciudad base, idioma y estilo.
3. **Detección automática:** un comando que lea el JSON y genere un borrador de configuración a partir de la distancia a la ciudad base, para que la persona solo lo revise.
4. **Otros países:** encuadre, país resaltado y zonas horarias según la configuración; ciudades desde un catálogo abierto.
5. **Más opciones:** formatos 16:9 y 1:1, música, fotos y exportación en paralelo.
6. **Interfaz:** decidir si basta la línea de comandos o conviene una web. Si es web, preferir que el JSON se procese en el equipo de cada persona.

## Reglas del proyecto

- **Privacidad primero.** La Cronología revela casa, trabajo y rutinas. Nunca subas al repositorio un JSON real, un archivo real de `data/` ni videos personales, y no los uses en pruebas, ejemplos o capturas.
- `.gitignore` excluye `data/`, `videos/`, `*.json` y `viajes_*.py`. Al agregar ejemplos ficticios, exceptúa solo esos archivos.
- No envíes ubicaciones a servicios externos sin avisar y pedir permiso.
- No agregues logos de marcas al repositorio. El contenido de `icons/` está ignorado, salvo `plane.png`.
- Identificadores, archivos, carpetas y campos del JSON en inglés. Comentarios, mensajes, documentación y textos del video en español.
- Mantén el estilo visual actual salvo que se pida otro.
- El mapa es de Natural Earth (dominio público). Parte de las ciudades es de GeoNames (CC BY 4.0, exige atribución). Conserva ambos créditos en el README.
