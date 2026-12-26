"""Pega y termina: renacer (ADR 0034 y spec del catálogo de mejoras, "Pega: renacer").

Al pegar, la bala puede seguir, o morir y soltar otras: hijas que nacen en el punto del
golpe con `t = 0`, el mismo `spec` y la generación más uno. Así se escriben el rebote,
la refracción, el salto, la división y la órbita sin estado en la bala más allá de su
generación, a quién ya pegó y cuántos usos gastó de cada reacción.
"""

import math
from dataclasses import dataclass, replace

from pygame.math import Vector2

from circlebh.balance import (
    AdvanceTerm,
    BirthAnchor,
    BounceHit,
    BurstEnd,
    ChainHit,
    EnemyAnchor,
    HarmonicTerm,
    OrbitHit,
    PierceHit,
    PushHit,
    RefractHit,
    ReturnEnd,
    SplitHit,
    VanishEnd,
    WeaponSpec,
    WrapEnd,
)
from circlebh.world.aim import aim_direction, targetable
from circlebh.world.bullets import Bullet, make_bullet
from circlebh.world.clock import STEP
from circlebh.world.context import WeaponContext
from circlebh.world.enemy import Enemy


@dataclass(frozen=True)
class Strike:
    """Un golpe: a qué enemigo, qué línea, dónde y con qué normal."""

    enemy: Enemy
    """El enemigo golpeado."""

    edge: int
    """La línea golpeada, un índice de `enemy.figure`."""

    point: Vector2
    """Dónde fue, en el plano."""

    normal: Vector2
    """La normal de la línea en el plano, de largo 1 y hacia afuera del enemigo."""


def child(
    bullet: Bullet,
    point: Vector2,
    direction: Vector2,
    context: WeaponContext,
    *,
    spec: WeaponSpec | None = None,
    target: Enemy | None = None,
) -> Bullet:
    """Una hija de `bullet` que nace en `point` hacia `direction`, con `t = 0`, el mismo
    `spec` (o `spec`, si se da), la generación más uno, y lo que la madre ya pegó y
    gastó. No pega en su primer paso al enemigo donde nace (`born_on`), que es el último
    que golpeó la madre. Si persigue, persigue a `target`."""
    born = make_bullet(
        point,
        direction,
        spec or bullet.spec,
        mirrored=bullet.mirrored,
        anchor=context.player_position,
        target=target,
    )
    born.generation = bullet.generation + 1
    born.struck = bullet.struck
    born.spent = dict(bullet.spent)
    born.born_on = bullet.struck[-1] if bullet.struck else None
    return born


def on_hit(
    bullet: Bullet, strike: Strike, context: WeaponContext
) -> tuple[bool, list[Bullet]]:
    """Lo que pasa cuando `bullet` pega: si sigue, y las hijas que suelta, en el orden
    fijo del ADR 0034:

    1. `push` actúa en cada golpe;
    2. sigue la primera reacción con usos, en el orden de `hit`: `pierce` sigue igual,
       y `bounce`, `refract`, `chain` y `orbit` mueren y sueltan una hija;
    3. si ninguna siguió, `split` suelta `m` hijas, si le quedan divisiones;
    4. sin nada, muere sin hijas.

    La lista `hit` ya viene en ese orden (`world/cards.py`, `canonical`).
    """
    bullet.struck = (*bullet.struck, strike.enemy)
    travel = bullet.position - bullet.previous
    u = travel.normalize() if travel.length_squared() > 0 else Vector2(bullet.direction)
    for reaction in bullet.spec.hit:
        match reaction:
            case PushHit(strength=strength):
                strike.enemy.apply_impulse(travel / STEP * strength, strike.point)
            case PierceHit(count=count) if _use(bullet, "pierce", count):
                return True, []
            case BounceHit(count=count) if _use(bullet, "bounce", count):
                bounced = reflect(u, strike.normal)
                return False, [child(bullet, strike.point, bounced, context)]
            case RefractHit(count=count, eta=eta) if _use(bullet, "refract", count):
                bent = refract(u, strike.normal, eta)
                return False, [child(bullet, strike.point, bent, context)]
            case ChainHit(count=count, radius=radius):
                # Sin vecino a menos de `ρ`, no gasta un uso y se pasa a la siguiente.
                neighbor = _neighbor(bullet, strike.point, context.enemies, radius)
                if neighbor is not None and _use(bullet, "chain", count):
                    aim = aim_direction(
                        bullet.spec, strike.point, neighbor.position, neighbor.velocity
                    )
                    jump = child(bullet, strike.point, aim, context, target=neighbor)
                    jump.skips_struck = True
                    return False, [jump]
            case OrbitHit(count=count, omega=omega, seconds=seconds) if _use(
                bullet, "orbit", count
            ):
                return False, [_orbiter(bullet, strike, omega, seconds, context)]
            case SplitHit(count=m, depth=depth) if _use(bullet, "split", depth):
                # Al final: la bala no siguió con ninguna de las anteriores.
                spec = _without_trail(bullet.spec)
                return False, [
                    child(bullet, strike.point, direction, context, spec=spec)
                    for direction in _around(u, m)
                ]
    return False, []


