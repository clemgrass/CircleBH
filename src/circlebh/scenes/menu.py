"""El menú principal, y la lista de opciones que también usan la pausa y el final.

Detrás del menú corre una partida de verdad, jugada por el piloto que esquiva (P1): lo
primero que se ve es el juego. No es la demo: no cuenta para el progreso.
"""

import random
from collections.abc import Callable, Sequence

import pygame

from circlebh.balance import BALANCE
from circlebh.controls import HandCommand, edit_seed, menu_command, seed_in
from circlebh.pilot import DodgingPilot, choose_at_random
from circlebh.progress import Progress
from circlebh.render.filters import apply_filter
from circlebh.render.palette import Palette
from circlebh.render.plane import draw_axes, draw_grid, draw_letterbox
from circlebh.render.text import draw_text
from circlebh.render.world_view import draw_world
from circlebh.scenes.music import Soundtrack
from circlebh.scenes.notebook import Notebook
from circlebh.seeds import random_seed
from circlebh.settings import Settings
from circlebh.viewport import Viewport, between, camera_center
from circlebh.world.clock import STEP
from circlebh.world.game import World

PILOT_SIGMA = 0.15
"""El error del piloto del menú, en radianes: juega bien, pero no perfecto."""
SHADE_ALPHA = 170
"""Cuánto se oscurece la partida de atrás, de 0 a 255."""
RESTART_STEPS = round(1.0 / STEP)
"""Cuánto se ve la muerte del piloto antes de que empiece otra partida: 1 s."""
MARKER = "›"
"""La marca de la opción elegida: no depende solo del color."""
UNSELECTED = 0.6
"""Qué tanto se acerca al trazo, desde el fondo, una opción sin elegir."""
MENU_AT = (0.5, 0.58)
"""Dónde va la primera opción del menú y de la pausa: bajo el centro, que es donde está
siempre el jugador."""


class MenuList:
    """Opciones en fila o en columna, con una elegida. Las flechas dan la vuelta."""

    def __init__(self, items: Sequence[str]) -> None:
        self.items = list(items)
        self.selected = 0

    def handle_event(
        self, event: pygame.event.Event, moved: HandCommand | None
    ) -> int | None:
        """Mueve la elección con `event`, o con la orden `moved` que dio el stick.
        Devuelve el índice si se eligió, −1 si se pidió volver, y `None` si no pasó nada
        de eso."""
        match menu_command(event, moved):
            case "up" | "left":
                self.selected = (self.selected - 1) % len(self.items)
            case "down" | "right":
                self.selected = (self.selected + 1) % len(self.items)
            case "choose":
                return self.selected
            case "back":
                return -1
        return None

    def draw(
        self,
        screen: pygame.Surface,
        viewport: Viewport,
        palette: Palette,
        at: tuple[float, float],
        *,
        size: float = 30.0,
        step: tuple[float, float] = (0.0, 0.075),
    ) -> None:
        """La primera opción va en `at`, y cada una de las que siguen, corrida en
        `step`. Las dos, en fracciones del área útil."""
        for i, item in enumerate(self.items):
            chosen = i == self.selected
            color = (
                palette.light.selection
                if chosen
                else palette.background.lerp(palette.foreground, UNSELECTED)
            )
            text = f"{MARKER} {item}" if chosen else item
            where = (at[0] + step[0] * i, at[1] + step[1] * i)
            draw_text(screen, viewport, text, size, where, color)


def draw_shade(
    screen: pygame.Surface, viewport: Viewport, palette: Palette, alpha: int
) -> None:
    """Desvanece lo que hay en el área útil hacia el fondo."""
    left, top, width, height = viewport.rect
    shade = pygame.Surface((width, height), pygame.SRCALPHA)
    shade.fill((*palette.background.rgb, alpha))
    screen.blit(shade, (left, top))


PLAY, SEED, NOTEBOOK, QUIT = range(4)
"""Las opciones del menú, en orden."""


