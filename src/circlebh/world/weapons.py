"""Las armas: disparan solas desde el jugador.

Toda arma hereda de `Weapon` y avanza con `update`, un paso de `STEP` a la vez (ADR 0005).
Cada arma lee su `spec` en cada paso, así que mejorarla es reemplazar su `spec`. Dónde
está lo que dispara sale de su camino, en `world/terms.py` (ADR 0034).

Todo ataque es un punto (ADR 0033): las armas `f₁` a `f₄` son `ProjectileWeapon`, y
la `k`-ésima apunta al `k`-ésimo enemigo más cercano.
"""

import math
from abc import ABC, abstractmethod

from pygame.math import Vector2

from circlebh.balance import (
    Balance,
    EnemyAnchor,
    FollowAnchor,
    RankedAim,
    RhythmCadence,
    WeaponSpec,
)
from circlebh.world.aim import ranked_target
from circlebh.world.birth import (
    BirthMemory,
    aim_unit,
    copy_variants,
    fires_now,
    shot_interval,
    shot_origin,
    spread_directions,
)
from circlebh.world.bullets import Bullet, TrailPoint, make_bullet, trail_point
from circlebh.world.collisions import segment_touches_circle
from circlebh.world.context import WeaponContext
from circlebh.world.enemy import Enemy
from circlebh.world.events import Event, Hit, Shot
from circlebh.world.rebirth import Strike, on_end, on_hit, orbit_bite
from circlebh.world.terms import has_advance

NEVER = 10**9
"""Pasos desde el último disparo de un arma que todavía no dispara."""


class Weapon(ABC):
    """La base de toda arma."""

    def __init__(self, spec: WeaponSpec) -> None:
        self.spec = spec

    @abstractmethod
    def update(self, context: WeaponContext) -> list[Event]:
        """Avanza un paso. Devuelve los eventos del paso: disparos y golpes."""


def check_weapons(balance: Balance) -> None:
    """Rechaza al crear el mundo un arma imposible, o que el código todavía no sabe
    armar, nombrando el campo, para que un dato del balance no quede ignorado en
    silencio (ADR 0034)."""
    spec = balance.weapon
    impossible = [
        ("reach", spec.reach <= 0, "tiene que ser mayor que 0"),
        ("tau", spec.tau <= 0, "tiene que ser mayor que 0"),
        ("lifetime", spec.lifetime < 0, "no puede ser negativa"),
        (_cadence_field(spec), shot_interval(spec.birth.cadence, 1.0) <= 0, "> 0"),
        ("payload.lines", spec.payload.lines < 1, "quita al menos una"),
        # Foco 4 del plan: sin avance ni duración, la bala nunca termina.
        ("lifetime", not has_advance(spec) and spec.lifetime == 0, "sin avance, > 0"),
        # El ancla en el enemigo la pone `orbit` al pegar (P8).
        ("anchor", isinstance(spec.anchor, EnemyAnchor), "la base no se ancla a uno"),
    ]
    for field, rejected, reason in impossible:
        if rejected:
            raise ValueError(f"weapon.{field}: {reason}")


def _cadence_field(spec: WeaponSpec) -> str:
    """El número que fija la cadencia: los golpes del ritmo, o sus segundos."""
    if isinstance(spec.birth.cadence, RhythmCadence):
        return "birth.cadence.hits"
    return "birth.cadence.seconds"


def _home(bullet: Bullet, context: WeaponContext) -> bool:
    """Si la bala que vuelve (T3) ya te tocó: su tramo entró a tu círculo."""
    return segment_touches_circle(
        bullet.previous,
        bullet.position,
        context.player_position,
        context.player_radius,
    )