ORBIT_REACH = 1.2
"""A cuántos radios del centro del enemigo gira la hija de una órbita (P8)."""


def _orbiter(
    bullet: Bullet, strike: Strike, omega: float, seconds: float, context: WeaponContext
) -> Bullet:
    """La hija que gira en torno al enemigo golpeado: un círculo de radio `1,2·radio`,
    desde el ángulo del golpe, escrito como dos armónicos sobre `û = x̂` y anclado al
    enemigo, con su propia duración y sin reacciones."""
    enemy = strike.enemy
    rho = ORBIT_REACH * enemy.radius
    start = strike.point - enemy.position
    phase = math.atan2(start.y, start.x)
    circle = (
        HarmonicTerm("harmonic", "along", rho, omega, phase + math.pi / 2),
        HarmonicTerm("harmonic", "normal", rho, omega, phase),
    )
    spec = replace(
        bullet.spec,
        path=circle,
        anchor=EnemyAnchor(kind="enemy"),
        hit=(),
        end=VanishEnd(kind="vanish"),
        lifetime=seconds,
    )
    orbiter = child(bullet, enemy.position, Vector2(1, 0), context, spec=spec)
    # Su círculo ya está escrito en el plano: el reflejo de la madre lo daría vuelta.
    orbiter.mirrored = False
    orbiter.anchor_to(enemy)
    return orbiter


def orbit_bite(bullet: Bullet) -> int | None:
    """La línea que la hija de una órbita le quita a su enemigo en este paso: una por
    vuelta, la de punto medio más cercano a ella. `None` si no toca."""
    enemy = bullet.orbiting
    if enemy is None or not enemy.alive:
        return None
    omega = next((t.k for t in bullet.spec.path if isinstance(t, HarmonicTerm)), 0.0)
    lap = max(1, round(math.tau / abs(omega) / STEP)) if omega else 0
    if lap == 0 or bullet.steps % lap != 0:
        return None
    here = bullet.position
    middles = [(a + b) / 2 for a, b in enemy.lines()]
    if not middles:
        # El círculo no tiene segmentos: su única línea es el borde.
        return enemy.edges[0]
    nearest = min(range(len(middles)), key=lambda i: middles[i].distance_to(here))
    return enemy.edges[nearest]


def _neighbor(
    bullet: Bullet, point: Vector2, enemies: list[Enemy], radius: float
) -> Enemy | None:
    """El apuntable más cercano a `point`, a menos de `radius`, que `bullet` no golpeó.
    Un muerto en este paso no cuenta (foco 2 del plan)."""
    candidates = [
        e
        for e in targetable(point, enemies)
        if not any(e is other for other in bullet.struck)
        and e.position.distance_to(point) < radius
    ]
    return min(
        candidates, key=lambda e: e.position.distance_squared_to(point), default=None
    )


def _without_trail(spec: WeaponSpec) -> WeaponSpec:
    """`spec` sin rastro, para las hijas que nacen de a varias. Con él, cada disparo se
    multiplicaría dos veces: por las hijas y por los puntos que deja cada una."""
    return replace(spec, trail=replace(spec.trail, gap=0.0))


