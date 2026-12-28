"""Las letras del juego: Tektur (OFL 1.1), que viaja completa dentro del paquete y trae
`∫`, `n̂` y los subíndices de las fórmulas. Los tamaños van en unidades del plano, así que
escalan con la cámara.
"""

import io
from functools import cache, lru_cache
from importlib import resources

import pygame
from pygame.math import Vector2

from circlebh.viewport import Viewport

FONT_SIZES = 24
"""Cuántos tamaños de letra se guardan: al cambiar el tamaño de la ventana, los de antes
se sueltan."""


def number(value: float) -> str:
    """Un número para leer: tres cifras, coma decimal y el signo menos de verdad."""
    if isinstance(value, int):
        text = str(value)
    elif abs(value) >= 100:
        text = f"{value:.0f}"
    else:
        text = f"{value:.3g}"
    return text.replace(".", ",").replace("-", "−")


def clock_text(seconds: float) -> str:
    """Un tiempo como `4:07`."""
    whole = int(seconds)
    return f"{whole // 60}:{whole % 60:02}"


def coordinates(p: Vector2) -> str:
    """Un punto del plano como `(x: 142, y: −37)`."""
    return f"(x: {number(round(p.x))}, y: {number(round(p.y))})"


def font(size: int) -> pygame.font.Font:
    """Tektur en `size` píxeles."""
    return _font(max(1, size))


@lru_cache(maxsize=FONT_SIZES)
def _font(size: int) -> pygame.font.Font:
    # Cada fuente lee su propio archivo en memoria: pygame lo sigue leyendo mientras
    # la fuente vive. Con tope: al arrastrar la ventana, cada alto pediría otra.
    # Una fuente no sirve después de `pygame.quit()`: si el juego se abre de nuevo en
    # el mismo proceso, como en los tests, hay que crearlas otra vez.
    pygame.register_quit(_font.cache_clear)
    return pygame.font.Font(io.BytesIO(_font_file()), size)


@cache
def _font_file() -> bytes:
    """El archivo de Tektur, leído del paquete con `importlib.resources`."""
    return resources.files("circlebh").joinpath("fonts/Tektur.ttf").read_bytes()


def draw_text(
    screen: pygame.Surface,
    viewport: Viewport,
    text: str,
    size: float,
    at: tuple[float, float],
    color: pygame.Color,
    align: float = 0.5,
) -> pygame.Rect:
    """Escribe `text` con letras de `size` unidades, y devuelve el rectángulo que ocupa.

    `at` va en fracciones del área útil: `(0,5, 0,5)` es el centro. `align` dice qué parte
    del texto cae ahí a lo ancho: 0 es su borde izquierdo, 0,5 su centro y 1 el derecho.
    A lo alto, siempre su centro."""
    left, top, width, height = viewport.rect
    rendered = font(viewport.width(size)).render(text, True, color)
    x = left + width * at[0] - rendered.get_width() * align
    y = top + height * at[1] - rendered.get_height() / 2
    return screen.blit(rendered, (x, y))
