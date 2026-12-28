"""Tests del jefe: las capas que se quiebran y el ataque al ritmo (ADR 0036)."""

import math
import random
from dataclasses import replace

import pytest
from pygame.math import Vector2

from circlebh.balance import (
    BALANCE,
    Balance,
    BarrageSpec,
    LayerSpec,
    NestedShape,
)
from circlebh.world.actions import Barrage, BarrageState, check_actions, step_actions
from circlebh.world.boss import brood, crumble
from circlebh.world.clock import STEP
from circlebh.world.director import bar_at, start_from
from circlebh.world.enemy import Enemy
from circlebh.world.enemy_bullets import EnemyBullet
from circlebh.world.euclid import SIXTEENTHS, euclid
from circlebh.world.events import Death, ExperienceDrop, LayerBroken, Regrow, Spawn
from circlebh.world.figures import check_shapes
from circlebh.world.game import World
from circlebh.world.regrowth import absorb

JEFE = BALANCE.enemies["boss"]
assert isinstance(JEFE.shape, NestedShape)
CAPAS = JEFE.shape.layers
[ATAQUE] = [a for a in JEFE.actions if isinstance(a, BarrageSpec)]
BAR = 4 * 60 / BALANCE.director.bpm
SOLO_JEFE = replace(BALANCE, director=start_from(BALANCE.director, "jefe"))
"""El tema desde el jefe."""


def capa(i: int) -> range:
    """Los índices de las líneas de la capa `i`."""
    start = sum(layer.sides for layer in CAPAS[:i])
    return range(start, start + CAPAS[i].sides)


def limite(i: int) -> int:
    """Con cuántas líneas ya no se sostiene la capa `i`."""
    return math.floor(CAPAS[i].holds * CAPAS[i].sides)


def dejar(enemy: Enemy, i: int, quedan: int) -> None:
    """Le quita líneas a la capa `i` hasta que le queden `quedan`."""
    for k in list(capa(i))[quedan:]:
        enemy.remove_edge(k)


def jefe(position: Vector2 | None = None) -> Enemy:
    # Con `is None`: `Vector2()` es falso, y `or` lo cambiaría por el de al lado.
    return Enemy(JEFE, Vector2(300, 0) if position is None else position)


# --- La figura ---


def test_cada_capa_es_un_poligono_de_su_escala() -> None:
    enemy = jefe()
    assert len(enemy.figure) == JEFE.shape.line_count == sum(c.sides for c in CAPAS)
    for i, layer in enumerate(CAPAS):
        puntas = {round(a.length(), 6) for a, _ in (enemy.figure[k] for k in capa(i))}
        assert puntas == {round(JEFE.radius * layer.scale, 6)}


def test_una_bala_pasa_por_el_hueco_y_golpea_la_de_adentro() -> None:
    quieto = Enemy(replace(JEFE, spin=0.0), Vector2())
    desde, hasta = Vector2(400, 1), Vector2(0, 1)
    entera = quieto.hit_by(desde, hasta)
    assert entera is not None and entera[1] in capa(0)
    quieto.remove_edge(entera[1])
    adentro = quieto.hit_by(desde, hasta)
    assert adentro is not None and adentro[1] in capa(1)


@pytest.mark.parametrize(
    "layers, campo",
    [
        ((), "layers"),
        ((LayerSpec(sides=2, scale=1.0, holds=0.3, brood="", count=0),), "sides"),
        ((LayerSpec(sides=6, scale=0.8, holds=0.3, brood="", count=0),), "scale"),
        ((LayerSpec(sides=6, scale=1.0, holds=1.0, brood="", count=0),), "holds"),
        ((LayerSpec(sides=6, scale=1.0, holds=0.3, brood="nadie", count=2),), "nadie"),
        # Un anclado no te sigue: la oleada del jefe quizás nunca se limpiaría.
        ((LayerSpec(sides=6, scale=1.0, holds=0.3, brood="star", count=2),), "anclado"),
    ],
)
def test_figura_invalida_se_rechaza(layers: tuple[LayerSpec, ...], campo: str) -> None:
    malo = replace(JEFE, shape=NestedShape(kind="nested", layers=layers))
    with pytest.raises(ValueError, match=f"enemies.boss.*{campo}"):
        check_shapes({**BALANCE.enemies, "boss": malo})


