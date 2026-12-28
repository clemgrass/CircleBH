"""El jefe: un polígono de capas que se quiebran (ADR 0036).

Sus líneas son su vida, como en todos los enemigos, y ninguna capa protege a las de
adentro: una bala que pasa por un hueco les pega. Lo suyo es que una capa con pocas
líneas ya no se sostiene, y cae entera. Cómo dispara está en `world/actions.py`.
"""

import math

from pygame.math import Vector2

from circlebh.balance import EnemySpec, NestedShape
from circlebh.world.collisions import circles_touch
from circlebh.world.enemy import Enemy
from circlebh.world.events import LayerBroken
from circlebh.world.figures import layer_edges


def crumble(enemy: Enemy) -> list[LayerBroken]:
    """Quiebra las capas de `enemy` que ya no se sostienen, y devuelve una por cada una.

    Una capa de `n` lados cae al quedarle `⌊holds·n⌋` líneas o menos. Cada capa cae una
    sola vez, y las demás no se enteran. Quien no es de capas no cambia."""
    shape = enemy.spec.shape
    if not isinstance(shape, NestedShape):
        return []
    broken = []
    for index, (layer, edges) in enumerate(
        zip(shape.layers, layer_edges(shape), strict=True)
    ):
        if index not in enemy.standing:
            continue
        left = [k for k in enemy.edges if k in edges]
        if len(left) > math.floor(layer.holds * layer.sides):
            continue
        lines = dict(zip(enemy.edges, enemy.lines(), strict=True))
        broken.append(LayerBroken(enemy, index, tuple(lines[k] for k in left)))
        enemy.standing.discard(index)
        enemy.drop_edges(left)
    return broken


def brood(
    enemy: Enemy,
    spec: EnemySpec,
    count: int,
    player: Vector2,
    player_radius: float,
    reach: float,
) -> list[Enemy]:
    """Los `count` enemigos `spec` que salen al quebrarse una capa, repartidos en la
    vuelta justo afuera del jefe entero: a `reach` veces la suma de los radios, donde
    termina el núcleo de la ley de cargas. El que tocaría al jugador no nace."""
    distance = reach * (enemy.spec.radius + spec.radius)
    children = []
    for j in range(count):
        out = Vector2(1, 0).rotate_rad(enemy.angle + math.tau * j / count)
        position = enemy.position + out * distance
        if circles_touch(position, spec.radius, player, player_radius):
            continue
        children.append(Enemy(spec, position, enemy.danger))
    return children
