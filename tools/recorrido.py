"""Recorre el juego entero sin ventana, como lo haría alguien: el menú, una semilla
escrita, la partida, la pausa, el final, repetir la semilla, el cuaderno y salir.

Uso: `uv run python tools/recorrido.py [SEMILLA]`

Deja un PNG de cada pantalla en `.capturas/` y falla si un paso no lleva a donde debe. El
progreso se guarda en una carpeta temporal: nunca toca el del jugador. Juega el piloto que
esquiva (P1). `scenes/` no lleva tests (ADR 0007), así que esta es su evidencia.
"""

import os
import random
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pygame

from circlebh.cli import parse_args
from circlebh.pilot import DodgingPilot
from circlebh.progress import ProgressStore
from circlebh.scenes.app import App
from circlebh.scenes.game import GameScene
from circlebh.scenes.menu import MenuScene
from circlebh.scenes.notebook import PAGES
from circlebh.settings import load_settings
from circlebh.world.clock import STEP

OUT = Path(".capturas")
SIZE = (1280, 720)
PAUSE_AT = 45.0
"""A los cuántos segundos de partida se pone en pausa."""
LONGEST = 150.0
"""Desde aquí el piloto deja de esquivar, para que la partida termine."""


class Walk:
    """El juego, una pantalla en memoria y las teclas que se le mandan."""

    def __init__(self, seed: int, folder: Path) -> None:
        settings = load_settings()
        settings = replace(settings, audio=replace(settings.audio, music=False))
        options = parse_args(["--seed", str(seed)])
        self.seed = seed
        self.screen = pygame.Surface(SIZE)
        self.app = App(options, settings, ProgressStore(folder / "progreso.json"))

    def key(self, key: int, text: str = "") -> None:
        event = pygame.event.Event(pygame.KEYDOWN, key=key, unicode=text, mod=0)
        self.app.handle_event(event)

    def run(self, seconds: float) -> None:
        for _ in range(round(seconds / STEP)):
            self.app.scene.step()

    def photo(self, name: str) -> None:
        self.app.scene.draw(self.screen, 0.5)
        path = OUT / f"recorrido-{name}.png"
        pygame.image.save(self.screen, path)
        print(path)

    @property
    def menu(self) -> MenuScene:
        assert isinstance(self.app.scene, MenuScene), "no está en el menú"
        return self.app.scene

    @property
    def game(self) -> GameScene:
        assert isinstance(self.app.scene, GameScene), "no está en una partida"
        return self.app.scene


def play(walk: Walk) -> None:
    """Una partida entera del piloto, con su pausa, hasta la pantalla final."""
    game = walk.game
    pilot = DodgingPilot(0.1, random.Random(walk.seed))
    # El piloto maneja en vez del teclado.
    game.intent = lambda: pilot(game.world)
    walk.run(3)
    walk.photo("primera-partida")
    paused = toast = False
    while not game.world.game_over:
        game.step()
        elapsed = game.world.elapsed
        if game.world.hand:
            walk.run(0.4)
            walk.key(pygame.K_RETURN)
        elif game.toasts and not toast:
            toast = True
            walk.photo("aviso")
        elif elapsed >= PAUSE_AT and not paused:
            paused = True
            pause(walk)
        elif elapsed >= LONGEST:
            game.intent = pygame.Vector2
    assert paused, "la partida terminó antes de la pausa"
    walk.run(1)
    walk.photo("final")


def pause(walk: Walk) -> None:
    """Entra a la pausa, comprueba que el mundo no avance y vuelve."""
    game = walk.game
    walk.key(pygame.K_ESCAPE)
    before = game.world.steps
    walk.run(0.5)
    assert game.world.steps == before, "la pausa no detuvo el mundo"
    walk.photo("pausa")
    walk.key(pygame.K_ESCAPE)
    walk.run(1)
    assert game.world.steps > before, "el mundo no volvió de la pausa"


def main(seed: int) -> None:
    OUT.mkdir(exist_ok=True)
    pygame.init()
    with tempfile.TemporaryDirectory() as folder:
        walk = Walk(seed, Path(folder))
        walk.run(40)
        walk.photo("menu")
        for digit in str(seed):
            walk.key(getattr(pygame, f"K_{digit}"), digit)
        walk.key(pygame.K_RETURN)
        assert walk.game.seed == seed, "no jugó la semilla escrita"
        play(walk)

        first = walk.game.summary
        assert first is not None, "no hay resumen"
        print(first.share_text)
        print(f"hitos: {first.milestones} · récords: {first.records}")
        walk.key(pygame.K_RIGHT)
        walk.key(pygame.K_RETURN)
        assert walk.game.seed == seed, "no repitió la semilla"
        assert walk.game.world.steps == 0, "no empezó de nuevo"
        walk.run(1)
        walk.key(pygame.K_ESCAPE)
        walk.key(pygame.K_UP)
        walk.key(pygame.K_RETURN)
        assert walk.menu.progress.games == 2, "la partida dejada a medias no contó"
        saved = ProgressStore(Path(folder) / "progreso.json").load()
        assert saved == walk.app.progress, "lo guardado no es lo que se ve"

        # La opción que sigue a la semilla es el cuaderno.
        walk.key(pygame.K_DOWN)
        walk.key(pygame.K_DOWN)
        walk.key(pygame.K_RETURN)
        assert walk.menu.notebook is not None, "no abrió el cuaderno"
        for page in PAGES:
            walk.photo(f"cuaderno-{page.lower().replace('é', 'e')}")
            walk.key(pygame.K_RIGHT)
        walk.key(pygame.K_ESCAPE)
        assert walk.menu.notebook is None, "no cerró el cuaderno"
        walk.key(pygame.K_ESCAPE)
        assert not walk.app.running, "no salió"
    print("recorrido completo")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 1)
