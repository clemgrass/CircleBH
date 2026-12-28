"""Regenera las imágenes del README en `docs/media/` (ADR 0013), sin ventana.

Uso: `uv run python tools/medios.py`

- **Las fotos** son un instante de un escenario de la demo.
- **Las curvas** son fotos estroboscópicas: muchos instantes de la misma escena, uno sobre
  otro, quedándose con el valor más claro de cada píxel. Como el fondo es negro, el punto
  deja dibujado su camino, y la separación entre dos puntos seguidos es su rapidez.

Con la misma semilla salen los mismos PNG. Si cambia el aspecto del juego o el balance,
se corre de nuevo.
"""

import os
from dataclasses import replace
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pygame

from circlebh.cli import parse_args
from circlebh.scenes.game import GameScene
from circlebh.scenes.scenarios import CURVES
from circlebh.settings import load_settings
from circlebh.world.clock import STEP

OUT = Path("docs/media")
SIZE = (1280, 720)
CURVE_SECONDS = 3.0
"""Cuánto dura la exposición de una curva: más que la vida de un punto."""
CURVE_EVERY = 3
"""Cada cuántos pasos se suma un instante. Divide a los 21 pasos entre dos disparos, así que
los puntos de todos los disparos caen en los mismos lugares."""
CURVE_AREA = pygame.Rect(280, 0, 720, 720)

PHOTOS = {
    "portada": ("portada", 46.5),
    "jefe": ("jefe", 24.0),
    "mano": ("reverso", 2.2),
}
"""De cada foto, el escenario y el segundo."""


def scene_of(scenario: str) -> GameScene:
    settings = load_settings()
    settings = replace(settings, audio=replace(settings.audio, music=False))
    options = parse_args(["--demo", "--scenario", scenario, "--seed", "1"])
    return GameScene(options, settings)


def photo(scenario: str, seconds: float) -> pygame.Surface:
    """La escena a los `seconds`."""
    scene = scene_of(scenario)
    for _ in range(round(seconds / STEP)):
        scene.step()
    screen = pygame.Surface(SIZE)
    scene.draw(screen)
    return screen


def exposure(scenario: str) -> pygame.Surface:
    """La escena vista durante `CURVE_SECONDS`, en una sola imagen."""
    scene = scene_of(scenario)
    total = pygame.Surface(SIZE)
    frame = pygame.Surface(SIZE)
    for step in range(round(CURVE_SECONDS / STEP)):
        if step % CURVE_EVERY == 0:
            scene.draw(frame)
            total.blit(frame, (0, 0), special_flags=pygame.BLEND_RGB_MAX)
        scene.step()
    return total.subsurface(CURVE_AREA)


def save(image: pygame.Surface, name: str) -> None:
    path = OUT / f"{name}.png"
    pygame.image.save(image, path)
    print(f"{path} · {path.stat().st_size / 1024:.0f} KB")


def main() -> None:
    pygame.init()
    OUT.mkdir(parents=True, exist_ok=True)
    for name, (scenario, seconds) in PHOTOS.items():
        save(photo(scenario, seconds), name)
    for name in CURVES:
        save(exposure(f"curva-{name}"), f"curva-{name}")


if __name__ == "__main__":
    main()
