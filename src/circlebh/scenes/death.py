"""El final de la partida: un efecto corto al tocarte y, después, cómo te fue.

El efecto es solo visual: `world` ya se detuvo. Desde el jugador sale un anillo que
crece y se desvanece mientras la escena se oscurece. Al terminar, aparece el resumen:
cuánto duraste, tus funciones, los récords y los hitos nuevos, y la semilla para
repetirla o pasársela a alguien. El medio de la pantalla queda libre: ahí moriste.
"""

from dataclasses import dataclass

import pygame
from pygame.math import Vector2

from circlebh.progress import MILESTONES, Progress
from circlebh.render.cards import SUBSCRIPTS, weapon_formula
from circlebh.render.palette import Palette
from circlebh.render.text import clock_text, draw_text
from circlebh.scenes.menu import MenuList
from circlebh.viewport import Viewport
from circlebh.world.clock import STEP
from circlebh.world.game import World

EFFECT_STEPS = round(0.6 / STEP)
"""Cuántos pasos dura el efecto: 0,6 s."""
RING_GROWTH = 8.0
"""Al terminar el efecto, el anillo mide esta cantidad de veces el radio del jugador."""
RING_WIDTH = 2.0
"""Grosor del anillo, en unidades del plano: escala con la cámara."""
SHADE_ALPHA = 190
"""Cuánto se desvanece la escena hacia el fondo detrás del texto, de 0 a 255."""
DIM = 0.65
"""Qué tanto se acerca al trazo, desde el fondo, el texto de menos importancia."""


def formulas(world: World) -> tuple[str, ...]:
    """La función de cada arma, como quedó: `f₁(t) = p₀ + v·t·û`."""
    return tuple(
        weapon_formula(weapon.spec, name.translate(SUBSCRIPTS))
        for name, weapon in world.arsenal.items()
    )


@dataclass(frozen=True)
class Summary:
    """Lo que dice la pantalla final."""

    seed: int
    seconds: float
    endless: float
    """Los segundos en el infinito: 0 si no llegaste."""
    level: int
    kills: int
    boss: bool
    formulas: tuple[str, ...]
    records: tuple[str, ...] = ()
    """Los récords que batiste."""
    milestones: tuple[str, ...] = ()
    """Los títulos de los hitos que cumpliste en esta partida."""

    @property
    def share_text(self) -> str:
        """Lo que se copia para pasárselo a alguien. La semilla es el primer número:
        pegado en el menú, juega la misma partida."""
        parts = [
            "CircleBH",
            f"semilla {self.seed}",
            clock_text(self.seconds),
            f"nivel {self.level}",
            *self.formulas,
        ]
        return " · ".join(parts)


def summarize(
    world: World, seed: int, kills: int, boss: bool, before: Progress, after: Progress
) -> Summary:
    """El resumen de `world`, con lo que cambió entre `before` y `after`. En la primera
    partida no hay récord que batir."""
    records = []
    if before.games:
        if after.best_seconds > before.best_seconds:
            records.append("tu partida más larga")
        if after.best_endless > before.best_endless:
            records.append("tu mejor infinito")
        if after.best_level > before.best_level:
            records.append("tu nivel más alto")
    new = set(after.milestones) - set(before.milestones)
    return Summary(
        seed=seed,
        seconds=world.elapsed,
        endless=world.endless_steps * STEP,
        level=world.level,
        kills=kills,
        boss=boss,
        formulas=formulas(world),
        records=tuple(records),
        milestones=tuple(m.title for m in MILESTONES if m.key in new),
    )


class DeathScreen:
    """Dibuja el final encima de la partida congelada.

    Reusa la capa con transparencia, que es cara de crear en cada frame. Depende del
    tamaño del área útil, así que se rehace solo cuando cambia.
    """

    def __init__(self, palette: Palette) -> None:
        self._palette = palette
        self._layer = pygame.Surface((0, 0), pygame.SRCALPHA)

    def draw(
        self,
        screen: pygame.Surface,
        viewport: Viewport,
        player: tuple[Vector2, float],
        dead_steps: int,
        summary: Summary,
        menu: MenuList | None,
    ) -> None:
        """El efecto según los pasos desde la muerte, y el resumen cuando termina.

        `player` es la posición y el radio del jugador al morir. Sin `menu`, como en la
        demo, no hay opciones: ahí la entrada no se lee.
        """
        progress = min(dead_steps / EFFECT_STEPS, 1.0)
        left, top, width, height = viewport.rect
        if self._layer.get_size() != (width, height):
            self._layer = pygame.Surface((width, height), pygame.SRCALPHA)
        # La capa del tamaño del área útil lleva la sombra y el anillo.
        layer = self._layer
        layer.fill((*self._palette.background.rgb, round(SHADE_ALPHA * progress)))

        if progress < 1:
            position, radius = player
            x, y = viewport.to_screen(position)
            ring = radius * (1 + (RING_GROWTH - 1) * progress)
            fade = round(255 * (1 - progress))
            pygame.draw.circle(
                layer,
                (*self._palette.foreground.rgb, fade),
                (x - left, y - top),
                ring * viewport.scale,
                viewport.width(RING_WIDTH),
            )
        screen.blit(layer, (left, top))

        if progress == 1:
            self._draw_summary(screen, viewport, summary)
            if menu is not None:
                menu.draw(
                    screen,
                    viewport,
                    self._palette,
                    (0.17, 0.93),
                    size=22,
                    step=(0.22, 0),
                )

    def _draw_summary(
        self, screen: pygame.Surface, viewport: Viewport, summary: Summary
    ) -> None:
        fg = self._palette.foreground
        dim = self._palette.background.lerp(fg, DIM)
        light = self._palette.light.selection
        draw_text(
            screen,
            viewport,
            f"duraste {clock_text(summary.seconds)}",
            60,
            (0.5, 0.12),
            fg,
        )
        facts = [f"nivel {summary.level}", f"{summary.kills} eliminados"]
        if summary.boss:
            facts.append("jefe vencido")
        if summary.endless > 0:
            facts.append(f"en el infinito, {clock_text(summary.endless)}")
        draw_text(screen, viewport, " · ".join(facts), 24, (0.5, 0.215), fg)

        news = [f"récord: {text}" for text in summary.records]
        news += [f"hito: {title}" for title in summary.milestones]
        # Caben tres filas antes de llegar al centro.
        lines = [" · ".join(news[i : i + 3]) for i in range(0, len(news), 3)]
        for i, line in enumerate(lines[:3]):
            draw_text(screen, viewport, line, 20, (0.5, 0.28 + 0.045 * i), light)

        for i, formula in enumerate(summary.formulas):
            draw_text(screen, viewport, formula, 20, (0.5, 0.62 + 0.05 * i), dim)
        draw_text(screen, viewport, f"semilla {summary.seed}", 22, (0.5, 0.855), fg)
