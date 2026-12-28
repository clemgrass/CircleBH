"""Las simulaciones largas sin ventana (ADR 0007).

Corren en `poe check` y en la CI, no en `poe fast`.
"""

import random
from dataclasses import replace
from itertools import combinations

import pytest
from pygame.math import Vector2

from circlebh.balance import BALANCE
from circlebh.pilot import (
    DodgingPilot,
    choose_at_random,
    simulate_dodging,
    simulate_worlds,
)
from circlebh.world.director import start_from
from circlebh.world.enemy import Enemy
from circlebh.world.game import World
from circlebh.world.swarm import lattice, step_swarm


@pytest.mark.simulacion
def test_simulacion_de_60_s_sin_errores() -> None:
    # Lo que se exige es que no haya excepciones. Las duraciones confirman que jugó los
    # 60 s completos. Y en una partida normal la red de seguridad no actúa: la ley de
    # cargas basta para que no se superpongan (foco de revisión 5 del plan del #27).
    worlds = simulate_worlds(BALANCE, seconds=60.0, seed=1)
    assert sum(world.elapsed for world in worlds) == pytest.approx(60.0)
    assert [world.separations for world in worlds] == [0] * len(worlds)


SEMILLAS_P1 = range(1, 11)
TOPE_P1 = 60.0
"""Hasta cuánto juega cada partida de P1, en segundos. Sin tope, la media con σ = 0,2
es de 87 s y con σ = 1,2, de 46 s (2026-11-25); con 60 s, la diferencia sigue clara y
el test tarda un cuarto."""


def vida_media_p1(sigma: float) -> float:
    """Cuánto vive P1 con `sigma`, en promedio, en la primera partida de cada semilla."""
    vidas = [
        simulate_dodging(BALANCE, TOPE_P1, seed, sigma)[0].elapsed
        for seed in SEMILLAS_P1
    ]
    return sum(vidas) / len(vidas)


@pytest.mark.simulacion
def test_menos_sigma_vive_al_menos_lo_mismo() -> None:
    # ADR 0030, Confirmación: el error σ simula la habilidad. Si con menos error no vive
    # al menos lo mismo, σ no sirve para medir el balance.
    assert vida_media_p1(0.2) >= vida_media_p1(1.2)


OLEADAS = [s.name for s in BALANCE.director.sections if s.kind == "wave"]
COMPASES_DE_OLEADA = 64.0
"""Cuánto puede durar a lo más una oleada, en compases: unos dos minutos. Lo normal es
que dure menos de 20 (medido el 2026-12-26)."""


@pytest.mark.simulacion
@pytest.mark.parametrize("oleada", OLEADAS)
def test_ninguna_oleada_queda_pegada(oleada: str) -> None:
    # ADR 0030, Confirmación: una oleada se limpia o termina la partida. Parte en ella
    # con el arma del inicio, que es el peor caso: nadie llega tan débil.
    balance = replace(BALANCE, director=start_from(BALANCE.director, oleada))
    pegadas = []
    for seed in range(1, 5):
        chooser = random.Random(seed)
        pilot = DodgingPilot(0.2, chooser)
        world = World(balance, random.Random(seed))
        while not world.game_over and world.director.section.name == oleada:
            choose_at_random(world, chooser)
            world.update(pilot(world))
            if world.elapsed > COMPASES_DE_OLEADA * world.bar_seconds:
                pegadas.append(seed)
                break
    assert pegadas == []


@pytest.mark.simulacion
def test_300_hexagonos_nunca_se_tocan() -> None:
    # 300 hexágonos en una red triangular apretada contra el jugador quieto, sin contacto
    # ni armas. `seek` y la carga del jugador los aprietan; el núcleo duro los sostiene
    # (ADR 0021). Ningún paso necesita la red de seguridad.
    world = World(BALANCE, random.Random(1), lethal=False, armed=False)
    hexagon = BALANCE.enemies["hexagon"]
    world.enemies = [Enemy(hexagon, p) for p in lattice(Vector2(), 300, 60)]
    for _ in range(600):
        world.update(Vector2())
    assert world.separations == 0
    for a, b in combinations(world.enemies, 2):
        assert a.position.distance_to(b.position) >= a.radius + b.radius


@pytest.mark.simulacion
def test_los_heridos_no_tiemblan_en_la_multitud() -> None:
    # Lo encontró la revisión del #27: un herido de 1 línea tiene masa 1, y el núcleo
    # (una fuerza que no depende de la masa) le da una rigidez seis veces mayor. Con
    # `ω·dt > 1`, Euler se pasa de un lado al otro en cada paso: tiembla a toda velocidad.
    # Aquí, 300 hexágonos con de 1 a 6 líneas al azar contra el jugador quieto. En los
    # últimos 2 s, ninguno puede invertir su velocidad de un paso al siguiente yendo a
    # más de 30 u/s, y la red de seguridad nunca actúa.
    rng = random.Random(1)
    hexagon = BALANCE.enemies["hexagon"]
    enemies = [Enemy(hexagon, p) for p in lattice(Vector2(), 300, 60)]
    for enemy in enemies:
        lines = hexagon.shape.line_count
        for k in rng.sample(range(lines), rng.randint(0, lines - 1)):
            enemy.remove_edge(k)
    separations = 0
    temblores = 0
    for paso in range(720):
        antes = [Vector2(enemy.velocity) for enemy in enemies]
        separations += step_swarm(
            enemies, Vector2(), Vector2(), BALANCE.player.charge, BALANCE.charges
        )
        if paso >= 600:
            temblores += sum(
                1
                for v, enemy in zip(antes, enemies, strict=True)
                if enemy.velocity.length() > 30 and v.dot(enemy.velocity) < 0
            )
    assert separations == 0
    assert temblores == 0
