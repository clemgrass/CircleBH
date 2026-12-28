"""Las balas: los puntos que dispara un arma (ADR 0033 y 0034).

`Bullet` sigue el camino de su `spec` como fórmula (`world/terms.py`), y `GuidedBullet`
lo integra paso a paso cuando persigue o siente cargas. Viven aparte del arma para que
el renacer (`world/rebirth.py`) las cree sin importar el arma.
"""

import math
from dataclasses import replace

from pygame.math import Vector2

from circlebh.balance import (
    BirthAnchor,
    ChargeTerm,
    PierceHit,
    PursuitTerm,
    VanishEnd,
    WeaponSpec,
)
from circlebh.world.aim import ranked_target
from circlebh.world.charges import pair_force
from circlebh.world.clock import STEP
from circlebh.world.context import WeaponContext
from circlebh.world.enemy import Enemy
from circlebh.world.nearby import SLACK, cells_around
from circlebh.world.terms import (
    along_advance,
    is_guided,
    offset_at,
    path_time,
    side_offset,
    turning,
)


class Bullet:
    """Un punto: sigue el camino de su arma desde donde nació, `p(t) = p₀ + x(t)·û +
    y(t)·n̂`, y termina con lo primero que pase: a `reach` de donde nació, o a los
    `lifetime` segundos.

    `(x(t), y(t))` es `offset_at`, en el marco local, y `n̂` es `û` girado un cuarto de
    vuelta antihorario. No persigue: su `û` queda fijo al nacer. Una copia reflejada
    (N5) usa `−y(t)`: refleja la curva respecto de `û`, y con ella el giro.

    Con un ancla que se mueve (`follow`, V6), todo se corre con ella: `p(t) = p₀ +
    (ancla(t) − ancla(0)) + …`. El ancla es lo que el arma le pasa en cada paso.

    Para el renacer (ADR 0034), la bala guarda su generación, a quién ya pegó, cuántos
    usos gastó de cada reacción y el enemigo donde nació.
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
        self.generation = 0
        """Cuántas veces renació: 0 al salir del arma."""
        self.struck: tuple[Enemy, ...] = ()
        """Los enemigos a los que ya pegó ella o sus madres."""
        self.spent: dict[str, int] = {}
        """Cuántos usos gastó de cada reacción, por su `kind`."""
        self.born_on: Enemy | None = None
        """El enemigo donde nació, al que no pega en su primer paso."""
        self.skips_struck = False
        """Si no pega a los que ya golpeó: la hija de un salto va directo a su vecino
        (P5), aunque tenga que cruzar al que acaba de golpear."""
        self.orbiting: Enemy | None = None
        """El enemigo en torno al que gira la hija de una órbita (P8). Su ancla."""
        self.returning = False
        """Si es la hija que vuelve al jugador (T3): desaparece al tocarlo."""
        self.wrap_center = Vector2(origin)
        """El centro del círculo del alcance de la bala original (T5): las que
        reaparecen lo guardan para la vuelta siguiente."""
        self.reach_scale = 1.0
        """Por cuánto se multiplica `reach` para esta bala: la que reaparece cruza el
        diámetro entero, `2·reach`, desde donde nace (T5)."""
        self._anchor_at_birth = Vector2(origin if anchor is None else anchor)
        self._drift = Vector2()
        """Cuánto se movió su ancla desde que nació. Sin ancla que se mueva, 0."""
        self._steps = 0
        self._now: Vector2 | None = None
        """Su posición en este paso, ya calculada. La miran todos los enemigos y el
        dibujo, y su fórmula no cambia dentro del paso."""
        self._before: Vector2 | None = None
        """Su posición en el paso anterior. Al nacer, no hay."""

    @property
    def age(self) -> float:
        """Segundos desde que nació, contados en pasos enteros como `World.elapsed`."""
        return self._steps * STEP

    @property
    def steps(self) -> int:
        """Pasos desde que nació."""
        return self._steps

    def _at(self, t: float, drift: Vector2) -> Vector2:
        """`p(t) = p₀ + deriva + x(t)·û ± y(t)·n̂`, con `−` en la copia reflejada."""
        if not self.spec.path:
            # Un punto del rastro no tiene camino, y son la mayoría cuando hay rastro.
            return self.origin + drift
        offset = offset_at(self.spec, t)
        side = -1 if self.mirrored else 1
        normal = Vector2(-self.direction.y, self.direction.x)
        start = self.origin + drift
        return start + self.direction * offset.x + normal * (side * offset.y)

    @property
    def position(self) -> Vector2:
        """Dónde está ahora."""
        if self._now is None:
            self._now = self._at(self.age, self._drift)
        return Vector2(self._now)

    @property
    def previous(self) -> Vector2:
        """Dónde estaba un paso antes. Al nacer, en `origin`."""
        return self.position if self._before is None else Vector2(self._before)

    @property
    def distance(self) -> float:
        """Qué tan lejos está de `center`, que se corre con su ancla."""
        return self.position.distance_to(self.center + self._drift)

    @property
    def drift(self) -> Vector2:
        """Cuánto se movió su ancla desde que nació (`follow` o la órbita)."""
        return Vector2(self._drift)

    def skips(self, enemy: Enemy) -> bool:
        """Si no le pega a `enemy`: ya lo golpeó y atraviesa (P1), o es la hija de un
        salto (P5), que va directo a su vecino."""
        pierces = any(isinstance(reaction, PierceHit) for reaction in self.spec.hit)
        return (pierces or self.skips_struck) and any(
            enemy is other for other in self.struck
        )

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
        used = self.distance / (self.spec.reach * self.reach_scale)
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
        self._before = self.position
        self._now = None
        self._steps += 1
        if self.orbiting is not None:
            # Con el ancla en el enemigo (P8), lo sigue a él y no al jugador.
            anchor = self.orbiting.position
        if anchor is not None and not isinstance(self.spec.anchor, BirthAnchor):
            self._drift = anchor - self._anchor_at_birth

    def anchor_to(self, enemy: Enemy) -> None:
        """Ancla la bala a `enemy`: desde ahora se corre con su centro (P8)."""
        self.orbiting = enemy
        self._anchor_at_birth = Vector2(enemy.position)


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
        self._traveled = 0.0
        """El largo del camino que recorrió."""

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

    @property
    def distance(self) -> float:
        """El largo del camino que recorrió, no la distancia a donde nació: una bala
        que persigue puede dar vueltas en torno a su enemigo sin alejarse, y así igual
        llega a su alcance y termina."""
        return self._traveled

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
            # La carga es una fuerza del plano: la copia reflejada la siente igual.
            turn += self._pursue(context) + self._feel(context, speed)
        self._heading += turn
        self._guide += (
            Vector2(math.cos(self._heading), math.sin(self._heading)) * advance
        )
        self._previous = self._position
        self._position = self._place()
        self._traveled += self._position.distance_to(self._previous)

    def _pursue(self, context: WeaponContext) -> float:
        """Cuánto gira hacia su enemigo en este paso: el ángulo que le falta, acotado
        a `ω_max·dt`, con `ω_max` la suma de las persecuciones."""
        limit = STEP * sum(
            term.turn for term in self.spec.path if isinstance(term, PursuitTerm)
        )
        if limit == 0:
            return 0.0
        target = self.target
        if target is None or not target.alive or self.skips(target):
            # No persigue a uno al que no puede pegarle: busca el más cercano que sí.
            reachable = [e for e in context.enemies if not self.skips(e)]
            target = ranked_target(self._guide, reachable, 0)
            self.target = target
        if target is None:
            return 0.0
        to_target = target.position - self._guide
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


class TrailPoint(Bullet):
    """Un punto quieto del rastro (T6). Como no se mueve, las celdas donde lo podrían
    tocar se calculan una sola vez: con miles de puntos, casi todos están solos."""

    def __init__(self, origin: Vector2, direction: Vector2, spec: WeaponSpec) -> None:
        super().__init__(origin, direction, spec)
        payload = spec.payload
        biggest = payload.size + max(0.0, payload.growth) * spec.lifetime
        self.cells = cells_around(origin, SLACK * biggest)
        """Las celdas de `Nearby` que cubre con su radio más grande."""

    @property
    def remaining(self) -> float:
        """Solo cuenta su duración: está siempre donde nació. Sin duración, no termina."""
        lifetime = self.spec.lifetime
        return max(0.0, 1.0 - self.age / lifetime) if lifetime > 0 else 1.0

    def step(
        self, anchor: Vector2 | None = None, context: WeaponContext | None = None
    ) -> None:
        """Pasa un paso más, en el mismo lugar."""
        del anchor, context
        self._steps += 1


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
    return TrailPoint(bullet.position, bullet.direction, still)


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
