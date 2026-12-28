"""El anillo que revienta (spec de la 0.3.0, decisión 6).

Un círculo que crece desde donde se rompió el anillo. Borra las balas enemigas que su
frente alcanza y arrastra a los enemigos hacia afuera.

Los arrastra en vez de darles un impulso: `Enemy.step` acota la velocidad de cada uno a
la de su tipo, así que un golpe seco se perdería en un par de pasos.
"""

from collections.abc import Sequence

from pygame.math import Vector2

from circlebh.balance import BurstSpec
from circlebh.world.clock import STEP
from circlebh.world.enemy import Enemy
from circlebh.world.enemy_bullets import EnemyBullet


class Burst:
    """Un reventón en curso. Se queda donde nació, aunque el jugador se mueva."""

    def __init__(
        self, center: Vector2, start: float, spec: BurstSpec, level: int
    ) -> None:
        """Parte en el radio `start`, el del anillo roto. `level` es cuántas veces se
        tomó la tarjeta: cada repetición llega más lejos."""
        self.center = Vector2(center)
        self.radius = start
        """Dónde va el frente."""
        self.spec = spec
        self.reach = max(start, spec.radius * (1 + spec.growth * (level - 1)))
        """Hasta dónde llega."""

    @property
    def done(self) -> bool:
        """Si el frente ya llegó a su alcance."""
        return self.radius >= self.reach

    def step(
        self, enemies: Sequence[Enemy], bullets: list[EnemyBullet]
    ) -> list[EnemyBullet]:
        """Avanza un paso, corre a los enemigos y devuelve las balas que quedan.

        Un enemigo que quedó dentro del frente va hacia él por la recta que sale del
        centro. Uno liviano llega; de uno de masa `m` mayor que `spec.mass`, el frente
        mueve solo la parte `mass/m`. Los anclados y los fantasmas no se mueven."""
        self.radius = min(self.reach, self.radius + self.spec.speed * STEP)
        for enemy in enemies:
            if enemy.spec.anchored or enemy.spec.phantom or not enemy.alive:
                continue
            offset = enemy.position - self.center
            distance = offset.length()
            missing = self.radius - distance
            if missing <= 0:
                continue
            outward = offset / distance if distance > 0 else Vector2(1, 0)
            share = min(1.0, self.spec.mass / enemy.mass)
            # Lo que avanza el frente en un paso es lo más que corre a un pesado.
            moved = missing if share == 1 else min(missing, self.spec.speed * STEP)
            enemy.position = enemy.position + outward * (moved * share)
            # No sigue empujando hacia adentro con la velocidad que traía.
            inward = enemy.velocity.dot(outward)
            if inward < 0:
                enemy.velocity = enemy.velocity - outward * (inward * share)
        return [b for b in bullets if b.position.distance_to(self.center) > self.radius]
