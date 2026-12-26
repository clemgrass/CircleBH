"""El plano cartesiano vacío: las franjas, el fondo, la cuadrícula y los dos ejes."""

import math

import pygame
from pygame.math import Vector2

from circlebh.render.palette import Palette
from circlebh.viewport import Viewport

AXIS_WIDTH = 1.0
"""Grosor de los ejes, en unidades del plano: escala con la cámara."""
GRID_STEP = 100.0
"""Cada cuánto va una línea de la cuadrícula, en unidades del plano. Con 100, la posición
de la esquina se lee contando cuadros."""
GRID_WIDTH = 1.0
"""Grosor de la cuadrícula, en unidades del plano."""


def draw_letterbox(
    screen: pygame.Surface, viewport: Viewport, palette: Palette
) -> None:
    """Pinta las franjas y, encima, el fondo del área útil."""
    screen.fill(palette.letterbox)
    screen.fill(palette.background, viewport.rect)


def draw_grid(screen: pygame.Surface, viewport: Viewport, palette: Palette) -> None:
    """La cuadrícula, fija en el plano: una línea cada `GRID_STEP`. Con ella se siente
    cuánto te mueves cuando los ejes quedan lejos."""
    left, top, width, height = viewport.rect
    if viewport.scale <= 0:
        return
    line_width = viewport.width(GRID_WIDTH)
    half_width = width / 2 / viewport.scale
    half_height = height / 2 / viewport.scale
    center = viewport.center
    first = math.ceil((center.x - half_width) / GRID_STEP)
    last = math.floor((center.x + half_width) / GRID_STEP)
    for k in range(first, last + 1):
        x, _ = viewport.to_screen(Vector2(k * GRID_STEP, 0))
        pygame.draw.line(screen, palette.grid, (x, top), (x, top + height), line_width)
    first = math.ceil((center.y - half_height) / GRID_STEP)
    last = math.floor((center.y + half_height) / GRID_STEP)
    for k in range(first, last + 1):
        _, y = viewport.to_screen(Vector2(0, k * GRID_STEP))
        pygame.draw.line(screen, palette.grid, (left, y), (left + width, y), line_width)


def draw_axes(screen: pygame.Surface, viewport: Viewport, palette: Palette) -> None:
    """Dibuja los ejes X e Y, fijos en el plano, de borde a borde del área útil.

    Quien llama recorta al área útil con `set_clip`: así un eje grueso pegado al borde
    no pinta la franja. Si el origen queda lejos de la vista, no se dibuja nada.
    """
    left, top, width, height = viewport.rect
    origin_x, origin_y = viewport.to_screen(Vector2(0, 0))
    line_width = viewport.width(AXIS_WIDTH)
    # El margen del grosor deja dibujar el eje cuando su centro cae justo fuera del área
    # pero su borde todavía se ve.
    if top - line_width <= origin_y <= top + height + line_width:
        pygame.draw.line(
            screen,
            palette.foreground,
            (left, origin_y),
            (left + width, origin_y),
            line_width,
        )
    if left - line_width <= origin_x <= left + width + line_width:
        pygame.draw.line(
            screen,
            palette.foreground,
            (origin_x, top),
            (origin_x, top + height),
            line_width,
        )
