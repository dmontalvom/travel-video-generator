"""Colores, tipografía e íconos. Es lo primero que conviene tocar para personalizar."""

SEA = (14, 38, 52)
LAND = (27, 58, 74)           # países vecinos
PERU = (244, 234, 215)
INK = (29, 45, 54)            # nombres de ciudades
ROUTE = (222, 74, 40)
PAST_ROUTE = (214, 168, 140)
FLIGHT = (24, 120, 150)
GOLD = (246, 190, 84)

FONT = "Poppins"              # si no está instalada, se usa la fuente por defecto

# --- Íconos ---------------------------------------------------------------
# Las imágenes se eligen en "icons" del JSON; sin ellas se dibujan figuras genéricas.
ICON_SIZE = {"car": 66, "plane": 50}   # lado mayor con que se dibujan, en píxeles
ICON_MAX_SIDE = 256                    # no se aceptan imágenes más grandes, en píxeles
ICON_MAX_KB = 200
ICON_CIRCLE = True                     # False = solo la imagen, sin círculo detrás
ICON_BACKGROUND = {"car": (255, 255, 255), "plane": FLIGHT}   # color del círculo
ICON_BORDER = {"car": ROUTE, "plane": (255, 255, 255)}
ICON_FLIP = False                      # True = el auto se refleja al avanzar hacia la izquierda
ICON_ROTATE_PLANE = True               # el avión gira según el rumbo; su imagen debe mirar a la derecha


def rgb(color):
    return tuple(v / 255 for v in color)