# --- Las capas ---


def test_la_capa_se_quiebra_al_llegar_a_su_limite() -> None:
    enemy = jefe()
    dejar(enemy, 0, limite(0))
    [event] = crumble(enemy)
    assert (event.layer, len(event.lines)) == (0, limite(0))
    # Caen las demás de esa capa, y ninguna de otra.
    assert enemy.edges == [k for i in range(1, len(CAPAS)) for k in capa(i)]
    assert enemy.broken == 1
    # Borde: no se quiebra dos veces.
    assert crumble(enemy) == []


def test_una_capa_quebrada_no_vuelve_con_un_regenerador() -> None:
    # Lo encontró la revisión: una línea suelta revivía la capa de afuera, y el jefe
    # seguía vivo con todas sus capas quebradas.
    enemy = jefe()
    dejar(enemy, 0, limite(0))
    crumble(enemy)
    assert not enemy.wounded
    suelta = Enemy(BALANCE.enemies["stray_line"], Vector2(enemy.position))
    assert absorb([enemy, suelta], step=1) == ([], [])


def test_una_capa_en_pie_si_se_cura() -> None:
    # Borde: con la de afuera quebrada, vuelve la línea que falta de la que sigue.
    enemy = jefe()
    dejar(enemy, 0, limite(0))
    crumble(enemy)
    enemy.remove_edge(capa(1)[3])
    assert enemy.wounded
    suelta = Enemy(BALANCE.enemies["stray_line"], Vector2(enemy.position))
    [event], absorbidas = absorb([enemy, suelta], step=1)
    assert isinstance(event, Regrow)
    assert event.edge == capa(1)[3]
    assert absorbidas == [suelta]


def test_la_capa_aguanta_sobre_su_limite() -> None:
    enemy = jefe()
    dejar(enemy, 0, limite(0) + 1)
    assert crumble(enemy) == []
    assert enemy.broken == 0
    assert enemy.alive


def test_sin_ninguna_capa_muere() -> None:
    enemy = jefe()
    for i in range(len(CAPAS)):
        dejar(enemy, i, limite(i))
    assert len(crumble(enemy)) == len(CAPAS)
    assert not enemy.alive


def test_quebrar_no_mueve_las_lineas_que_quedan() -> None:
    enemy = jefe()
    enemy.angle = enemy.previous_angle = 0.7
    antes = dict(zip(enemy.edges, enemy.lines(), strict=True))
    dejar(enemy, 0, limite(0))
    crumble(enemy)
    for k, (a, b) in zip(enemy.edges, enemy.lines(), strict=True):
        assert a.distance_to(antes[k][0]) < 1e-6
        assert b.distance_to(antes[k][1]) < 1e-6


def test_la_cria_nace_afuera_y_no_encima_del_jugador() -> None:
    enemy = jefe(Vector2())
    spec = BALANCE.enemies["hexagon"]
    todas = brood(enemy, spec, 6, Vector2(5000, 0), 12.0, 1.2)
    assert len(todas) == 6
    for cria in todas:
        assert cria.position.length() >= enemy.radius + spec.radius
    # Borde: la que tocaría al jugador no nace.
    encima = todas[0].position
    assert len(brood(enemy, spec, 6, encima, 12.0, 1.2)) == 5


# --- El ataque ---


