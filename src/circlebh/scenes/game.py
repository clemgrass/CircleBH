"""La partida en pantalla: lee la entrada, avanza `world` paso a paso y lo dibuja."""

import math
import random
from collections import deque
from collections.abc import Callable
from dataclasses import replace

import pygame
import pygame._sdl2.controller as sdl_controller
from pygame.math import Vector2

from circlebh.balance import BALANCE
from circlebh.cli import RunOptions
from circlebh.controls import (
    HandCommand,
    axis_to_unit,
    combine,
    is_pause,
    is_restart,
    keyboard_intent,
    stick_intent,
)
from circlebh.pilot import pilot_intent
from circlebh.progress import MILESTONES, Progress, RunLog, record
from circlebh.render.filters import apply_filter
from circlebh.render.hud import (
    draw_coordinates,
    draw_experience_border,
    ease_toward,
)
from circlebh.render.palette import DARK
from circlebh.render.plane import draw_axes, draw_grid, draw_letterbox
from circlebh.render.text import clock_text, draw_text
from circlebh.render.world_view import draw_world
from circlebh.replay import RECORDINGS, Recorder, act, save_new
from circlebh.scenes.death import (
    EFFECT_STEPS,
    DeathScreen,
    Summary,
    formulas,
    summarize,
)
from circlebh.scenes.hand import HandScene
from circlebh.scenes.menu import MENU_AT, MenuList, draw_shade
from circlebh.scenes.music import Soundtrack
from circlebh.scenes.scenarios import SCENARIOS, Scenario
from circlebh.seeds import next_seed
from circlebh.settings import Settings
from circlebh.viewport import Viewport, between, camera_center
from circlebh.world.cards import Offer
from circlebh.world.clock import STEP
from circlebh.world.director import bar_at, start_from
from circlebh.world.enemy import Enemy
from circlebh.world.experience import Orb, level_cost
from circlebh.world.game import World
from circlebh.world.swarm import lattice

DEMO_RESTART_STEPS = round(2.0 / STEP)
"""En la demo y las capturas, cuántos pasos se ve la muerte antes de reiniciar: 2 s."""
MILESTONE_STEPS = 30
"""Cada cuántos pasos se mira si se cumplió un hito: medio segundo."""
TOAST_STEPS = round(3.0 / STEP)
"""Cuánto se ve el aviso de un hito: 3 s."""
TUTORIAL_SECONDS = 8.0
"""Cuánto se ve la ayuda en la primera partida."""
PAUSE_ALPHA = 190
"""Cuánto se oscurece la partida en pausa, de 0 a 255."""
PAUSE_ITEMS = ("Seguir", "Otra partida", "La misma semilla", "Volver al menú")
END_ITEMS = ("Otra partida", "La misma semilla", "Copiar la semilla", "Menú")


class Gamepads:
    """Los controles conectados. Se pueden conectar y desconectar con el juego abierto.

    Usa la API de controles de SDL, con el layout con nombre (ADR 0019). Es el único
    módulo del juego que la toca; fuera del juego, solo `tools/diagnostico_control.py`.
    Cada control se guarda con el `instance_id` de su
    joystick: el alta trae `device_index` y la baja trae `instance_id`.
    """

    def __init__(self) -> None:
        sdl_controller.init()
        self._pads: dict[int, sdl_controller.Controller] = {}

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.CONTROLLERDEVICEADDED:
            try:
                pad = sdl_controller.Controller(event.device_index)
            except pygame.error:
                # Se desconectó entre el aviso y la apertura: llega su baja y listo.
                return
            self._pads[pad.as_joystick().get_instance_id()] = pad
        elif (
            event.type == pygame.CONTROLLERDEVICEREMOVED
            and event.instance_id in self._pads
        ):
            # Hay que soltarlo: un control quitado sigue devolviendo su último valor,
            # y un stick inclinado al desconectar movería al jugador para siempre.
            self._pads.pop(event.instance_id).quit()

    def intents(self, deadzone: float) -> list[Vector2]:
        """La intención de cada control conectado: el stick izquierdo y la cruceta."""
        intents = []
        for pad in self._pads.values():
            if not pad.attached():
                continue
            x = axis_to_unit(pad.get_axis(pygame.CONTROLLER_AXIS_LEFTX))
            y = axis_to_unit(pad.get_axis(pygame.CONTROLLER_AXIS_LEFTY))
            intents.append(stick_intent(x, y, deadzone))
            intents.append(
                keyboard_intent(
                    left=pad.get_button(pygame.CONTROLLER_BUTTON_DPAD_LEFT),
                    right=pad.get_button(pygame.CONTROLLER_BUTTON_DPAD_RIGHT),
                    up=pad.get_button(pygame.CONTROLLER_BUTTON_DPAD_UP),
                    down=pad.get_button(pygame.CONTROLLER_BUTTON_DPAD_DOWN),
                )
            )
        return intents