def _around(u: Vector2, m: int) -> list[Vector2]:
    """`m` direcciones en `Cₘ`, la primera `u`. Con menos de una, una sola: así una
    plantilla con `count` 0 no divide por cero."""
    m = max(1, m)
    return [u.rotate_rad(math.tau * j / m) for j in range(m)]


def on_end(bullet: Bullet, context: WeaponContext) -> list[Bullet]:
    """Lo que suelta `bullet` al terminar, por su alcance o su duración (T2 a T5). Una
    bala que muere al pegar no llega aquí. Las hijas de un estallido terminan con
    `vanish`, para que no se repitan sin fin."""
    match bullet.spec.end:
        case BurstEnd(count=m):
            spec = replace(_without_trail(bullet.spec), end=VanishEnd(kind="vanish"))
            u = _heading(bullet)
            return [
                child(bullet, bullet.position, direction, context, spec=spec)
                for direction in _around(u, m)
            ]
        case ReturnEnd() if bullet.distance > 0:
            # Una bala que no se movió no tiene a qué rapidez volver.
            return [_returner(bullet, context)]
        case WrapEnd(count=count) if _use(bullet, "wrap", count):
            # T5: el punto opuesto del círculo del alcance original, con el mismo `û`.
            # Con un ancla que se mueve, el círculo se corre con ella.
            center = bullet.wrap_center + bullet.drift
            opposite = center * 2 - bullet.position
            wrapped = child(bullet, opposite, bullet.direction, context)
            wrapped.wrap_center = center
            wrapped.reach_scale = 2.0
            return [wrapped]
    return []


def _returner(bullet: Bullet, context: WeaponContext) -> Bullet:
    """La hija que vuelve derecho hacia el jugador, apuntada a donde va a estar, a la
    rapidez media del viaje de su madre (`distancia / edad`). No vuelve otra vez."""
    speed = bullet.distance / bullet.age if bullet.age > 0 else 0.0
    spec = replace(
        bullet.spec,
        path=(AdvanceTerm(kind="advance", axis="along", coefficients=(0.0, speed)),),
        anchor=BirthAnchor(kind="birth"),
        end=VanishEnd(kind="vanish"),
        lifetime=0.0,
    )
    here = bullet.position
    aim = (
        aim_direction(spec, here, context.player_position, context.player_velocity)
        if here.distance_squared_to(context.player_position) > 0
        else _heading(bullet)
    )
    returner = child(bullet, here, aim, context, spec=spec)
    returner.returning = True
    return returner


def _heading(bullet: Bullet) -> Vector2:
    """Hacia dónde iba la bala en su último paso; quieta, su `û`."""
    travel = bullet.position - bullet.previous
    if travel.length_squared() > 0:
        return travel.normalize()
    return Vector2(bullet.direction)


def reflect(u: Vector2, n: Vector2) -> Vector2:
    """`u` reflejado en una línea de normal `n` (de largo 1): `u − 2(u·n)·n` (P4)."""
    return u - n * (2 * u.dot(n))


def refract(u: Vector2, n: Vector2, eta: float) -> Vector2:
    """`u` refractado al cruzar una línea de normal `n`, con `sin θ₂ = sin θ₁ / η` (P6).

    `n` mira hacia el lado de donde viene `u`. Con `r = 1/η` y `cos θ₁ = −u·n`, el rayo
    que sale es `r·u + (r·cos θ₁ − cos θ₂)·n`. Si `sin θ₂` pasaría de 1, no hay
    refracción: se refleja (reflexión total)."""
    cos_in = -u.dot(n)
    if cos_in < 0:
        # `n` mira hacia el otro lado: se da vuelta para que mire hacia `u`.
        n, cos_in = -n, -cos_in
    ratio = 1 / eta
    sin_out_squared = ratio * ratio * (1 - cos_in * cos_in)
    if sin_out_squared > 1:
        return reflect(u, n)
    cos_out = math.sqrt(1 - sin_out_squared)
    return (u * ratio + n * (ratio * cos_in - cos_out)).normalize()


def _use(bullet: Bullet, kind: str, count: int) -> bool:
    """Si a `bullet` le quedan usos de `kind`, de `count`: si sí, gasta uno."""
    if bullet.spent.get(kind, 0) >= count:
        return False
    bullet.spent[kind] = bullet.spent.get(kind, 0) + 1
    return True
