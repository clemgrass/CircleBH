"""El cuaderno: las figuras que viste, las ideas que tomaste, los hitos y los récords
(ADR 0039). Lo que falta se ve como un hueco: así se sabe cuánto queda por encontrar."""

import pygame
from pygame.math import Vector2

from circlebh.balance import BALANCE, CircleShape
from circlebh.controls import HandCommand, menu_command
from circlebh.progress import ENEMY_NOTES, MILESTONES, Progress
from circlebh.render.palette import Palette
from circlebh.render.text import clock_text, draw_text
from circlebh.viewport import Viewport
from circlebh.world.figures import local_lines

PAGES = ("Figuras", "Ideas", "Hitos", "Récords")
FIGURE_RADIUS = 20.0
"""El radio con que se dibuja cada figura, en unidades del plano."""
DIM = 0.45
"""Qué tanto se acerca al trazo, desde el fondo, lo que es de menos importancia."""
UNKNOWN = "?"
"""Lo que todavía no encuentras."""


class Notebook:
    """Las cuatro páginas, dibujadas encima del menú."""

    def __init__(self, progress: Progress) -> None:
        self.progress = progress
        self.page = 0

    def handle_event(
        self, event: pygame.event.Event, moved: HandCommand | None
    ) -> bool:
        """Cambia de página, o devuelve `True` si se pidió cerrar."""
        match menu_command(event, moved):
            case "left" | "up":
                self.page = (self.page - 1) % len(PAGES)
            case "right" | "down":
                self.page = (self.page + 1) % len(PAGES)
            case "back":
                return True
        return False

    def draw(
        self, screen: pygame.Surface, viewport: Viewport, palette: Palette
    ) -> None:
        fg = palette.foreground
        dim = palette.background.lerp(fg, DIM)
        for i, name in enumerate(PAGES):
            color = palette.light.selection if i == self.page else dim
            text = f"› {name}" if i == self.page else name
            draw_text(screen, viewport, text, 26, (0.2 + 0.2 * i, 0.07), color)
        match self.page:
            case 0:
                self._draw_figures(screen, viewport, palette)
            case 1:
                self._draw_ideas(screen, viewport, fg, dim)
            case 2:
                self._draw_milestones(screen, viewport, palette)
            case 3:
                self._draw_records(screen, viewport, fg, dim)
        draw_text(screen, viewport, "← → página · Esc volver", 16, (0.5, 0.96), dim)

    def _draw_figures(
        self, screen: pygame.Surface, viewport: Viewport, palette: Palette
    ) -> None:
        """Cada enemigo con su figura y su nombre desde que lo ves, y su idea desde que
        eliminas uno."""
        fg = palette.foreground
        dim = palette.background.lerp(fg, DIM)
        rows = (len(ENEMY_NOTES) + 1) // 2
        for i, (key, (name, idea)) in enumerate(ENEMY_NOTES.items()):
            x = 0.04 + 0.48 * (i // rows)
            y = 0.17 + 0.108 * (i % rows)
            if key not in self.progress.seen:
                draw_text(screen, viewport, UNKNOWN, 20, (x + 0.055, y), dim, align=0.0)
                continue
            _draw_figure(screen, viewport, palette, key, (x + 0.02, y))
            draw_text(screen, viewport, name, 20, (x + 0.055, y - 0.018), fg, align=0.0)
            known = key in self.progress.defeated
            text = idea if known else "Elimina uno para anotar su idea."
            draw_text(screen, viewport, text, 13, (x + 0.055, y + 0.02), dim, align=0.0)

    def _draw_ideas(
        self,
        screen: pygame.Surface,
        viewport: Viewport,
        fg: pygame.Color,
        dim: pygame.Color,
    ) -> None:
        """El título de cada tarjeta que tomaste, en el orden del balance."""
        columns = 5
        rows = -(-len(BALANCE.cards) // columns)
        for i, (key, card) in enumerate(BALANCE.cards.items()):
            at = (0.03 + 0.19 * (i // rows), 0.15 + 0.049 * (i % rows))
            known = key in self.progress.cards
            text, color = (card.title, fg) if known else (UNKNOWN, dim)
            draw_text(screen, viewport, text, 14, at, color, align=0.0)

    def _draw_milestones(
        self, screen: pygame.Surface, viewport: Viewport, palette: Palette
    ) -> None:
        """Cada hito y cómo se cumple. Los escondidos lo callan hasta que se cumplen."""
        fg = palette.foreground
        dim = palette.background.lerp(fg, DIM)
        rows = (len(MILESTONES) + 1) // 2
        for i, milestone in enumerate(MILESTONES):
            done = milestone.key in self.progress.milestones
            x = 0.06 + 0.47 * (i // rows)
            y = 0.17 + 0.094 * (i % rows)
            title = milestone.title if done or not milestone.hidden else "?"
            how = milestone.how if done or not milestone.hidden else "Se descubre."
            color = palette.light.selection if done else fg
            _draw_mark(screen, viewport, (x, y), color, filled=done)
            draw_text(
                screen, viewport, title, 20, (x + 0.022, y - 0.016), color, align=0.0
            )
            draw_text(screen, viewport, how, 14, (x + 0.022, y + 0.02), dim, align=0.0)

    def _draw_records(
        self,
        screen: pygame.Surface,
        viewport: Viewport,
        fg: pygame.Color,
        dim: pygame.Color,
    ) -> None:
        p = self.progress
        seed = f" · semilla {p.best_seed}" if p.best_seed >= 0 else ""
        rows = (
            ("La partida más larga", clock_text(p.best_seconds) + seed),
            ("Lo más que duraste en el infinito", clock_text(p.best_endless)),
            ("El nivel más alto", str(p.best_level)),
            ("Partidas", str(p.games)),
            ("Eliminados", str(p.kills)),
            ("Figuras", f"{len(p.seen)} de {len(ENEMY_NOTES)}"),
            ("Ideas", f"{len(p.cards)} de {len(BALANCE.cards)}"),
            ("Hitos", f"{len(p.milestones)} de {len(MILESTONES)}"),
        )
        for i, (label, value) in enumerate(rows):
            y = 0.2 + 0.085 * i
            draw_text(screen, viewport, label, 22, (0.48, y), dim, align=1.0)
            draw_text(screen, viewport, value, 22, (0.52, y), fg, align=0.0)


def _draw_figure(
    screen: pygame.Surface,
    viewport: Viewport,
    palette: Palette,
    key: str,
    at: tuple[float, float],
) -> None:
    """La figura entera del enemigo `key`, con su centro en `at`."""
    spec = BALANCE.enemies[key]
    color = palette.accent if spec.phantom else palette.foreground
    left, top, width, height = viewport.rect
    center = Vector2(left + width * at[0], top + height * at[1])
    radius = FIGURE_RADIUS * viewport.scale
    line = viewport.width(1.5)
    if isinstance(spec.shape, CircleShape):
        pygame.draw.circle(screen, color, center, radius * 0.6, line)
    for a, b in local_lines(spec.shape, radius):
        # En el plano, la Y crece hacia arriba.
        pygame.draw.line(
            screen,
            color,
            center + Vector2(a.x, -a.y),
            center + Vector2(b.x, -b.y),
            line,
        )


def _draw_mark(
    screen: pygame.Surface,
    viewport: Viewport,
    at: tuple[float, float],
    color: pygame.Color,
    *,
    filled: bool,
) -> None:
    """Un punto relleno si se cumplió, y un círculo vacío si no."""
    left, top, width, height = viewport.rect
    center = (left + width * at[0], top + height * at[1])
    line = 0 if filled else viewport.width(1.5)
    pygame.draw.circle(screen, color, center, viewport.width(6), line)