def keys_intent() -> Vector2:
    """WASD y flechas."""
    keys = pygame.key.get_pressed()
    return keyboard_intent(
        left=keys[pygame.K_a] or keys[pygame.K_LEFT],
        right=keys[pygame.K_d] or keys[pygame.K_RIGHT],
        up=keys[pygame.K_w] or keys[pygame.K_UP],
        down=keys[pygame.K_s] or keys[pygame.K_DOWN],
    )


class GameScene:
    """La partida en pantalla: la pausa, el final y los reinicios. En la demo, el
    escenario manda.

    Al morir, `world` se detiene y la escena sigue contando pasos para el efecto de
    muerte. Cuando termina el efecto, salen el resumen y sus opciones, y R o X empiezan
    otra partida. En la demo, empieza sola tras `DEMO_RESTART_STEPS`.
    """

    def __init__(
        self,
        options: RunOptions,
        settings: Settings,
        *,
        sound: Soundtrack | None = None,
        gamepads: Gamepads | None = None,
        progress: Progress | None = None,
        on_finish: Callable[[Progress], None] | None = None,
        on_menu: Callable[[], None] | None = None,
    ) -> None:
        """`progress` es lo guardado hasta ahora, `on_finish` recibe el progreso con la
        partida sumada, y `on_menu` vuelve al menú. La demo no usa ninguno de los tres:
        no lee ni escribe el progreso (ADR 0039)."""
        self.options = options
        self.settings = settings
        self.demo: Scenario | None = (
            SCENARIOS[options.scenario] if options.demo else None
        )
        self.gamepads = gamepads
        self.progress = progress if progress is not None else Progress()
        self._on_finish = on_finish
        self._on_menu = on_menu
        self.sound = sound if sound is not None else Soundtrack(options, settings)
        # ADR 0023: el fondo negro de fábrica, o su negativo si el jugador lo pide. Un
        # escenario puede pedirlo, para capturar las dos versiones.
        inverted = settings.accessibility.invert_colors or (
            self.demo is not None and self.demo.inverted
        )
        self.palette = DARK.inverted() if inverted else DARK
        self.death_screen = DeathScreen(self.palette)
        self.game = 0
        """Cuántas veces se reinició: la primera partida es la 0."""
        self.start(options.seed)

    def start(self, seed: int) -> None:
        """Empieza una partida nueva con `seed`. La semilla se imprime para repetirla."""
        print(f"semilla: {seed}")
        self.seed = seed
        demo = self.demo
        # Para el desarrollo, el tema puede partir en otra sección (decisión 75).
        section = self.settings.debug.start_section if demo is None else demo.section
        balance = replace(BALANCE, director=start_from(BALANCE.director, section))
        self.world = World(
            balance,
            random.Random(seed),
            lethal=demo is None or demo.lethal,
            armed=demo is None or demo.armed,
        )
        if demo is not None and demo.crowd:
            spec = BALANCE.enemies[demo.crowd_enemy]
            center = Vector2(demo.crowd_center)
            crowd = [
                Enemy(spec, p) for p in lattice(center, demo.crowd, demo.crowd_spacing)
            ]
            for enemy in crowd:
                for k in demo.crowd_wounded:
                    enemy.remove_edge(k)
            self.world.enemies += crowd
        if demo is not None and demo.guest is not None:
            guest = Enemy(BALANCE.enemies[demo.guest], Vector2(demo.guest_at))
            for k in demo.guest_wounded:
                guest.remove_edge(k)
            self.world.enemies.append(guest)
        if demo is not None:
            self.world.orbs += [Orb(Vector2(x, y), value) for x, y, value in demo.orbs]
            for card, weapon, value in demo.cards:
                self.world.take(Offer(card, weapon, value))
        self.recorder = Recorder(self.world, seed) if self.options.record else None
        """Lo que anota la partida, con `--record`."""
        self.hand = HandScene(
            act=self._act,
            demo=demo is not None,
            # La demo elige con una `Random` propia, sembrada con la semilla de la
            # partida, como la simulación: nunca con la del mundo (decisión 13).
            chooser=random.Random(seed),
            moves=demo.hand_moves if demo is not None else (),
            resume_seconds=self.settings.hand.resume_seconds,
        )
        self.shown_levels = 0.0
        """Los niveles que muestra el borde, con su parte de la vuelta: sigue a la
        experiencia del mundo con una transición suave (decisión 12)."""
        self.dead_steps = 0
        self.log = RunLog()
        """Lo que va pasando en la partida, para el resumen y el progreso."""
        self.summary: Summary | None = None
        """Lo que dice la pantalla final, o `None` si la partida sigue."""
        self.pause_menu: MenuList | None = None
        """Las opciones de la pausa, o `None` si no está en pausa."""
        self.end_menu = MenuList(END_ITEMS)
        self.announced = set(self.progress.milestones)
        """Los hitos que ya se avisaron, o que ya estaban cumplidos."""
        self.toasts: deque[str] = deque()
        """Los hitos nuevos que esperan su aviso. El primero es el que se ve."""
        self.toast_steps = 0
        self.section = -1
        """La última sección anotada en la consola."""
        self.log_section()
        self.sound.start_game(seed)

    def log_section(self) -> None:
        """Anota en la consola la sección del tema cuando cambia, con su compás."""
        director = self.world.director
        if director.section_index != self.section:
            self.section = director.section_index
            bar = bar_at(self.world.steps, director.spec.bpm)
            print(f"compás {bar:.1f}: {director.section.name}")

    def restart(self) -> None:
        """Empieza la partida siguiente, con la semilla que le toca (`next_seed`)."""
        self.game += 1
        options = self.options
        self.start(
            next_seed(
                options.seed, self.game, demo=options.demo, fixed=options.seed_fixed
            )
        )

    def handle_event(
        self, event: pygame.event.Event, moved: HandCommand | None
    ) -> None:
        # En la demo no se lee la entrada: ni controles ni reinicio.
        if self.demo is not None:
            return
        if self.world.game_over:
            # Solo con el resumen ya a la vista: R o X a mitad de partida, o justo al
            # morir, no hacen nada. Así nadie se salta el tiempo que duró sin verlo.
            if self.dead_steps >= EFFECT_STEPS:
                self._handle_end(event, moved)
        elif self.pause_menu is not None:
            self._handle_pause(self.pause_menu, event, moved)
        elif is_pause(event):
            self.pause_menu = MenuList(PAUSE_ITEMS)
        else:
            self.hand.handle_event(self.world, event, moved)

    def _handle_pause(
        self, menu: MenuList, event: pygame.event.Event, moved: HandCommand | None
    ) -> None:
        if event.type == pygame.WINDOWFOCUSLOST:
            return
        choice = -1 if is_pause(event) else menu.handle_event(event, moved)
        match choice:
            case 0 | -1:
                self.pause_menu = None
                # Vuelve de a poco, como después de elegir una tarjeta (#124).
                self.hand.resume()
            case 1:
                self.finish()
                self.restart()
            case 2:
                self.finish()
                self.start(self.seed)
            case 3:
                self.leave()

    def _handle_end(self, event: pygame.event.Event, moved: HandCommand | None) -> None:
        match self.end_menu.handle_event(event, moved):
            case 0:
                self.restart()
            case 1:
                self.start(self.seed)
            case 2:
                self.end_menu.items[2] = self._copy_seed()
            case 3 | -1:
                self.leave()
            case None if is_restart(event):
                self.restart()

    def _copy_seed(self) -> str:
        """Deja la semilla y el resumen en el portapapeles, y devuelve cómo le fue."""
        assert self.summary is not None
        try:
            pygame.scrap.put_text(self.summary.share_text)
        except pygame.error:
            return "No se pudo copiar"
        return "Copiada"

    def leave(self) -> None:
        """Vuelve al menú, con la partida sumada al progreso."""
        self.finish()
        if self._on_menu is not None:
            self._on_menu()

    def finish(self) -> None:
        """Cierra la partida: arma el resumen y la suma al progreso, una sola vez. Sirve
        también para una que se deja a la mitad.

        No cuentan la demo ni una partida que partió en otra sección."""
        if self.summary is not None:
            return
        # Una partida dejada a la mitad no dice cuánto habría durado: no se guarda.
        if self.recorder is not None and self.world.game_over:
            print(f"grabada: {save_new(self.recorder.recording(), RECORDINGS)}")
        before = after = self.progress
        counts = self._on_finish is not None and self.world.steps > 0
        if counts and not self.settings.debug.start_section:
            after = record(before, self.log, self.world, self.seed)
        self.summary = summarize(
            self.world, self.seed, self.log.kills, self.log.boss_defeated, before, after
        )
        if after is not before and self._on_finish is not None:
            self.progress = after
            self._on_finish(after)

    def step(self) -> None:
        """Avanza `world` un paso con la intención de este momento, o cuenta la muerte.

        El tema avanza en todos los pasos, también con el jugador muerto, salvo en los
        que la mano detiene al mundo: en el frenado y en el arranque avanza con él, y
        con la mano abierta o en pausa, no. Se oye a la velocidad del mundo, cruzado con
        la música de la mano (decisión 16).
        """
        if self.pause_menu is not None:
            self.sound.step(self.world, advanced=False, rate=0.0, toward_hand=True)
            return
        advanced = True
        if not self.world.game_over:
            advanced = self.hand.step(self.world, self.advance)
            if self.world.game_over:
                self.finish()
        else:
            self.dead_steps += 1
            if self.demo is not None and self.dead_steps >= DEMO_RESTART_STEPS:
                self.restart()
        world = self.world
        cost = level_cost(world.level, world.balance.experience)
        target = world.level - 1 + world.experience / cost
        self.shown_levels = ease_toward(self.shown_levels, target, STEP)
        self._step_toasts()
        if world.game_over:
            rate, toward_hand = 1.0, False
        else:
            rate = self.hand.music_rate(world)
            toward_hand = bool(world.hand) or world.freezing > 0
        self.sound.step(world, advanced=advanced, rate=rate, toward_hand=toward_hand)

    def advance(self) -> None:
        """Un paso del mundo con la intención de este momento. Una partida nueva espera
        el compás de la música (R1, ADR 0026)."""
        if self.sound.waiting_for_bar:
            return
        intent = self.intent()
        if self.recorder is not None:
            self.recorder.move(intent)
        self.world.update(intent)
        self.log.listen(self.world)
        self.log_section()
        if self._on_finish is not None and self.world.steps % MILESTONE_STEPS == 0:
            so_far = record(self.progress, self.log, self.world, self.seed)
            new = [
                m
                for m in MILESTONES
                if m.key in so_far.milestones and m.key not in self.announced
            ]
            self.toasts += [m.title for m in new]
            self.announced |= {m.key for m in new}

    def _act(self, world: World, what: str, index: int) -> None:
        """Hace lo elegido con la mano y, si se está grabando, lo anota."""
        if self.recorder is not None:
            self.recorder.act(what, index)
        else:
            act(world, what, index)

    def _step_toasts(self) -> None:
        """Muestra cada aviso su tiempo, uno tras otro."""
        if not self.toasts:
            return
        self.toast_steps += 1
        if self.toast_steps >= TOAST_STEPS:
            self.toasts.popleft()
            self.toast_steps = 0

    def intent(self) -> Vector2:
        if self.demo is not None:
            return pilot_intent(self.world.steps) if self.demo.pilot else Vector2()
        deadzone = self.settings.controls.stick_deadzone
        pads = self.gamepads.intents(deadzone) if self.gamepads is not None else []
        return combine(keys_intent(), *pads)

    def viewport(self, screen: pygame.Surface, fraction: float = 1.0) -> Viewport:
        """La cámara de este frame: el jugador, donde se dibuja, más el desplazamiento,
        va al centro."""
        camera = self.settings.camera
        player = self.world.player
        target = between(player.previous, player.position, fraction)
        center = camera_center(target, camera.offset)
        return Viewport(screen.get_size(), camera.fov, center)

    def draw(self, screen: pygame.Surface, alpha: float | None = None) -> None:
        """Dibuja la partida. `alpha` es la parte del paso siguiente que ya transcurrió:
        lo que se mueve va entre sus dos últimos pasos (ADR 0038). Sin `alpha`, como en
        las capturas, cada cosa va donde está."""
        fraction = 1.0
        if alpha is not None and not self.world.game_over:
            # En pausa el reloj sigue, pero el mundo no: con `alpha`, temblaría.
            still = self.pause_menu is not None
            fraction = self.hand.fraction(self.world, 0.0 if still else alpha)
        viewport = self.viewport(screen, fraction)
        draw_letterbox(screen, viewport, self.palette)
        # Lo que cruza el borde del área útil, como un eje grueso o un círculo, no se
        # dibuja sobre las franjas.
        screen.set_clip(viewport.rect)
        if self.settings.visual.grid:
            draw_grid(screen, viewport, self.palette)
        draw_axes(screen, viewport, self.palette)
        draw_world(
            screen,
            self.world,
            viewport,
            self.palette,
            self.settings.debug.show_hitboxes,
            self.settings.bullets.fade,
            fraction,
        )
        if not self.world.game_over:
            # Al final, ese rincón es de las opciones.
            draw_coordinates(screen, viewport, self.world.player.position, self.palette)
        lap = self.shown_levels - math.floor(self.shown_levels)
        draw_experience_border(screen, viewport, lap, self.palette)
        self.hand.draw(screen, viewport, self.world, self.palette)
        self._draw_messages(screen, viewport)
        if self.world.game_over and self.summary is not None:
            player = self.world.player
            self.death_screen.draw(
                screen,
                viewport,
                (player.position, player.radius),
                self.dead_steps,
                self.summary,
                # En la demo la entrada no se lee: las opciones mentirían.
                self.end_menu if self.demo is None else None,
            )
        if self.pause_menu is not None:
            self._draw_pause(screen, viewport, self.pause_menu)
        screen.set_clip(None)
        chosen = self.demo.filter if self.demo is not None else ""
        apply_filter(screen, chosen or self.settings.visual.filter, self.palette)

    def _draw_messages(self, screen: pygame.Surface, viewport: Viewport) -> None:
        """El aviso de un hito y, en tu primera partida, cómo se juega."""
        if self.pause_menu is not None:
            return
        fg = self.palette.foreground
        if self.toasts and not self.world.game_over:
            light = self.palette.light.selection
            text = f"hito: {self.toasts[0]}"
            draw_text(screen, viewport, text, 24, (0.5, 0.09), light)
        first = self._on_finish is not None and self.progress.games == 0
        if first and self.world.elapsed < TUTORIAL_SECONDS and not self.world.hand:
            text = "Muévete con WASD, las flechas o el stick. Disparas solo."
            draw_text(screen, viewport, text, 24, (0.5, 0.78), fg)

    def _draw_pause(
        self, screen: pygame.Surface, viewport: Viewport, menu: MenuList
    ) -> None:
        """La pausa: `dt = 0`, las opciones y lo que llevas armado."""
        palette = self.palette
        dim = palette.background.lerp(palette.foreground, 0.65)
        draw_shade(screen, viewport, palette, PAUSE_ALPHA)
        draw_text(screen, viewport, "dt = 0", 60, (0.5, 0.13), palette.foreground)
        world = self.world
        facts = f"{clock_text(world.elapsed)} · nivel {world.level}"
        facts += f" · semilla {self.seed}"
        draw_text(screen, viewport, facts, 20, (0.5, 0.22), dim)
        for i, formula in enumerate(formulas(world)):
            draw_text(screen, viewport, formula, 20, (0.5, 0.29 + 0.05 * i), dim)
        menu.draw(screen, viewport, palette, MENU_AT)
