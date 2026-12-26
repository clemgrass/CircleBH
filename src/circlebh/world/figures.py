"""Las figuras de los enemigos: el polígono estrellado `{n/s}` (spec de la 0.2.0).

Los `n` vértices son los del polígono regular (`polygon.py`): el vértice `k` está en
`π/2 + 2πk/n`. Cada salto `s` une el vértice `k` con el `k + s`, y la línea de índice
`j·n + k` es la de `k` con el salto `steps[j]`. Con `steps = (1,)`, la línea `k` es la
arista `k` del polígono regular, así que los sectores del ADR 0020 siguen valiendo.

El círculo es la excepción: una sola línea curva, sin segmentos, que choca como círculo.
El jefe junta varios polígonos regulares, uno dentro de otro: sus líneas van capa por
capa, de afuera hacia adentro (ADR 0036).

Todo se mide desde el centro de la figura, sin girar.
"""

import itertools
import math
from collections.abc import Mapping
from typing import TypeGuard

from pygame.math import Vector2

from circlebh.balance import (
    CircleShape,
    EnemySpec,
    NestedShape,
    SegmentShape,
    Shape,
    StarPolygonShape,
    VolleySpec,
)
from circlebh.world.polygon import vertex


def line_vertices(shape: StarPolygonShape) -> list[tuple[int, int]]:
    """Los vértices que une cada línea, en el orden de sus índices."""
    n = shape.vertices
    return [(k, (k + s) % n) for s in shape.steps for k in range(n)]


def local_lines(shape: Shape, radius: float) -> list[tuple[Vector2, Vector2]]:
    """Las líneas rectas de la figura entera, en el círculo de `radius`. El círculo no
    tiene ninguna, y el segmento es su diámetro sobre el eje x."""
    if isinstance(shape, CircleShape):
        return []
    if isinstance(shape, SegmentShape):
        return [(Vector2(-radius, 0), Vector2(radius, 0))]
    if isinstance(shape, NestedShape):
        return [
            line
            for layer in shape.layers
            for line in local_lines(
                StarPolygonShape(vertices=layer.sides, steps=(1,)),
                radius * layer.scale,
            )
        ]
    n = shape.vertices
    return [
        (vertex(radius, n, a), vertex(radius, n, b)) for a, b in line_vertices(shape)
    ]


def layer_edges(shape: NestedShape) -> list[range]:
    """Los índices de las líneas de cada capa, de afuera hacia adentro."""
    starts = itertools.accumulate((c.sides for c in shape.layers), initial=0)
    return [
        range(start, start + c.sides)
        for start, c in zip(starts, shape.layers, strict=False)
    ]


def triangulation_centroids(shape: StarPolygonShape, radius: float) -> list[Vector2]:
    """Los centroides de la triangulación en abanico del polígono convexo `{n/1}`.

    Desde el vértice 0, las diagonales lo parten en `n − 2` triángulos: el `k`-ésimo une
    `v₀`, `vₖ` y `vₖ₊₁`, con `k = 1 … n − 2`, y su centroide es `(v₀ + vₖ + vₖ₊₁) / 3`.
    Es donde nacen los fragmentos del divisor (decisión 71 de la spec de la 0.2.0)."""
    n = shape.vertices
    apex = vertex(radius, n, 0)
    return [
        (apex + vertex(radius, n, k) + vertex(radius, n, k + 1)) / 3
        for k in range(1, n - 1)
    ]


def is_regular(shape: Shape) -> TypeGuard[StarPolygonShape]:
    """Si es un polígono regular, `{n/1}`: el único caso donde valen los sectores.
    `TypeGuard` y no `TypeIs`: un `False` no descarta que sea un polígono estrellado."""
    return isinstance(shape, StarPolygonShape) and shape.steps == (1,)


def check_shape(shape: StarPolygonShape, where: str) -> None:
    """Rechaza una figura cuyas líneas se repetirían o que no encierra nada.

    Con `s ≥ n/2`, el salto `s` da las mismas líneas que `n − s`, y con `s = n/2` cada
    línea sale dos veces. `where` nombra al enemigo en el mensaje."""
    n, steps = shape.vertices, shape.steps
    if n < 3:
        raise ValueError(f"{where}.shape.vertices: necesita al menos 3, no {n}")
    if not steps or len(set(steps)) != len(steps):
        raise ValueError(f"{where}.shape.steps: necesita saltos distintos, no {steps}")
    for s in steps:
        if not 1 <= s < n / 2:
            raise ValueError(
                f"{where}.shape.steps: cada salto cumple 1 ≤ s < {n}/2, y {s} no"
            )


def check_nested(
    shape: NestedShape, where: str, enemies: Mapping[str, EnemySpec]
) -> None:
    """Rechaza un jefe sin capas, con una capa que no es un polígono, que no queda
    dentro de la anterior o que se quiebra sin que la toquen, y una cría que no existe o
    que no te sigue: la oleada del jefe quizás nunca se limpiaría."""
    if not shape.layers:
        raise ValueError(f"{where}.shape.layers: necesita al menos una capa")
    outer = math.inf
    for index, layer in enumerate(shape.layers):
        at = f"{where}.shape.layers[{index}]"
        if layer.sides < 3:
            raise ValueError(f"{at}.sides: necesita al menos 3, no {layer.sides}")
        if not 0 < layer.scale < outer or (index == 0 and layer.scale != 1):
            raise ValueError(
                f"{at}.scale: la primera capa mide 1, y cada una es más chica que la"
                f" anterior, no {layer.scale}"
            )
        outer = layer.scale
        if not 0 <= layer.holds < 1:
            raise ValueError(f"{at}.holds: tiene que cumplir 0 ≤ holds < 1")
        if layer.brood and layer.brood not in enemies:
            raise ValueError(f"{at}.brood: no existe el enemigo {layer.brood!r}")
        if layer.brood and enemies[layer.brood].anchored:
            raise ValueError(f"{at}.brood: {layer.brood} es un anclado, y no te sigue")


def check_shapes(enemies: Mapping[str, EnemySpec]) -> None:
    """Rechaza al crear el mundo la primera figura inválida del balance, nombrando a
    su enemigo, para no fallar a mitad de la partida.

    Solo un polígono puede tener una `volley`: la salva sale de sus vértices."""
    for name, spec in enemies.items():
        where = f"enemies.{name}"
        if isinstance(spec.shape, NestedShape):
            check_nested(spec.shape, where, enemies)
        match spec.shape:
            case StarPolygonShape():
                check_shape(spec.shape, where)
            case CircleShape() | SegmentShape() | NestedShape():
                if any(isinstance(action, VolleySpec) for action in spec.actions):
                    raise ValueError(
                        f"{where}.actions: un {spec.shape.kind} no tiene vértices desde"
                        " donde disparar una volley"
                    )