def solo_ataque(fase: int, jugador: Vector2, bars: float) -> list[tuple[int, int]]:
    """Las balas nuevas por paso, `(paso, cuántas)`, con el jefe quieto en el origen y
    `fase` capas quebradas."""
    enemy = Enemy(replace(JEFE, spin=0.0), Vector2())
    for i in range(fase):
        dejar(enemy, i, 0)
    crumble(enemy)
    bullets: list[EnemyBullet] = []
    disparos = []
    for paso in range(1, round(bars * BAR / STEP)):
        antes = len(bullets)
        step_actions(
            [enemy],
            jugador,
            random.Random(1),
            bullets,
            BALANCE.enemy_bullet,
            paso,
            BAR,
        )
        if len(bullets) > antes:
            disparos.append((paso, len(bullets) - antes))
    return disparos


@pytest.mark.parametrize("fase", range(len(CAPAS)))
def test_dispara_solo_en_los_golpes_de_su_ritmo(fase: int) -> None:
    spec = ATAQUE.phases[fase]
    disparos = solo_ataque(fase, Vector2(500, 0), 12)
    assert disparos
    ritmo = euclid(spec.hits, SIXTEENTHS)
    for paso, cuantas in disparos:
        semicorchea = math.floor(paso * STEP / (BAR / SIXTEENTHS))
        assert ritmo[semicorchea % SIXTEENTHS]
        assert cuantas in (spec.arms, spec.arms * 2)


def test_calla_entre_rondas_y_avisa_antes() -> None:
    enemy = Enemy(replace(JEFE, spin=0.0), Vector2())
    [barrage] = [a for a in enemy.actions if isinstance(a, Barrage)]
    bullets: list[EnemyBullet] = []
    estados = []
    for paso in range(1, round(12 * BAR / STEP)):
        antes = len(bullets)
        step_actions(
            [enemy],
            Vector2(500, 0),
            random.Random(1),
            bullets,
            BALANCE.enemy_bullet,
            paso,
            BAR,
        )
        if len(bullets) > antes:
            assert barrage.state is BarrageState.FIRING
        if not estados or estados[-1] is not barrage.state:
            estados.append(barrage.state)
    # Parte callado, y nunca dispara sin haber avisado.
    ronda = [BarrageState.RESTING, BarrageState.WARNING, BarrageState.FIRING]
    assert estados[:6] == ronda * 2


def test_el_reflejo_dispara_para_los_dos_lados() -> None:
    fase = next(i for i, p in enumerate(ATAQUE.phases) if p.mirror)
    cuantas = {n for _, n in solo_ataque(fase, Vector2(500, 0), 12)}
    # El primer disparo de la ronda sale sin girar: el reflejo cae sobre sí mismo.
    assert cuantas == {ATAQUE.phases[fase].arms, ATAQUE.phases[fase].arms * 2}


def test_no_dispara_fuera_de_la_vista() -> None:
    lejos = Vector2(ATAQUE.max_distance + 200, 0)
    assert solo_ataque(0, lejos, 12) == []


def test_ninguna_bala_nace_encima_del_jugador() -> None:
    # Borde: pegado a la capa de afuera, las que nacerían a menos de `clearance` no
    # salen. Las demás, sí.
    pegado = Vector2(JEFE.radius + 20, 0)
    enemy = Enemy(replace(JEFE, spin=0.0), Vector2())
    bullets: list[EnemyBullet] = []
    for paso in range(1, round(8 * BAR / STEP)):
        nuevas = len(bullets)
        step_actions(
            [enemy],
            pegado,
            random.Random(1),
            bullets,
            BALANCE.enemy_bullet,
            paso,
            BAR,
        )
        for bala in bullets[nuevas:]:
            assert bala.position.distance_to(pegado) >= ATAQUE.clearance
    assert bullets


def test_ataque_sin_fases_se_rechaza() -> None:
    malo = replace(JEFE, actions=(replace(ATAQUE, phases=()),))
    with pytest.raises(ValueError, match=r"enemies.boss.actions.*phases"):
        check_actions({**BALANCE.enemies, "boss": malo})


