"""El juego entero: qué escena está en pantalla, y lo que todas comparten, que son la
música, los controles y el progreso."""

from dataclasses import replace

import pygame

from circlebh.cli import RunOptions
from circlebh.controls import StickSteps
from circlebh.progress import Progress, ProgressStore
from circlebh.render.palette import DARK
from circlebh.scenes.game import Gamepads, GameScene
from circlebh.scenes.menu import MenuScene
from circlebh.scenes.music import Soundtrack
from circlebh.seeds import random_seed
from circlebh.settings import Settings


class App:
    """El menú o una partida. Con `--demo`, directo a la partida simulada, sin menú y
    sin progreso (ADR 0039)."""

    def __init__(
        self, options: RunOptions, settings: Settings, store: ProgressStore | None
    ) -> None:
        self.options = options
        self.settings = settings
        # La demo no lee ni escribe el progreso (ADR 0039).
        self.store = None if options.demo else store
        self.progress = Progress() if self.store is None else self.store.load()
        self.palette = DARK.inverted() if settings.accessibility.invert_colors else DARK
        self.sound = Soundtrack(options, settings)
        self.gamepads = None if options.demo else Gamepads()
        self.stick = StickSteps()
        self.running = True
        self.scene: MenuScene | GameScene
        if options.demo:
            self.scene = GameScene(options, settings, sound=self.sound)
        else:
            self.open_menu()

    def _seed(self) -> int:
        """La de `--seed` si se dio, o una al azar."""
        return self.options.seed if self.options.seed_fixed else random_seed()

    def open_menu(self) -> None:
        self.scene = MenuScene(
            self.settings,
            self.palette,
            self.sound,
            self.progress,
            seed=self._seed(),
            play=self.play,
            leave=self.close,
        )

    def play(self, seed: int | None) -> None:
        """Empieza una partida con `seed`. Sin ella, con la de `--seed` si se dio, o con
        una al azar."""
        fixed = seed is None and self.options.seed_fixed
        self.scene = GameScene(
            replace(
                self.options,
                seed=self._seed() if seed is None else seed,
                seed_fixed=fixed,
            ),
            self.settings,
            sound=self.sound,
            gamepads=self.gamepads,
            progress=self.progress,
            on_finish=self._save,
            on_menu=self.open_menu,
        )

    def _save(self, progress: Progress) -> None:
        self.progress = progress
        if self.store is not None:
            self.store.save(progress)

    def close(self) -> None:
        """Cierra el juego. Una partida a la mitad también cuenta."""
        if isinstance(self.scene, GameScene):
            self.scene.finish()
        self.running = False

    def handle_event(self, event: pygame.event.Event) -> None:
        demo_exit = (
            self.options.demo
            and event.type == pygame.KEYDOWN
            and event.key == pygame.K_ESCAPE
        )
        if event.type == pygame.QUIT or demo_exit:
            self.close()
            return
        if self.gamepads is not None:
            self.gamepads.handle_event(event)
        self.scene.handle_event(event, self.stick.command(event))
