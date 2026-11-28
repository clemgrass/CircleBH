"""Las armas: disparan solas desde el jugador.

Toda arma hereda de `Weapon` y avanza con `update`, un paso de `STEP` a la vez (ADR 0005).
Cada arma lee su `spec` en cada paso, así que mejorarla es reemplazar su `spec`. Dónde
está lo que dispara sale de su camino, en `world/terms.py` (ADR 0034).

Todo ataque es un punto (ADR 0033): las armas `f₁` a `f₄` son `ProjectileWeapon`, y
la `k`-ésima apunta al `k`-ésimo enemigo más cercano.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass

from pygame.math import Vector2

from circlebh.balance import Balance, ChargesSpec, MirrorCopy, PierceHit, WeaponSpec
from circlebh.world.aim import aim_direction, ranked_target
from circlebh.world.clock import STEP
from circlebh.world.enemy import Enemy
from circlebh.world.events import Event, Hit, Shot
from circlebh.world.terms import has_advance, offset_at


@dataclass(frozen=True)
class WeaponContext:
    """Lo que un arma necesita saber del mundo en un paso. `World` lo arma una vez por
    paso y se lo pasa a todas."""

    player_position: Vector2
    """Dónde está el jugador en este paso."""

    player_velocity: Vector2
    """Su velocidad, en unidades del plano por segundo."""

    player_radius: float
    """El radio de su círculo."""

    player_speed: float
    """Su rapidez máxima, `player.speed`."""

    enemies: list[Enemy]
    """Los enemigos de este paso. Pueden traer muertos, que `World` quita después."""

    steps: int
    """Cuántos pasos lleva el mundo."""

    bar_seconds: float
    """Cuánto dura un compás, con el tempo del director."""

    charges: ChargesSpec
    """La ley de cargas."""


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
        ("birth.cadence.seconds", spec.birth.cadence.seconds <= 0, "mayor que 0"),
        ("payload.lines", spec.payload.lines < 1, "quita al menos una"),
        # Foco 4 del plan: sin avance ni duración, la bala nunca termina.
        ("lifetime", not has_advance(spec) and spec.lifetime == 0, "sin avance, > 0"),
    ]
    for field, rejected, reason in impossible:
        if rejected:
            raise ValueError(f"weapon.{field}: {reason}")
    # Lo que se construye en los grupos siguientes del plan del catálogo.
    pending = {
        "birth.copies": any(isinstance(c, MirrorCopy) for c in spec.birth.copies),
        "hit": any(isinstance(h, PierceHit) for h in spec.hit),
        "payload.size": spec.payload.size != 0,
        "payload.growth": spec.payload.growth != 0,
        "payload.lines": spec.payload.lines != 1,
        "trail.gap": spec.trail.gap != 0,
    }
    for field, rejected in pending.items():
        if rejected:
            raise ValueError(f"weapon.{field}: el código todavía no sabe armarlo")


class Bullet:
    """Un punto: sigue el camino de su arma desde donde nació, `p(t) = p₀ + x(t)·û +
    y(t)·n̂`, y termina con lo primero que pase: a `reach` de donde nació, o a los
    `lifetime` segundos.

    `(x(t), y(t))` es `offset_at`, en el marco local, y `n̂` es `û` girado un cuarto de
    vuelta antihorario. No persigue: su `û` queda fijo al nacer.
    """

    def __init__(self, origin: Vector2, direction: Vector2, spec: WeaponSpec) -> None:
        # Copias: `Player.position` cambia en el lugar, y la bala no debe seguirlo.
        self.origin = Vector2(origin)
        self.direction = Vector2(direction)
        """`û`, de largo 1: hacia dónde se disparó."""
        self.spec = spec
        """El `spec` del arma cuando nació. Una mejora posterior no lo cambia."""
        self.center = Vector2(origin)
        """Desde dónde se mide su alcance: donde nació."""
        self._steps = 0

    @property
    def age(self) -> float:
        """Segundos desde que nació, contados en pasos enteros como `World.elapsed`."""
        return self._steps * STEP

    def _at(self, t: float) -> Vector2:
        """`p(t) = p₀ + x(t)·û + y(t)·n̂`."""
        offset = offset_at(self.spec, t)
        normal = Vector2(-self.direction.y, self.direction.x)
        return self.origin + self.direction * offset.x + normal * offset.y

    @property
    def position(self) -> Vector2:
        """Dónde está ahora."""
        return self._at(self.age)

    @property
    def previous(self) -> Vector2:
        """Dónde estaba un paso antes. Al nacer, en `origin`."""
        return self._at(max(0, self._steps - 1) * STEP)

    @property
    def distance(self) -> float:
        """Qué tan lejos está de `center`."""
        return self.position.distance_to(self.center)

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

    def step(self) -> None:
        """Avanza un paso."""
        self._steps += 1


class ProjectileWeapon(Weapon):
    """Un arma de puntos, `fₖ`: dispara según su cadencia hacia su enemigo
    (`ranked_target`), y cada punto sigue el camino de su `spec`."""

    def __init__(self, spec: WeaponSpec, rank: int) -> None:
        super().__init__(spec)
        self.rank = rank
        """`k − 1`: a qué enemigo apunta, contando desde el más cercano. `f₁` es 0."""
        self.bullets: list[Bullet] = []
        self._steps_to_next = 0
        """Pasos que faltan para el próximo disparo. Parte en 0: dispara en el primer
        paso en que tenga a quién."""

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
        for bullet in self.bullets:
            bullet.step()
            hit = self._strike(bullet, context.enemies)
            if hit is not None:
                events.append(hit)
            elif not bullet.expired:
                remaining.append(bullet)
        self.bullets = remaining
        self._steps_to_next -= 1
        if self._steps_to_next <= 0 and self._fire(
            context.player_position, context.enemies
        ):
            events.append(Shot(self))
        return events

    @staticmethod
    def _strike(bullet: Bullet, enemies: list[Enemy]) -> Hit | None:
        """Si el último tramo de `bullet` cruza una línea, la quita y devuelve el golpe."""
        best: tuple[float, int, Enemy, int] | None = None
        for index, enemy in enumerate(enemies):
            crossing = enemy.hit_by(bullet.previous, bullet.position)
            if crossing is not None and (best is None or crossing[0] < best[0]):
                t, k = crossing
                best = (t, index, enemy, k)
        if best is None:
            return None
        _, _, enemy, k = best
        enemy.remove_edge(k)
        return Hit(enemy, k)

    def _fire(self, origin: Vector2, enemies: list[Enemy]) -> bool:
        """Dispara a su enemigo, hacia donde se va a cruzar con la bala, y devuelve
        `True`. Sin objetivo, no dispara."""
        target = ranked_target(origin, enemies, self.rank)
        if target is None:
            return False
        # `ranked_target` garantiza que el objetivo da una dirección desde `origin`.
        direction = aim_direction(self.spec, origin, target.position, target.velocity)
        self.bullets.append(Bullet(origin, direction, self.spec))
        self._steps_to_next = round(self.spec.birth.cadence.seconds / STEP)
        return True
