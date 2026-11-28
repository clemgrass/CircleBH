"""Nace: cuántos puntos suelta un disparo, cuándo y hacia dónde (ADR 0034).

Las funciones son puras sobre el `spec` del arma, como las del camino en
`world/terms.py`, para que el arma, la voz y los tests usen lo mismo. Lo que un arma
recuerda entre disparos va en su `BirthMemory`.
"""

import math
from dataclasses import dataclass

from pygame.math import Vector2

from circlebh.balance import (
    CadenceSpec,
    CentroidAim,
    CooldownCadence,
    CopySpec,
    FanSpread,
    LastHitOrigin,
    MirrorCopy,
    MotionCadence,
    OriginSpec,
    ParallelCopy,
    RankedAim,
    RhythmCadence,
    RotatedSpread,
    SectorsSpread,
    SingleSpread,
    StepAim,
    WeaponSpec,
)
from circlebh.world.aim import aim_direction, ranked_target, targetable
from circlebh.world.clock import STEP
from circlebh.world.context import WeaponContext
from circlebh.world.enemy import Enemy
from circlebh.world.euclid import SIXTEENTHS, euclid


@dataclass
class BirthMemory:
    """Lo que un arma recuerda entre un disparo y el siguiente."""

    last_angle: float | None = None
    """El ángulo del último disparo, en radianes. `None` si no ha disparado."""

    last_hit: tuple[Vector2, int] | None = None
    """Dónde y en qué paso del mundo pegó por última vez una bala del arma."""


def fires_now(
    cadence: CadenceSpec, context: WeaponContext, steps_since_last: int
) -> bool:
    """Si la cadencia dispara en este paso, `steps_since_last` pasos después del último
    disparo. Ninguna dispara dos veces en un mismo paso.

    - `cooldown`: cuando pasaron `seconds`, en pasos enteros.
    - `motion`: igual, con `seconds·(1 + rate·s/s_max)` y `s` tu rapidez de este paso.
    - `rhythm`: en el primer paso de cada semicorchea que golpea en `E(hits, 16)`.
    """
    if steps_since_last < 1:
        return False
    match cadence:
        case CooldownCadence(seconds=seconds):
            return steps_since_last >= _steps(seconds)
        case MotionCadence(seconds=seconds, rate=rate):
            share = context.player_velocity.length() / context.player_speed
            return steps_since_last >= _steps(seconds * (1 + rate * share))
        case RhythmCadence(hits=hits):
            sixteenth = context.bar_seconds / SIXTEENTHS
            now = math.floor(context.steps * STEP / sixteenth)
            before = math.floor((context.steps - 1) * STEP / sixteenth)
            pattern = euclid(min(hits, SIXTEENTHS), SIXTEENTHS)
            return now != before and pattern[now % SIXTEENTHS]


def _steps(seconds: float) -> int:
    """`seconds` en pasos enteros, al menos uno."""
    return max(1, round(seconds / STEP))


def points_per_shot(spec: WeaponSpec) -> int:
    """Cuántos puntos suelta cada disparo, a lo más: los del reparto, por dos en cada
    copia. Con sectores, cuenta todos, aunque alguno esté vacío."""
    match spec.birth.spread:
        case SingleSpread():
            directions = 1
        case RotatedSpread(count=n) | SectorsSpread(count=n) | FanSpread(count=n):
            directions = max(1, n)
    return directions << len(spec.birth.copies)


def shot_interval(cadence: CadenceSpec, bar_seconds: float) -> float:
    """Los segundos medios entre un disparo y el siguiente: `seconds`, o un compás
    repartido entre los golpes del ritmo. Con `motion`, el del jugador quieto."""
    match cadence:
        case CooldownCadence(seconds=seconds) | MotionCadence(seconds=seconds):
            return seconds
        case RhythmCadence(hits=hits):
            return bar_seconds / max(1, hits)


def copy_variants(copies: tuple[CopySpec, ...]) -> list[tuple[float, bool]]:
    """Las variantes de cada punto, como `(corrimiento por n̂, reflejado)`, en el orden
    de `copies`: cada paralela duplica en `±d`, y cada reflejo, con la normal invertida
    (que también invierte el corrimiento)."""
    variants = [(0.0, False)]
    for copy in copies:
        match copy:
            case ParallelCopy(distance=d):
                variants = [(s + side, m) for s, m in variants for side in (d, -d)]
            case MirrorCopy():
                variants = [v for s, m in variants for v in ((s, m), (-s, not m))]
    return variants


def shot_origin(
    origin: OriginSpec, player: Vector2, memory: BirthMemory, steps: int
) -> Vector2:
    """Dónde nace el disparo: en el jugador o, con `last_hit`, donde pegó el último, si
    fue hace menos de `window` segundos (N13)."""
    match origin:
        case LastHitOrigin(window=window) if memory.last_hit is not None:
            point, step = memory.last_hit
            if (steps - step) * STEP < window:
                return Vector2(point)
    return Vector2(player)


