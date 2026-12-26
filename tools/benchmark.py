"""Mide los milisegundos por paso de `World.update` en escenarios cargados (ADR 0006).

- **enjambre:** 300 hexágonos apretados alrededor del jugador quieto (ADR 0021).
- **jefe:** un enemigo de 100 líneas, solo y al alcance del arma, para medir las balas
  contra muchas líneas (ADR 0020).
- **infinito:** `max_alive` cuerpos del mazo del infinito, con sus ataques, que es lo
  que fija el tope (decisión 73).
- **infinito-tarde:** lo mismo, con la rapidez en su tope y el triple de cadencia, que
  crece sin tope (ADR 0037).
- **arsenal:** el infinito contra cuatro armas muy mejoradas, con cientos de balas a la
  vez (ADR 0040).

En todos, el arma dispara, el contacto no termina la partida y no aparecen enemigos
nuevos, así que se mide siempre lo mismo. La meta es menos de 16,6 ms por paso: 60 FPS.

Se corre a mano: en la CI, un test de tiempo sería inestable.
"""

import random
import statistics
import sys
import time
from collections.abc import Callable
from dataclasses import replace

from pygame.math import Vector2

from circlebh.balance import (
    BALANCE,
    CooldownCadence,
    EnemyPrice,
    HarmonicTerm,
    PierceHit,
    RotatedSpread,
    StarPolygonShape,
)
from circlebh.world.danger import NEUTRAL, Danger
from circlebh.world.director import body_weight, deck_weights
from circlebh.world.enemy import Enemy
from circlebh.world.game import World
from circlebh.world.swarm import lattice
from circlebh.world.weapons import ProjectileWeapon

WARMUP_STEPS = 60
MEASURED_STEPS = 600
BUDGET_MS = 1000 / 60
ENDLESS_SPACING = 100.0
"""La separación de la red del infinito: más que el núcleo duro entre los más grandes,
dos estrellas (`1,2 · (40 + 40) = 96`), para que nadie nazca encimado."""

LATE = Danger(BALANCE.director.endless.speed_cap, 3.0, 1.0)
"""El peligro de un infinito largo."""

QUIET = replace(
    BALANCE,
    director=replace(
        BALANCE.director,
        sections=(replace(BALANCE.director.sections[0], deck=()),),
    ),
    experience=replace(BALANCE.experience, base=1e9),
)
"""El balance real, sin apariciones durante la medición: un director sin mazo no
compra. Y sin subir de nivel: con la mano abierta el mundo se detiene."""


def swarm_world() -> World:
    """300 hexágonos en una red triangular apretada alrededor del jugador."""
    world = World(QUIET, random.Random(1), lethal=False)
    hexagon = QUIET.enemies["hexagon"]
    world.enemies = [Enemy(hexagon, p) for p in lattice(Vector2(), 300, 60)]
    return world


def boss_world() -> World:
    """Un enemigo quieto de 100 líneas a 300 unidades: el único blanco del arma."""
    world = World(QUIET, random.Random(1), lethal=False)
    hexagon = QUIET.enemies["hexagon"]
    boss = replace(
        hexagon,
        shape=StarPolygonShape(vertices=100, steps=(1,)),
        radius=200.0,
        charge_per_line=0.0,
        patterns=(),
    )
    world.enemies = [Enemy(boss, Vector2(300, 0))]
    return world


def endless_world(danger: Danger) -> World:
    """`max_alive` cuerpos del mazo del infinito, sorteados por peso con `Random(1)`, en
    una red triangular alrededor del jugador, todos con el peligro `danger`.

    Un divisor cuenta por sus fragmentos (`body_weight`), así que se sortea solo entre
    los que caben en lo que queda del tope."""
    world = World(QUIET, random.Random(1), lethal=False)
    enemies = QUIET.enemies
    [section] = [s for s in BALANCE.director.sections if s.kind == "endless"]
    rng = random.Random(1)
    room = BALANCE.director.max_alive
    specs = []
    while room > 0:
        deck = [
            (enemies[entry.enemy], weight)
            for entry, weight in zip(
                section.deck, deck_weights(section, enemies, 1.0), strict=True
            )
            if body_weight(enemies[entry.enemy], enemies) <= room
        ]
        [spec] = rng.choices([s for s, _ in deck], [w for _, w in deck])
        specs.append(spec)
        room -= body_weight(spec, enemies)
    positions = lattice(Vector2(), len(specs), ENDLESS_SPACING)
    world.enemies = [
        Enemy(spec, p, danger) for spec, p in zip(specs, positions, strict=True)
    ]
    # El mundo pone el peligro en cada paso, así que entra como un precio.
    price = EnemyPrice("enemy", danger.speed, danger.cadence, danger.sides)
    world.prices.add(price, 0.0)
    return world


def arsenal_world() -> World:
    """El tope de cuerpos contra cuatro armas muy mejoradas: cada una reparte ocho puntos
    por disparo, que ondulan, atraviesan y viven más de un segundo.

    Los enemigos tienen 40 líneas para que aguanten toda la medición: con los del mazo,
    el plano queda vacío en un segundo."""
    world = World(QUIET, random.Random(1), lethal=False)
    hexagon = QUIET.enemies["hexagon"]
    sturdy = replace(hexagon, shape=StarPolygonShape(vertices=40, steps=(1,)))
    positions = lattice(Vector2(), BALANCE.director.max_alive, ENDLESS_SPACING)
    world.enemies = [Enemy(sturdy, position) for position in positions]
    spec = BALANCE.weapon
    spec = replace(
        spec,
        birth=replace(
            spec.birth,
            cadence=CooldownCadence("cooldown", 0.15),
            spread=RotatedSpread("rotated", 8),
        ),
        path=(*spec.path, HarmonicTerm("harmonic", "normal", 30.0, 8.0, 0.0)),
        hit=(PierceHit("pierce", 8),),
    )
    for rank in range(4):
        name = f"f{rank + 1}"
        world.arsenal[name] = ProjectileWeapon(spec, rank)
        world.taken[name] = ()
    return world


def measure(make_world: Callable[[], World]) -> tuple[float, float]:
    """El promedio y el percentil 95 de un paso, en ms."""
    world = make_world()
    for _ in range(WARMUP_STEPS):
        world.update(Vector2())
    times_ms = []
    for _ in range(MEASURED_STEPS):
        start = time.perf_counter()
        world.update(Vector2())
        times_ms.append((time.perf_counter() - start) * 1000)
    return statistics.fmean(times_ms), statistics.quantiles(times_ms, n=20)[-1]


def main() -> int:
    ok = True
    cases: list[tuple[str, Callable[[], World]]] = [
        ("enjambre", swarm_world),
        ("jefe", boss_world),
        ("infinito", lambda: endless_world(NEUTRAL)),
        ("infinito-tarde", lambda: endless_world(LATE)),
        ("arsenal", arsenal_world),
    ]
    for name, make_world in cases:
        mean, p95 = measure(make_world)
        ok = ok and mean < BUDGET_MS
        print(
            f"{name}: {MEASURED_STEPS} pasos, promedio {mean:.2f} ms, p95 {p95:.2f} ms"
            f" (meta: < {BUDGET_MS:.1f} ms)"
        )
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