class MenuScene:
    """El menú principal y, encima, el cuaderno."""

    def __init__(
        self,
        settings: Settings,
        palette: Palette,
        sound: Soundtrack,
        progress: Progress,
        *,
        seed: int,
        play: Callable[[int | None], None],
        leave: Callable[[], None],
    ) -> None:
        """`seed` es la de la partida de atrás. `play` empieza una partida con una
        semilla, o con una al azar si es `None`, y `leave` cierra el juego."""
        self.settings = settings
        self.palette = palette
        self.sound = sound
        self.progress = progress
        self._play = play
        self._leave = leave
        self.menu = MenuList(["Jugar", "", "Cuaderno", "Salir"])
        self.seed_text = str(progress.last_seed) if progress.last_seed >= 0 else ""
        """La semilla que se jugaría: parte con la de la última partida."""
        self._typed = False
        """Si ya se escribió en ella. La primera cifra reemplaza a la que venía."""
        self.notebook: Notebook | None = None
        self._start_background(seed)

    def _start_background(self, seed: int) -> None:
        """Empieza una partida del piloto."""
        self.world = World(BALANCE, random.Random(seed))
        self.chooser = random.Random(seed)
        self.pilot = DodgingPilot(PILOT_SIGMA, self.chooser)
        self.dead_steps = 0
        self.sound.start_game(seed)

    def handle_event(
        self, event: pygame.event.Event, moved: HandCommand | None
    ) -> None:
        if self.notebook is not None:
            if self.notebook.handle_event(event, moved):
                self.notebook = None
            return
        if self._edit_seed(event):
            return
        match self.menu.handle_event(event, moved):
            case 0:
                self._play(None)
            case 1 if self.seed_text:
                self._play(int(self.seed_text))
            case 2:
                self.notebook = Notebook(self.progress)
            case 3 | -1:
                self._leave()

    def _edit_seed(self, event: pygame.event.Event) -> bool:
        """Escribe, borra o pega en la semilla, y devuelve si `event` fue para eso.
        Escribir una cifra en cualquier parte del menú pasa a esa opción."""
        if event.type != pygame.KEYDOWN:
            return False
        if event.key == pygame.K_v and event.mod & pygame.KMOD_CTRL:
            text = seed_in(_clipboard())
        else:
            before = self.seed_text if self._typed else ""
            text = edit_seed(before, event)
            if text == before and event.key != pygame.K_BACKSPACE:
                return False
        self.seed_text, self._typed = text, True
        self.menu.selected = SEED
        return True

    def step(self) -> None:
        """Un paso de la partida de atrás. El piloto elige sus tarjetas al tiro: la mano
        y el frenado no se ven en el menú."""
        world = self.world
        if world.game_over:
            self.dead_steps += 1
            if self.dead_steps >= RESTART_STEPS:
                self._start_background(random_seed())
        elif not self.sound.waiting_for_bar:
            choose_at_random(world, self.chooser)
            world.update(self.pilot(world))
        self.sound.step(world, advanced=True, rate=1.0, toward_hand=False)

    def draw(self, screen: pygame.Surface, alpha: float | None = None) -> None:
        """Dibuja el menú sobre la partida del piloto. El cuaderno va sobre el fondo
        liso, porque tiene mucho texto chico."""
        world, palette = self.world, self.palette
        fraction = 1.0 if alpha is None or world.game_over else alpha
        player = world.player
        camera = self.settings.camera
        target = between(player.previous, player.position, fraction)
        center = camera_center(target, camera.offset)
        viewport = Viewport(screen.get_size(), camera.fov, center)
        draw_letterbox(screen, viewport, palette)
        screen.set_clip(viewport.rect)
        if self.notebook is not None:
            self.notebook.draw(screen, viewport, palette)
        else:
            if self.settings.visual.grid:
                draw_grid(screen, viewport, palette)
            draw_axes(screen, viewport, palette)
            fade = self.settings.bullets.fade
            draw_world(screen, world, viewport, palette, False, fade, fraction)
            draw_shade(screen, viewport, palette, SHADE_ALPHA)
            self._draw_menu(screen, viewport)
        screen.set_clip(None)
        apply_filter(screen, self.settings.visual.filter, palette)

    def _draw_menu(self, screen: pygame.Surface, viewport: Viewport) -> None:
        fg = self.palette.foreground
        dim = self.palette.background.lerp(fg, UNSELECTED)
        draw_text(screen, viewport, "CircleBH", 96, (0.5, 0.24), fg)
        draw_text(
            screen,
            viewport,
            "todo es un punto: p(t) = p₀ + v·t·û",
            22,
            (0.5, 0.35),
            dim,
        )
        self.menu.items[SEED] = f"Semilla: {self.seed_text or 'escribe una'}"
        self.menu.draw(screen, viewport, self.palette, MENU_AT)
        hint = "↑ ↓ moverse · Enter elegir · escribe o pega una semilla · F11 pantalla"
        draw_text(screen, viewport, hint, 16, (0.5, 0.94), dim)


def _clipboard() -> str:
    """El texto del portapapeles, o vacío si no se puede leer."""
    try:
        return str(pygame.scrap.get_text())
    except pygame.error:
        return ""
