"""Tests de los vecinos de un tramo: nunca faltan los que una bala tocaría (ADR 0040).

Que sobren solo cuesta tiempo. Que falte uno sería una bala que atraviesa a un enemigo.
"""

import math

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pygame.math import Vector2

from circlebh.balance import BALANCE
from circlebh.world.enemy import Enemy
from circlebh.world.nearby import Nearby, cells_around

# Las figuras que no se parecen: polígonos, la estrella grande, el jefe y el círculo.
TIPOS = ["hexagon", "triangle", "red_star", "boss", "circle", "divider"]

coordenada = st.floats(min_value=-400, max_value=400)
corrida = st.floats(min_value=-60, max_value=60)


@st.composite
def enemigo(draw: st.DrawFn) -> Enemy:
    """Uno en cualquier pose, que en el último paso se corrió, giró y ya perdió su centro."""
    enemy = Enemy(
        BALANCE.enemies[draw(st.sampled_from(TIPOS))],
        Vector2(draw(coordenada), draw(coordenada)),
    )
    enemy.previous = enemy.position + Vector2(draw(corrida), draw(corrida))
    enemy.angle = draw(st.floats(min_value=-7, max_value=7))
    enemy.previous_angle = enemy.angle + draw(st.floats(min_value=-2, max_value=2))
    enemy.offset = Vector2(draw(corrida), draw(corrida)) / 4
    return enemy


@given(
    enemigos=st.lists(enemigo(), max_size=12),
    inicio=st.tuples(coordenada, coordenada),
    avance=st.tuples(corrida, corrida),
    radio=st.floats(min_value=0, max_value=60),
)
def test_no_falta_ninguno_de_los_que_toca(
    enemigos: list[Enemy],
    inicio: tuple[float, float],
    avance: tuple[float, float],
    radio: float,
) -> None:
    start = Vector2(inicio)
    end = start + Vector2(avance)
    tocados = [e for e in enemigos if e.touched_by(start, end, radio) is not None]
    vecinos = Nearby(enemigos).to_segment(start, end, radio)
    assert all(any(e is v for v in vecinos) for e in tocados)


@given(
    enemigos=st.lists(enemigo(), max_size=12),
    inicio=st.tuples(coordenada, coordenada),
)
def test_vienen_en_el_orden_de_la_lista_y_sin_repetir(
    enemigos: list[Enemy], inicio: tuple[float, float]
) -> None:
    # El orden desempata entre dos golpes a la vez: cambiarlo cambiaría la partida.
    vecinos = Nearby(enemigos).to_segment(Vector2(inicio), Vector2(inicio), 50)
    lugares = [next(i for i, e in enumerate(enemigos) if e is v) for v in vecinos]
    assert lugares == sorted(set(lugares))


def test_los_lejanos_quedan_afuera() -> None:
    cerca = Enemy(BALANCE.enemies["hexagon"], Vector2(20, 0))
    lejos = Enemy(BALANCE.enemies["hexagon"], Vector2(900, 0))
    vecinos = Nearby([lejos, cerca]).to_segment(Vector2(), Vector2(5, 0), 6)
    assert vecinos == [cerca]


def test_sin_enemigos_no_hay_vecinos() -> None:
    assert Nearby([]).to_segment(Vector2(), Vector2(5, 0), 6) == []


def test_una_posicion_no_finita_da_error() -> None:
    enemy = Enemy(BALANCE.enemies["hexagon"], Vector2(math.nan, 0))
    with pytest.raises(ValueError, match="finita"):
        Nearby([enemy])


def test_sabe_si_unas_celdas_estan_vacias() -> None:
    vecinos = Nearby([Enemy(BALANCE.enemies["hexagon"], Vector2(300, 0))])
    assert vecinos.is_empty(cells_around(Vector2(-300, 0), 6))
    assert not vecinos.is_empty(cells_around(Vector2(290, 0), 6))


def test_con_uno_que_gira_demasiado_ninguna_celda_esta_vacia() -> None:
    # No se puede acotar dónde toca, así que hay que medirlo siempre.
    enemy = Enemy(BALANCE.enemies["hexagon"], Vector2(300, 0))
    enemy.previous_angle = enemy.angle + 1
    assert not Nearby([enemy]).is_empty(cells_around(Vector2(-300, 0), 6))
