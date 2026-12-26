"""Tests de los anillos de protección y del que revienta (#107 y #108)."""

import random
from dataclasses import replace

import pytest
from pygame.math import Vector2

from circlebh.balance import BALANCE, Balance
from circlebh.world.burst import Burst
from circlebh.world.cards import Offer, available
from circlebh.world.clock import STEP
from circlebh.world.enemy import Enemy
from circlebh.world.enemy_bullets import EnemyBullet
from circlebh.world.events import PlayerDeath, RingBroken
from circlebh.world.experience import Orb
from circlebh.world.game import World

QUIETO = replace(
    BALANCE,
    director=replace(
        BALANCE.director,
        sections=(replace(BALANCE.director.sections[0], deck=()),),
    ),
)
"""El balance real sin apariciones."""
R0 = BALANCE.player.radius
DELTA = BALANCE.rings.spacing


def mundo(*tarjetas: str, balance: Balance = QUIETO) -> World:
    """Un mundo sin armas ni apariciones, con esas tarjetas del jugador ya tomadas."""
    world = World(balance, random.Random(1), armed=False)
    for nombre in tarjetas:
        [valor, *_] = balance.cards[nombre].change.values  # type: ignore[union-attr]
        world.take(Offer(nombre, "", valor))
    return world


def encima(world: World) -> Enemy:
    """Un hexágono cuya línea toca al jugador, y lo deja en el mundo."""
    enemy = Enemy(world.balance.enemies["hexagon"], Vector2(22, 0))
    world.enemies.append(enemy)
    return enemy


# --- Los anillos (#107) ---


def test_anillos_a_r0_mas_i_delta() -> None:
    assert mundo().player.radius == R0
    assert mundo("ring").player.radius == pytest.approx(R0 + DELTA)
    assert mundo("ring", "ring", "ring").player.radius == pytest.approx(R0 + 3 * DELTA)


def test_radio_menor_achica_todos() -> None:
    world = mundo("ring", "ring", "player_radius")
    [factor] = BALANCE.cards["player_radius"].change.values  # type: ignore[union-attr]
    assert world.player.ring_radii == pytest.approx(
        [R0 * factor + DELTA, R0 * factor + 2 * DELTA]
    )


def test_golpe_rompe_el_de_afuera_e_invulnera() -> None:
    world = mundo("ring", "ring")
    encima(world)
    world.update(Vector2())
    assert world.game_over is False
    assert world.player.rings == 1
    assert world.player.invulnerable is True
    assert [e.rings_left for e in world.events if isinstance(e, RingBroken)] == [1]


def test_invulnerable_no_pierde_otro_anillo() -> None:
    # Borde: el enemigo sigue encima, y mientras dura la invulnerabilidad no pasa nada.
    world = mundo("ring", "ring")
    encima(world)
    pasos = round(BALANCE.rings.invulnerability / STEP)
    for _ in range(pasos):
        world.enemies = []
        encima(world)
        world.update(Vector2())
    assert world.player.rings == 1
    world.enemies = []
    encima(world)
    world.update(Vector2())
    assert world.player.rings == 0


def test_sin_anillos_el_golpe_termina() -> None:
    world = mundo()
    encima(world)
    world.update(Vector2())
    assert world.game_over is True
    assert any(isinstance(e, PlayerDeath) for e in world.events)


def test_una_bala_tambien_rompe_un_anillo() -> None:
    world = mundo("ring")
    world.enemy_bullets.append(EnemyBullet(Vector2(30, 0), Vector2(-600, 0)))
    for _ in range(3):
        world.update(Vector2())
    assert world.game_over is False
    assert world.player.rings == 0


def test_mas_carga_atrae_experiencia_y_enjambre() -> None:
    def distancias(*tarjetas: str) -> tuple[float, float]:
        world = mundo(*tarjetas)
        orb = Orb(Vector2(200, 0), 1.0)
        enemy = Enemy(BALANCE.enemies["hexagon"], Vector2(-300, 0))
        world.orbs.append(orb)
        world.enemies.append(enemy)
        for _ in range(20):
            world.update(Vector2())
        return orb.position.length(), enemy.position.length()

    normal, cargado = distancias(), distancias("player_charge", "player_charge")
    assert cargado[0] < normal[0]
    assert cargado[1] < normal[1]


# --- El reventón (#108) ---


def test_reventon_borra_balas_que_cruza() -> None:
    world = mundo("ring", "ring_burst")
    cerca = EnemyBullet(Vector2(0, 90), Vector2())
    lejos = EnemyBullet(Vector2(0, BALANCE.burst.radius + 60), Vector2())
    world.enemy_bullets += [cerca, lejos]
    encima(world)
    for _ in range(60):
        world.update(Vector2())
    assert world.enemy_bullets == [lejos]


def test_reventon_aleja_enemigos() -> None:
    def distancia(*tarjetas: str) -> float:
        world = mundo(*tarjetas)
        enemy = encima(world)
        for _ in range(20):
            world.update(Vector2())
        return enemy.position.distance_to(world.player.position)

    assert distancia("ring", "ring_burst") > distancia("ring") + 60


def test_reventon_termina_en_su_radio() -> None:
    # Borde: crece hasta su radio exacto, y ahí termina.
    burst = Burst(Vector2(), 20.0, BALANCE.burst, level=1)
    mayor = 0.0
    while not burst.done:
        burst.step([], [])
        mayor = max(mayor, burst.radius)
    assert mayor == pytest.approx(BALANCE.burst.radius)


def test_reventon_mueve_menos_a_los_pesados() -> None:
    # Un jefe no sale volando: se corre según su masa.
    liviano = Enemy(BALANCE.enemies["triangle"], Vector2(50, 0))
    pesado = Enemy(
        replace(BALANCE.enemies["hexagon"], mass_per_line=100.0), Vector2(0, 50)
    )
    burst = Burst(Vector2(), 20.0, BALANCE.burst, level=1)
    while not burst.done:
        burst.step([liviano, pesado], [])
    assert liviano.position.length() == pytest.approx(BALANCE.burst.radius)
    assert pesado.position.length() < 80


def test_reventon_no_mueve_a_los_anclados() -> None:
    estrella = Enemy(BALANCE.enemies["star"], Vector2(60, 0))
    burst = Burst(Vector2(), 20.0, BALANCE.burst, level=1)
    while not burst.done:
        burst.step([estrella], [])
    assert estrella.position == Vector2(60, 0)


def test_sin_la_tarjeta_no_revienta() -> None:
    world = mundo("ring")
    encima(world)
    world.update(Vector2())
    assert world.player.rings == 0
    assert world.bursts == []


def test_sin_anillos_no_se_ofrece_el_reventon() -> None:
    # Una tarjeta sin efecto no se ofrece (ADR 0029).
    def ofrecidas(world: World) -> set[str]:
        nivel = BALANCE.level_up
        return {n for n, _ in available(world.loadout, BALANCE.cards, nivel, set())}

    assert "ring_burst" not in ofrecidas(mundo())
    assert "ring_burst" in ofrecidas(mundo("ring"))


@pytest.mark.parametrize(
    "tarjeta, campo", [("rerolls", "rerolls"), ("banishes", "banishes")]
)
def test_mas_usos_de_reroll_y_banish(tarjeta: str, campo: str) -> None:
    antes, despues = mundo(), mundo(tarjeta)
    assert getattr(despues, campo) == getattr(antes, campo) + 1