def spread_directions(
    spec: WeaponSpec,
    u: Vector2,
    rank: int,
    origin: Vector2,
    enemies: list[Enemy],
    *,
    frame_velocity: Vector2 | None = None,
) -> list[Vector2]:
    """Las direcciones de los puntos del disparo, a partir de `û` (N1, N2 y N3). La
    primera es `û`, salvo con sectores, que solo disparan a los que tienen enemigo.
    `frame_velocity` es la del marco de la bala, como en `aim_unit`."""
    match spec.birth.spread:
        case SingleSpread():
            return [Vector2(u)]
        case RotatedSpread(count=n):
            return [u.rotate_rad(math.tau * j / n) for j in range(max(1, n))]
        case FanSpread(count=n, width=width):
            if n <= 1:
                return [Vector2(u)]
            return [u.rotate_rad(width * (j / (n - 1) - 0.5)) for j in range(n)]
        case SectorsSpread(count=n):
            frame = frame_velocity or Vector2()
            return _sector_directions(spec, u, rank, n, origin, enemies, frame)


def _sector_directions(
    spec: WeaponSpec,
    u: Vector2,
    rank: int,
    n: int,
    origin: Vector2,
    enemies: list[Enemy],
    frame: Vector2,
) -> list[Vector2]:
    """Una dirección por sector con enemigos, hacia el más cercano del sector. El sector
    `j` está centrado en `θ₀ + 2πj/n + π/n·rank`, con `θ₀` el ángulo de `û`."""
    n = max(1, n)
    width = math.tau / n
    start = math.atan2(u.y, u.x) + width / 2 * rank - width / 2
    nearest: dict[int, Enemy] = {}
    for enemy in targetable(origin, enemies):
        offset = enemy.position - origin
        angle = (math.atan2(offset.y, offset.x) - start) % math.tau
        sector = min(n - 1, int(angle // width))
        best = nearest.get(sector)
        if (
            best is None
            or offset.length_squared() < (best.position - origin).length_squared()
        ):
            nearest[sector] = enemy
    return [
        aim_direction(spec, origin, enemy.position, enemy.velocity - frame)
        for _, enemy in sorted(nearest.items())
    ]


def aim_unit(
    spec: WeaponSpec,
    origin: Vector2,
    enemies: list[Enemy],
    rank: int,
    memory: BirthMemory,
    *,
    frame_velocity: Vector2 | None = None,
) -> Vector2 | None:
    """El `û` del disparo de `fₖ` (`rank = k − 1`) desde `origin`, o `None` si no
    dispara:

    - `ranked`: hacia el `k`-ésimo según su orden, con `aim_direction`;
    - `step`: `ψ` más allá del último disparo, sin mirar enemigos. El primero sale hacia
      el más cercano, o hacia `+x` sin enemigos: siempre dispara;
    - `centroid`: hacia el centro de masa de los apuntables a menos de `ρ`, con su
      velocidad media. Sin ninguno, o con el centro en `origin`, no dispara.

    `frame_velocity` es la velocidad del marco en que vive la bala: la tuya con
    `follow` (V6). Se apunta con la velocidad del objetivo relativa a ese marco.
    """
    frame = frame_velocity or Vector2()
    match spec.birth.aim:
        case RankedAim(order=order):
            target = ranked_target(origin, enemies, rank, order)
            if target is None:
                return None
            velocity = target.velocity - frame
            return aim_direction(spec, origin, target.position, velocity)
        case StepAim(angle=angle):
            if memory.last_angle is not None:
                turned = memory.last_angle + angle
                return Vector2(math.cos(turned), math.sin(turned))
            nearest = ranked_target(origin, enemies, 0)
            if nearest is None:
                return Vector2(1, 0)
            return (nearest.position - origin).normalize()
        case CentroidAim(radius=radius):
            return _centroid_unit(spec, origin, enemies, radius, frame)


def _centroid_unit(
    spec: WeaponSpec,
    origin: Vector2,
    enemies: list[Enemy],
    radius: float,
    frame: Vector2,
) -> Vector2 | None:
    """Hacia el centro de masa de los apuntables a menos de `radius` de `origin`."""
    group = [
        e
        for e in targetable(origin, enemies)
        if e.position.distance_to(origin) < radius
    ]
    if not group:
        return None
    center = sum((e.position for e in group), Vector2()) / len(group)
    if center.distance_squared_to(origin) == 0:
        return None
    velocity = sum((e.velocity for e in group), Vector2()) / len(group)
    return aim_direction(spec, origin, center, velocity - frame)