class ProjectileWeapon(Weapon):
    """Un arma de puntos, `fₖ`: dispara según su cadencia hacia su enemigo
    (`ranked_target`), y cada punto sigue el camino de su `spec`."""

    def __init__(self, spec: WeaponSpec, rank: int) -> None:
        super().__init__(spec)
        self.rank = rank
        """`k − 1`: a qué enemigo apunta, contando desde el más cercano. `f₁` es 0."""
        self.bullets: list[Bullet] = []
        self.memory = BirthMemory()
        """Lo que recuerda entre disparos, como el ángulo del último."""
        self._since_last = NEVER
        """Pasos desde el último disparo. Parte en `NEVER`: dispara en el primer paso en
        que su cadencia y su objetivo lo dejen."""

    def update(self, context: WeaponContext) -> list[Event]:
        """Avanza las balas, aplica sus golpes, quita las que terminaron y, si toca,
        dispara desde el jugador.

        Si el tramo de una bala toca líneas de dos enemigos, golpea la primera que toca;
        si empatan, la del primero de la lista. El golpe quita la línea, y sus reacciones
        (`world/rebirth.py`) dicen si la bala sigue y qué hijas suelta. Sin reacciones,
        desaparece. Una bala que termina en este paso todavía golpea con su último tramo.

        La bala nueva, y las hijas, empiezan a moverse en el paso siguiente. Sin
        objetivo, o con su centro justo en el jugador, no dispara y queda lista.

        Devuelve un `Hit` por cada línea quitada y un `Shot` si disparó.
        """
        events: list[Event] = []
        remaining: list[Bullet] = []
        born: list[Bullet] = []
        for bullet in self.bullets:
            bullet.step(anchor=context.player_position, context=context)
            if isinstance(bullet, TrailPoint) and context.nearby.is_empty(bullet.cells):
                if not bullet.expired:
                    remaining.append(bullet)
                continue
            if bullet.drops_trail:
                born.append(trail_point(bullet))
            if bullet.orbiting is not None:
                # P8: gira fuera de sus líneas y le quita una por vuelta, sin morir.
                events += self._bite(bullet)
                if bullet.orbiting.alive and not bullet.expired:
                    remaining.append(bullet)
                continue
            near = context.nearby.to_segment(
                bullet.previous, bullet.position, bullet.size
            )
            strike = self._strike(bullet, near) if near else None
            if strike is not None:
                lines = bullet.spec.payload.lines
                for edge in strike.enemy.remove_edges(strike.edge, lines):
                    events.append(Hit(strike.enemy, edge))
                self.memory.last_hit = (strike.point, context.steps)
                keeps, children = on_hit(bullet, strike, context)
                born += children
                if keeps:
                    remaining.append(bullet)
            elif bullet.expired:
                born += on_end(bullet, context)
            elif not (bullet.returning and _home(bullet, context)):
                remaining.append(bullet)
        self.bullets = remaining + born
        self._since_last += 1
        cadence = self.spec.birth.cadence
        if fires_now(cadence, context, self._since_last) and self._fire(context):
            events.append(Shot(self))
        return events

    @staticmethod
    def _bite(bullet: Bullet) -> list[Event]:
        """El golpe por vuelta de la hija de una órbita, si toca en este paso."""
        edge = orbit_bite(bullet)
        if edge is None or bullet.orbiting is None:
            return []
        bullet.orbiting.remove_edge(edge)
        return [Hit(bullet.orbiting, edge)]

    @staticmethod
    def _strike(bullet: Bullet, enemies: list[Enemy]) -> Strike | None:
        """El golpe del último tramo de `bullet`, con su radio, sin quitar nada todavía.

        No golpea, en su primer paso, al enemigo donde nació. Con `pierce`, tampoco a los
        que ya golpeó: así no cuenta dos veces la línea de salida (spec del catálogo).
        La hija de un salto tampoco: va directo a su vecino.
        """
        newborn = bullet.born_on if bullet.steps <= 1 else None
        best: tuple[float, int, Enemy, int] | None = None
        size = bullet.size
        start, end = bullet.previous, bullet.position
        for index, enemy in enumerate(enemies):
            if enemy is newborn or bullet.skips(enemy):
                continue
            crossing = enemy.touched_by(start, end, size)
            if crossing is not None and (best is None or crossing[0] < best[0]):
                t, k = crossing
                best = (t, index, enemy, k)
        if best is None:
            return None
        t, _, enemy, k = best
        point = start.lerp(end, t)
        return Strike(enemy, k, point, enemy.line_normal(k, point))

    def _fire(self, context: WeaponContext) -> bool:
        """Dispara desde su origen (`shot_origin`), hacia donde diga su `aim`
        (`aim_unit`), un punto por cada dirección de su reparto, y devuelve `True`. Sin
        hacia dónde, o con todos los sectores vacíos, no dispara."""
        birth = self.spec.birth
        origin = shot_origin(
            birth.origin, context.player_position, self.memory, context.steps
        )
        enemies = context.enemies
        # Con `follow` (V6), la bala vive en tu marco: se apunta con la velocidad
        # relativa a ti.
        follows = isinstance(self.spec.anchor, FollowAnchor)
        frame = context.player_velocity if follows else Vector2()
        u = aim_unit(
            self.spec, origin, enemies, self.rank, self.memory, frame_velocity=frame
        )
        if u is None:
            return False
        directions = spread_directions(
            self.spec, u, self.rank, origin, enemies, frame_velocity=frame
        )
        if not directions:
            return False
        variants = copy_variants(birth.copies)
        # La persecución sigue al que apuntó el arma; sin `ranked`, al más cercano.
        target = (
            ranked_target(origin, enemies, self.rank, birth.aim.order)
            if isinstance(birth.aim, RankedAim)
            else None
        )
        for direction in directions:
            normal = Vector2(-direction.y, direction.x)
            for shift, mirrored in variants:
                self.bullets.append(
                    make_bullet(
                        origin + normal * shift,
                        direction,
                        self.spec,
                        mirrored=mirrored,
                        anchor=context.player_position,
                        target=target,
                    )
                )
        self.memory.last_angle = math.atan2(u.y, u.x)
        self._since_last = 0
        return True
