"""Las armas: disparan solas desde el jugador.

Toda arma hereda de `Weapon` y avanza con `update`, un paso de `STEP` a la vez (ADR 0005).
Cada arma lee su `spec` en cada paso, así que mejorarla es reemplazar su `spec`. Dónde
está lo que dispara sale de su camino, en `world/terms.py` (ADR 0034).

Todo ataque es un punto (ADR 0033): las armas `f₁` a `f₄` son `ProjectileWeapon`, y
la `k`-ésima apunta al `k`-ésimo enemigo más cercano.
"""

import math
from abc import ABC, abstractmethod
from dataclasses import replace

from pygame.math import Vector2

from circlebh.balance import (
    Balance,
    BirthAnchor,
    ChargeTerm,
    EnemyAnchor,
    FollowAnchor,
    PierceHit,
    PursuitTerm,
    RankedAim,
    RhythmCadence,
    VanishEnd,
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
from circlebh.world.charges import pair_force
from circlebh.world.clock import STEP
from circlebh.world.context import WeaponContext
from circlebh.world.enemy import Enemy
from circlebh.world.events import Event, Hit, Shot
from circlebh.world.terms import (
    along_advance,
    has_advance,
    is_guided,
    offset_at,
    path_time,
    side_offset,
    turning,
)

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
    # Lo que se construye en los grupos siguientes del plan del catálogo.
    pending = {
        "hit": any(isinstance(h, PierceHit) for h in spec.hit),
        "payload.lines": spec.payload.lines != 1,
    }
    for field, rejected in pending.items():
        if rejected:
            raise ValueError(f"weapon.{field}: el código todavía no sabe armarlo")


def _cadence_field(spec: WeaponSpec) -> str:
    """El número que fija la cadencia: los golpes del ritmo, o sus segundos."""
    if isinstance(spec.birth.cadence, RhythmCadence):
        return "birth.cadence.hits"
    return "birth.cadence.seconds"


class Bullet:
    """Un punto: sigue el camino de su arma desde donde nació, `p(t) = p₀ + x(t)·û +
    y(t)·n̂`, y termina con lo primero que pase: a `reach` de donde nació, o a los
    `lifetime` segundos.

    `(x(t), y(t))` es `offset_at`, en el marco local, y `n̂` es `û` girado un cuarto de
    vuelta antihorario. No persigue: su `û` queda fijo al nacer. Una copia reflejada
    (N5) usa `−y(t)`: refleja la curva respecto de `û`, y con ella el giro.

    Con un ancla que se mueve (`follow`, V6), todo se corre con ella: `p(t) = p₀ +
    (ancla(t) − ancla(0)) + …`. El ancla es lo que el arma le pasa en cada paso.
    """

    def __init__(
        self,
        origin: Vector2,
        direction: Vector2,
        spec: WeaponSpec,
        *,
        mirrored: bool = False,
        anchor: Vector2 | None = None,
    ) -> None:
        # Copias: `Player.position` cambia en el lugar, y la bala no debe seguirlo.
        self.origin = Vector2(origin)
        self.direction = Vector2(direction)
        """`û`, de largo 1: hacia dónde se disparó."""
        self.spec = spec
        """El `spec` del arma cuando nació. Una mejora posterior no lo cambia."""
        self.mirrored = mirrored
        """Si es la copia reflejada de un disparo (N5)."""
        self.center = Vector2(origin)
        """Desde dónde se mide su alcance: donde nació."""
        self._anchor_at_birth = Vector2(origin if anchor is None else anchor)
        self._drift = Vector2()
        """Cuánto se movió su ancla desde que nació. Sin ancla que se mueva, 0."""
        self._previous_drift = Vector2()
        self._steps = 0

    @property
    def age(self) -> float:
        """Segundos desde que nació, contados en pasos enteros como `World.elapsed`."""
        return self._steps * STEP

    def _at(self, t: float, drift: Vector2) -> Vector2:
        """`p(t) = p₀ + deriva + x(t)·û ± y(t)·n̂`, con `−` en la copia reflejada."""
        offset = offset_at(self.spec, t)
        side = -1 if self.mirrored else 1
        normal = Vector2(-self.direction.y, self.direction.x)
        start = self.origin + drift
        return start + self.direction * offset.x + normal * (side * offset.y)

    @property
    def position(self) -> Vector2:
        """Dónde está ahora."""
        return self._at(self.age, self._drift)

    @property
    def previous(self) -> Vector2:
        """Dónde estaba un paso antes. Al nacer, en `origin`."""
        return self._at(max(0, self._steps - 1) * STEP, self._previous_drift)

    @property
    def distance(self) -> float:
        """Qué tan lejos está de `center`, que se corre con su ancla."""
        return self.position.distance_to(self.center + self._drift)

    @property
    def drops_trail(self) -> bool:
        """Si en este paso deja un punto del rastro: cada `trail.gap` segundos de vida
        (T6). Sin rastro, nunca."""
        gap = self.spec.trail.gap
        if gap <= 0 or self._steps == 0:
            return False
        # En pasos enteros, como las cadencias: `0,3 / 0,1` da 2,999… en floats.
        return self._steps % max(1, round(gap / STEP)) == 0

    @property
    def size(self) -> float:
        """Su radio ahora: `size + growth·t` (V12). Con 0, es un punto."""
        return self.spec.payload.size + self.spec.payload.growth * self.age

    @property
    def remaining(self) -> float:
        """Cuánto le queda, de 1 al nacer a 0 al terminar: `1 − max(distancia/reach,
        edad/lifetime)`, sin el segundo término si no tiene duración. Es todo lo que el
        dibujo necesita para apagarla (#123)."""
        used = self.distance / self.spec.reach
        if self.spec.lifetime > 0:
            used = max(used, self.age / self.spec.lifetime)
        return min(1.0, max(0.0, 1.0 - used))

    @property
    def expired(self) -> bool:
        """Termina cuando no le queda nada."""
        return self.remaining <= 0

    def step(
        self, anchor: Vector2 | None = None, context: WeaponContext | None = None
    ) -> None:
        """Avanza un paso. Con un ancla que se mueve, `anchor` es dónde está ahora. La
        bala en modo fórmula no necesita el `context`."""
        del context
        self._steps += 1
        self._previous_drift = self._drift
        if anchor is not None and not isinstance(self.spec.anchor, BirthAnchor):
            self._drift = anchor - self._anchor_at_birth


class GuidedBullet(Bullet):
    """Un punto que integra su rumbo paso a paso: persigue a su enemigo (V10) o siente
    la ley de cargas (V11).

    Un punto guía avanza por su rumbo `ĥ` lo que crece el avance por `û` en cada paso,
    así que la rapidez la sigue dando el avance (decisión 4 de la spec del catálogo).
    Las fuerzas solo giran `ĥ`: la persecución hacia su enemigo, a lo más `ω_max·dt`; la
    carga, con la parte normal de la fuerza dividida por la rapidez; y el giro, en
    `Ω·dt`. Los demás términos se suman en el marco del rumbo de ese momento.
    """

    def __init__(
        self,
        origin: Vector2,
        direction: Vector2,
        spec: WeaponSpec,
        *,
        mirrored: bool = False,
        anchor: Vector2 | None = None,
        target: Enemy | None = None,
    ) -> None:
        super().__init__(origin, direction, spec, mirrored=mirrored, anchor=anchor)
        self.target = target
        """El enemigo que persigue. Si muere, pasa al apuntable más cercano."""
        self._guide = Vector2(origin)
        self._heading = math.atan2(direction.y, direction.x)
        self._position = self._place()
        self._previous = Vector2(self._position)

    def _place(self) -> Vector2:
        """Dónde está: el punto guía más los demás términos, girados al rumbo."""
        side = side_offset(self.spec, path_time(self.spec, self.age))
        if self.mirrored:
            side.y = -side.y
        return self._guide + self._drift + side.rotate_rad(self._heading)

    @property
    def position(self) -> Vector2:
        return Vector2(self._position)

    @property
    def previous(self) -> Vector2:
        return Vector2(self._previous)

    def step(
        self, anchor: Vector2 | None = None, context: WeaponContext | None = None
    ) -> None:
        """Avanza un paso: gira el rumbo con lo que sienta en `context` y mueve el punto
        guía por él."""
        before = path_time(self.spec, self.age)
        super().step(anchor)
        now = path_time(self.spec, self.age)
        advance = along_advance(self.spec, now) - along_advance(self.spec, before)
        speed = abs(advance) / STEP
        side = -1 if self.mirrored else 1
        turn = side * turning(self.spec) * STEP
        if context is not None:
            turn += self._pursue(context) + side * self._feel(context, speed)
        self._heading += turn
        self._guide += (
            Vector2(math.cos(self._heading), math.sin(self._heading)) * advance
        )
        self._previous = self._position
        self._position = self._place()

    def _pursue(self, context: WeaponContext) -> float:
        """Cuánto gira hacia su enemigo en este paso: el ángulo que le falta, acotado
        a `ω_max·dt`, con `ω_max` la suma de las persecuciones."""
        limit = STEP * sum(
            term.turn for term in self.spec.path if isinstance(term, PursuitTerm)
        )
        if limit == 0:
            return 0.0
        if self.target is None or not self.target.alive:
            self.target = ranked_target(self._guide, context.enemies, 0)
        if self.target is None:
            return 0.0
        to_target = self.target.position - self._guide
        wanted = math.atan2(to_target.y, to_target.x)
        missing = math.remainder(wanted - self._heading, math.tau)
        return max(-limit, min(limit, missing))

    def _feel(self, context: WeaponContext, speed: float) -> float:
        """Cuánto gira por la ley de cargas: `(F·n̂)/rapidez·dt`. Quieta, no gira."""
        charge = sum(
            term.charge for term in self.spec.path if isinstance(term, ChargeTerm)
        )
        if charge == 0 or speed == 0:
            return 0.0
        force = Vector2()
        for enemy in context.enemies:
            if enemy.alive:
                offset = self._guide - enemy.position
                force += pair_force(
                    offset, charge, enemy.charge, enemy.radius, context.charges
                )
        normal = Vector2(-math.sin(self._heading), math.cos(self._heading))
        return force.dot(normal) / speed * STEP


def trail_point(bullet: Bullet) -> Bullet:
    """Un punto quieto del rastro de `bullet`, donde está ahora (T6): sin camino, sin
    rastro, sin reacciones y con la duración del rastro. Pega cuando una línea le pasa
    por encima, porque `hit_by` mide el tramo en el marco del enemigo."""
    spec = bullet.spec
    still = replace(
        spec,
        path=(),
        anchor=BirthAnchor(kind="birth"),
        hit=(),
        end=VanishEnd(kind="vanish"),
        trail=replace(spec.trail, gap=0.0),
        lifetime=spec.trail.lifetime,
    )
    return Bullet(bullet.position, bullet.direction, still)


def make_bullet(
    origin: Vector2,
    direction: Vector2,
    spec: WeaponSpec,
    *,
    mirrored: bool = False,
    anchor: Vector2 | None = None,
    target: Enemy | None = None,
) -> Bullet:
    """Una bala de `spec`: integrada si persigue o siente cargas, y de fórmula si no."""
    if is_guided(spec):
        return GuidedBullet(
            origin, direction, spec, mirrored=mirrored, anchor=anchor, target=target
        )
    return Bullet(origin, direction, spec, mirrored=mirrored, anchor=anchor)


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

        Cada bala quita una sola línea y desaparece. Si su tramo cruza líneas de dos
        enemigos, golpea la primera que cruza; si empatan, la del primero de la lista.
        Una bala que termina en este paso todavía golpea con su último tramo.

        La bala nueva nace en el jugador y empieza a moverse en el paso siguiente. Sin
        objetivo, o con su centro justo en el jugador, no dispara y queda lista.

        Devuelve un `Hit` por cada línea quitada y un `Shot` si disparó.
        """
        events: list[Event] = []
        remaining: list[Bullet] = []
        trail: list[Bullet] = []
        for bullet in self.bullets:
            bullet.step(anchor=context.player_position, context=context)
            if bullet.drops_trail:
                trail.append(trail_point(bullet))
            hit = self._strike(bullet, context.enemies)
            if hit is not None:
                events.append(hit)
                self.memory.last_hit = (bullet.position, context.steps)
            elif not bullet.expired:
                remaining.append(bullet)
        self.bullets = remaining + trail
        self._since_last += 1
        cadence = self.spec.birth.cadence
        if fires_now(cadence, context, self._since_last) and self._fire(context):
            events.append(Shot(self))
        return events

    @staticmethod
    def _strike(bullet: Bullet, enemies: list[Enemy]) -> Hit | None:
        """Si el último tramo de `bullet` toca una línea, con su radio, la quita y
        devuelve el golpe."""
        best: tuple[float, int, Enemy, int] | None = None
        size = bullet.size
        for index, enemy in enumerate(enemies):
            crossing = enemy.touched_by(bullet.previous, bullet.position, size)
            if crossing is not None and (best is None or crossing[0] < best[0]):
                t, k = crossing
                best = (t, index, enemy, k)
        if best is None:
            return None
        _, _, enemy, k = best
        enemy.remove_edge(k)
        return Hit(enemy, k)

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