# --- El jefe en la partida ---


def mundo_del_jefe(balance: Balance = SOLO_JEFE) -> World:
    world = World(balance, random.Random(3), lethal=False, armed=False)
    for _ in range(3):
        world.update(Vector2())
    return world


def el_jefe(world: World) -> Enemy:
    [enemy] = [e for e in world.enemies if e.spec is JEFE]
    return enemy


def test_el_jefe_llega_solo() -> None:
    world = mundo_del_jefe()
    assert [e.spec for e in world.enemies] == [JEFE]


def test_los_precios_no_traen_dos_jefes() -> None:
    # Negativo: el precio de presupuesto trae más enemigos, no otro jefe.
    balance = replace(
        SOLO_JEFE,
        director=replace(
            SOLO_JEFE.director,
            sections=(
                replace(BALANCE.director.sections[0], bars=4.0, deck=()),
                *SOLO_JEFE.director.sections,
            ),
        ),
    )
    world = World(balance, random.Random(3), lethal=False, armed=False)
    world.director.budget_factor = 5.0
    for _ in range(round(6 * BAR / STEP)):
        world.update(Vector2())
    assert world.director.section.name == "jefe"
    assert sum(e.spec is JEFE for e in world.enemies) == 1


def test_al_quebrarse_suelta_su_cria_con_su_oleada() -> None:
    world = mundo_del_jefe()
    enemy = el_jefe(world)
    dejar(enemy, 0, limite(0))
    world.update(Vector2())
    assert [e.layer for e in world.events if isinstance(e, LayerBroken)] == [0]
    crias = [e.enemy for e in world.events if isinstance(e, Spawn)]
    assert len(crias) == CAPAS[0].count
    assert {c.spec for c in crias} == {BALANCE.enemies[CAPAS[0].brood]}
    assert all(c.wave == enemy.wave for c in crias)


def test_el_tema_espera_al_jefe() -> None:
    world = mundo_del_jefe()
    bars = SOLO_JEFE.director.sections[0].bars
    while bar_at(world.steps, SOLO_JEFE.director.bpm) < bars + 4:
        world.update(Vector2())
    assert world.director.section.name == "jefe"


def test_al_morir_deja_varios_niveles_y_tiempo_para_recogerlos() -> None:
    world = mundo_del_jefe()
    enemy = el_jefe(world)
    enemy.position = Vector2(300, 0)
    for k in list(enemy.edges):
        enemy.remove_edge(k)
    world.update(Vector2())
    assert any(isinstance(e, Death) and e.enemy is enemy for e in world.events)
    [punto] = [e.orb for e in world.events if isinstance(e, ExperienceDrop)]
    assert punto.value == JEFE.threat
    niveles = 0
    for _ in range(round(60 / STEP)):
        if world.director.section.name != "jefe":
            break
        if world.hand:
            world.choose(0)
            niveles += 1
        # Limpia también a la cría, que es parte de la oleada.
        for cria in world.enemies:
            cria.drop_edges(list(cria.edges))
        # Va a buscarlo: el infinito borra los puntos, así que tiene que alcanzar.
        hacia = punto.position - world.player.position
        world.update(hacia.normalize() if hacia.length() > 1 else Vector2())
    assert world.director.section.name == "infinito"
    assert niveles >= 3


def test_el_jefe_esta_entre_el_drop_2_y_el_infinito() -> None:
    nombres = [s.name for s in BALANCE.director.sections]
    assert nombres[-3:] == ["drop_2", "jefe", "infinito"]


def test_un_enemigo_sin_capas_no_se_quiebra() -> None:
    # Negativo: `crumble` no toca a los demás.
    hexagono = Enemy(BALANCE.enemies["hexagon"], Vector2())
    for k in range(5):
        hexagono.remove_edge(k)
    assert crumble(hexagono) == []
    assert hexagono.edges == [5]
