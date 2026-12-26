"""Los filtros: se aplican encima de la imagen ya dibujada, y no cambian cómo se dibuja
cada cosa (#78). Con `"none"`, la imagen no se toca.

- **`neon`:** cada línea suelta luz. Una copia chica de la imagen, agrandada y borrosa,
  se suma a la original. Sobre el fondo blanco no hay qué sumar, así que se multiplica:
  las líneas manchan como tinta.
- **`pixel`:** la imagen se achica promediando y se agranda sin suavizar.
- **`crt`:** líneas de barrido y las esquinas más oscuras.

Lo que cuesta cada uno por cuadro está en
`docs/investigaciones/2026-12-26-filtros.md`.
"""

import math
from functools import lru_cache

import pygame

from circlebh.render.palette import Palette

FILTERS = ("none", "neon", "pixel", "crt")
"""Los filtros que se pueden elegir en `visual.filter`."""

GLOW_SHRINK = 4
"""Cuántas veces más chica es la copia de la que sale la luz: difuminarla cuesta 16 veces
menos que la imagen entera, y al agrandarla queda suave."""
GLOW_RADIUS = 1
"""El radio del borroso gaussiano sobre la copia chica, en píxeles."""
PIXEL_UNITS = 3.0
"""El lado de un píxel gordo, en unidades del plano con el FOV de fábrica."""
REFERENCE_HEIGHT = 720
"""La altura a la que una unidad del plano es un píxel, con el FOV de fábrica."""
SCANLINE = 170
"""Cuánta luz deja pasar una línea de barrido, de 0 a 255."""
CORNER = 160
"""Cuánta luz queda en las esquinas del CRT, de 0 a 255."""


def apply_filter(screen: pygame.Surface, name: str, palette: Palette) -> None:
    """Pasa `screen` por el filtro `name`, en el lugar."""
    if min(screen.get_size()) < GLOW_SHRINK:
        return
    match name:
        case "neon":
            _glow(screen, palette)
        case "pixel":
            _pixelate(screen)
        case "crt":
            mask = _crt_mask(screen.get_size())
            screen.blit(mask, (0, 0), special_flags=pygame.BLEND_RGB_MULT)


def _glow(screen: pygame.Surface, palette: Palette) -> None:
    """La luz de cada línea: la imagen achicada, difuminada y vuelta a agrandar."""
    width, height = screen.get_size()
    small = pygame.transform.smoothscale(
        screen, (width // GLOW_SHRINK, height // GLOW_SHRINK)
    )
    # Sin este paso, la luz de una línea saltaría de bloque en bloque al moverse.
    small = pygame.transform.gaussian_blur(small, GLOW_RADIUS)
    on_black = sum(palette.background[:3]) < 3 * 128
    flag = pygame.BLEND_RGB_ADD if on_black else pygame.BLEND_RGB_MULT
    # Al difuminarla, una línea fina casi desaparece. Se refuerza aquí, donde es barato.
    small.blit(small.copy(), (0, 0), special_flags=flag)
    light = pygame.transform.smoothscale(small, (width, height))
    screen.blit(light, (0, 0), special_flags=flag)


def _pixelate(screen: pygame.Surface) -> None:
    """Achica promediando y agranda copiando: cada bloque queda de un solo color."""
    width, height = screen.get_size()
    side = max(2, round(PIXEL_UNITS * height / REFERENCE_HEIGHT))
    small = pygame.transform.smoothscale(screen, (width // side, height // side))
    pygame.transform.scale(small, (width, height), screen)


@lru_cache(maxsize=1)
def _crt_mask(size: tuple[int, int]) -> pygame.Surface:
    """Las líneas de barrido y las esquinas oscuras, para multiplicar la imagen. Se arma
    una vez por tamaño de ventana."""
    width, height = size
    # Las esquinas se calculan en chico y se agrandan: el degradado es suave igual.
    columns, rows = 64, 36
    small = pygame.Surface((columns, rows))
    for x in range(columns):
        for y in range(rows):
            u, v = 2 * x / (columns - 1) - 1, 2 * y / (rows - 1) - 1
            level = round(255 - (255 - CORNER) * (math.hypot(u, v) / math.sqrt(2)) ** 3)
            small.set_at((x, y), (level, level, level))
    mask = pygame.transform.smoothscale(small, size)
    period = max(2, round(3 * height / REFERENCE_HEIGHT))
    line = pygame.Surface((width, max(1, period // 3)))
    line.fill((SCANLINE, SCANLINE, SCANLINE))
    for y in range(0, height, period):
        mask.blit(line, (0, y), special_flags=pygame.BLEND_RGB_MULT)
    return mask
