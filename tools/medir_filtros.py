"""Cuánto cuesta cada filtro por cuadro, y si el rojo del peligro se sigue leyendo (#78).

    uv run python tools/medir_filtros.py

Corre sin ventana, sobre un cuadro real de la demo `filtro-none`, con pentágonos que
disparan. Mide con el tiempo de CPU del proceso, así que otros programas casi no lo
cambian. Para el rojo, mira el color que queda en el centro de cada bala enemiga.
"""

import statistics
import time
from dataclasses import replace

import pygame

from circlebh.cli import parse_args
from circlebh.render.filters import FILTERS, apply_filter
from circlebh.render.palette import DARK
from circlebh.scenes.game import GameScene
from circlebh.settings import load_settings
from circlebh.world.clock import STEP

SIZES = ((1280, 720), (1920, 1080), (2560, 1440))
FRAMES = 40
SECONDS = 5.5


def scene_at(seconds: float) -> GameScene:
    """La demo de los filtros, `seconds` después de empezar."""
    settings = load_settings()
    settings = replace(settings, audio=replace(settings.audio, music=False))
    options = parse_args(["--demo", "--scenario", "filtro-none", "--seed", "1"])
    scene = GameScene(options, settings)
    for _ in range(round(seconds / STEP)):
        scene.step()
    return scene


def main() -> None:
    pygame.font.init()
    scene = scene_at(SECONDS)

    print("| Filtro | " + " | ".join(f"{w}×{h}" for w, h in SIZES) + " |")
    print("|---" * (len(SIZES) + 1) + "|")
    for name in FILTERS:
        cells = []
        for size in SIZES:
            frame = pygame.Surface(size)
            scene.draw(frame)
            times = []
            for _ in range(FRAMES):
                target = frame.copy()
                start = time.process_time()
                apply_filter(target, name, DARK)
                times.append((time.process_time() - start) * 1000)
            cells.append(f"{statistics.median(times):.1f} ms")
        print(f"| `{name}` | " + " | ".join(cells) + " |")

    print("\nEl rojo, en el centro de cada bala (el peor de cada filtro):")
    for label, palette in (("negro", DARK), ("blanco", DARK.inverted())):
        for name in FILTERS:
            frame = pygame.Surface(SIZES[0])
            scene.palette = palette
            scene.draw(frame)
            apply_filter(frame, name, palette)
            viewport = scene.viewport(frame)
            inside = frame.get_rect().inflate(-2, -2)
            colors = [
                frame.get_at((round(x), round(y)))
                for x, y in (
                    viewport.to_screen(b.position) for b in scene.world.enemy_bullets
                )
                if inside.collidepoint(x, y)
            ]
            worst = min(colors, key=lambda c: c.r - max(c.g, c.b))
            print(
                f"fondo {label}, {name}: {worst.r}, {worst.g}, {worst.b}"
                f" ({len(colors)} balas)"
            )


if __name__ == "__main__":
    main()
