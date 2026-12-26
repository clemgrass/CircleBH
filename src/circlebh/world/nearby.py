"""Los vecinos de un tramo: a qué enemigos podría tocar una bala en un paso, sin medirla
contra todos (ADR 0006 y 0040).

`Enemy.touched_by` mide el tramo de la bala en el marco del enemigo, que también se corre
y gira. Aquí va una cota segura de eso en el plano. Sea `B` el final del tramo visto desde
el centro de la figura, `Δ` lo que se movió uno respecto del otro y `φ` lo que giró el
enemigo. Si el tramo toca el círculo de radio `E`, entonces

    |B| ≤ (E + (1 + φ)·|Δ|) / (1 − φ) ≤ q·(E + |Δ|),   con q = (1 + φ)/(1 − φ)

Con `φ ≤ TURN`, `q ≤ SLACK`. A los pocos que giran más que eso se los mide siempre.
"""

import math
from collections import defaultdict

from pygame.math import Vector2

from circlebh.world.enemy import Enemy
from circlebh.world.polygon import ENVELOPE_SLACK
from circlebh.world.rigid import to_world

CELL = 128.0
"""El lado de la celda. No cambia el resultado, solo cuánto cuesta."""

TURN = 1 / 9
"""Cuánto puede girar un enemigo en un paso, en radianes, para acotarlo: unos 6,7 rad/s."""

SLACK = 1.25
"""`(1 + TURN)/(1 − TURN)`."""


class Nearby:
    """Los enemigos de un paso, repartidos en celdas por todo lo que podrían alcanzar."""

    def __init__(self, enemies: list[Enemy]) -> None:
        self.enemies = enemies
        self._bounds: list[tuple[Vector2, float]] = []
        """El centro de cada figura y hasta dónde la podría tocar un punto quieto. Es
        infinito en los que giran demasiado en un paso para acotarlos."""
        self._always: list[int] = []
        """Esos mismos, que no caben en ninguna celda."""
        self._cells: defaultdict[tuple[int, int], list[int]] = defaultdict(list)
        for index, enemy in enumerate(enemies):
            center = to_world(enemy.offset, enemy.position, enemy.angle)
            before = to_world(enemy.offset, enemy.previous, enemy.previous_angle)
            if not (math.isfinite(center.x) and math.isfinite(center.y)):
                raise ValueError(f"la posición {index} no es finita: {center}")
            if abs(enemy.angle - enemy.previous_angle) > TURN:
                self._always.append(index)
                self._bounds.append((center, math.inf))
                continue
            envelope = enemy.spec.radius + ENVELOPE_SLACK
            reach = SLACK * (envelope + center.distance_to(before))
            self._bounds.append((center, reach))
            for cell in cells_around(center, reach):
                self._cells[cell].append(index)

    def to_segment(self, start: Vector2, end: Vector2, radius: float) -> list[Enemy]:
        """Los que podría tocar el tramo `start→end` de una bala de radio `radius`, en
        el orden de la lista. Pueden sobrar, pero nunca falta uno."""
        reach = SLACK * (radius + start.distance_to(end))
        found = set(self._always)
        for cell in cells_around(end, reach):
            if cell in self._cells:
                found.update(self._cells[cell])
        near = []
        for index in sorted(found):
            center, enemy_reach = self._bounds[index]
            if end.distance_to(center) <= enemy_reach + reach:
                near.append(self.enemies[index])
        return near

    def is_empty(self, cells: list[tuple[int, int]]) -> bool:
        """Si ningún enemigo podría tocar esas celdas en este paso."""
        return not self._always and not any(cell in self._cells for cell in cells)


def cells_around(center: Vector2, reach: float) -> list[tuple[int, int]]:
    """Las celdas que toca el cuadrado de centro `center` y medio lado `reach`."""
    left, right = _span(center.x, reach)
    bottom, top = _span(center.y, reach)
    return [(x, y) for x in range(left, right + 1) for y in range(bottom, top + 1)]


def _span(at: float, reach: float) -> tuple[int, int]:
    """La primera y la última celda que cubre `[at − reach, at + reach]` en un eje."""
    return math.floor((at - reach) / CELL), math.floor((at + reach) / CELL)
