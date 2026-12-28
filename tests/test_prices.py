"""Tests de los precios de las tarjetas y del peligro en vivo (#110, ADR 0029 y 0037)."""

import random
from dataclasses import replace

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pygame.math import Vector2

from circlebh.balance import (
    BALANCE,
    Balance,
    BudgetPrice,
    CardSpec,
    DeckEntry,
    EnemyPrice,
    NoPrice,
    PlayerChange,
    PriceSpec,
    TimedPrice,
)
from circlebh.world.cards import Offer
from circlebh.world.clock import STEP
from circlebh.world.danger import NEUTRAL, Danger, danger_at
from circlebh.world.director import bar_at
from circlebh.world.enemy import Enemy
from circlebh.world.game import World
from circlebh.world.prices import check_prices, price_text


def con_tarjeta(price: PriceSpec, *, quieto: bool = True) -> Balance:
    """El balance real con una tarjeta `cara` que casi no cambia nada y cobra `price`."""
    cara = CardSpec(
        title="Cara",
        symbol="$",
        family="player",
        weapons=(),
        change=PlayerChange(kind="player", field="rerolls", op="add", values=(1.0,)),
        price=price,
    )
    director = BALANCE.director
    if quieto:
        director = replace(director, sections=(replace(director.sections[0], deck=()),))
    return replace(BALANCE, director=director, cards={**BALANCE.cards, "cara": cara})


def mundo(price: PriceSpec, *, quieto: bool = True) -> World:
    return World(
        con_tarjeta(price, quieto=quieto), random.Random(1), lethal=False, armed=False
    )


CARA = Offer("cara", "", 1.0)


def amenaza_comprada(price: PriceSpec | None) -> list[float]:
    """La amenaza que compra cada una de las dos primeras secciones, si la tarjeta se
    toma en el primer paso."""
    world = mundo(price or NoPrice(kind="none"), quieto=False)
    world.merge.allows = lambda _name: True  # type: ignore[method-assign]
    if price is not None:
        world.take(CARA)
    total = [0.0, 0.0]
    fin = sum(s.bars for s in BALANCE.director.sections[:2])
    director = world.director
    paso = 0
    while bar_at(paso + 1, director.spec.bpm) < fin:
        paso += 1
        for compra in director.update(paso, wave_alive=False, bodies=0):
            total[director.section_index] += (
                compra.count * BALANCE.enemies[compra.enemy].threat
            )
    return total


# --- El presupuesto ---


def test_presupuesto_multiplica_las_secciones_que_quedan() -> None:
    normal = amenaza_comprada(None)
    caro = amenaza_comprada(BudgetPrice(kind="budget", factor=1.5))
    # La sección en curso no cambia. La que sigue trae 1,5 veces la amenaza, con el
    # resto que no alcanza para una formación entera.
    assert caro[0] == normal[0]
    assert caro[1] == pytest.approx(1.5 * normal[1], rel=0.12)


def test_dos_presupuestos_se_multiplican() -> None:
    world = mundo(BudgetPrice(kind="budget", factor=1.5))
    world.take(CARA)
    world.take(CARA)
    assert world.director.budget_factor == pytest.approx(2.25)


def test_tarjeta_sin_precio_no_cambia_el_director() -> None:
    world = mundo(NoPrice(kind="none"))
    world.take(CARA)
    assert world.director.budget_factor == 1
    assert world.danger == NEUTRAL


# --- El peligro en vivo ---


def recorrido(price: PriceSpec, pasos: int = 60) -> float:
    """Cuánto avanza un hexágono que ya estaba vivo al tomar la tarjeta."""
    world = mundo(price)
    enemy = Enemy(BALANCE.enemies["hexagon"], Vector2(600, 0))
    world.enemies = [enemy]
    world.update(Vector2())
    world.take(CARA)
    antes = enemy.position.x
    for _ in range(pasos):
        world.update(Vector2())
    return antes - enemy.position.x


def test_danger_menor_que_uno_frena_a_todos() -> None:
    lento = EnemyPrice(kind="enemy", speed=0.5, cadence=1.0, sides=1.0)
    rapido = EnemyPrice(kind="enemy", speed=1.5, cadence=1.0, sides=1.0)
    normal = recorrido(NoPrice(kind="none"))
    assert recorrido(lento) < 0.6 * normal
    assert recorrido(rapido) > 1.3 * normal


def test_precio_con_duracion_termina_en_su_compas() -> None:
    world = mundo(TimedPrice(kind="timed", bars=2.0, speed=1.5, cadence=1.0, sides=1.0))
    world.take(CARA)
    bpm = BALANCE.director.bpm
    while bar_at(world.steps + 1, bpm) < 2.0:
        world.update(Vector2())
        assert world.danger.speed == 1.5
    world.update(Vector2())
    assert world.danger == NEUTRAL


def test_la_cadencia_se_lee_en_vivo() -> None:
    # Un triángulo que ya se está recuperando vuelve a avisar antes si sube la cadencia.
    def pasos_hasta_avisar(cadencia: float) -> int:
        precio = EnemyPrice(kind="enemy", speed=1.0, cadence=cadencia, sides=1.0)
        world = mundo(precio)
        triangulo = Enemy(BALANCE.enemies["triangle"], Vector2(280, 0))
        world.enemies = [triangulo]
        avisos = 0
        for paso in range(1200):
            world.update(Vector2())
            avisos += sum(type(e).__name__ == "Telegraph" for e in world.events)
            if avisos == 1 and world.danger == NEUTRAL and cadencia != 1:
                world.take(CARA)
            if avisos == 2:
                return paso
        raise AssertionError("no avisó dos veces")

    assert pasos_hasta_avisar(3.0) < pasos_hasta_avisar(1.0) - 40


@given(a=st.floats(0.1, 4.0), b=st.floats(0.1, 4.0), c=st.floats(0.1, 4.0))
def test_los_peligros_se_multiplican(a: float, b: float, c: float) -> None:
    junto = Danger(a, b, c) * Danger(b, c, a)
    assert junto == Danger(a * b, b * c, c * a)
    assert Danger(a, b, c) * NEUTRAL == Danger(a, b, c)


# --- El infinito que crece (ADR 0037) ---


@given(e=st.floats(0.0, 1e9), mas=st.floats(1.01, 1e3))
def test_en_el_infinito_el_peligro_crece_siempre(e: float, mas: float) -> None:
    endless = BALANCE.director.endless
    antes = danger_at(e, 3.0, endless)
    despues = danger_at((e + 1) * mas, 3.0, endless)
    assert despues.speed > antes.speed
    assert despues.cadence > antes.cadence
    assert despues.sides > antes.sides
    assert despues.speed < endless.speed_cap


def test_un_perseguidor_del_infinito_no_alcanza_al_jugador() -> None:
    # Justo: por mucho que crezca, el hexágono no corre más que el jugador de la base.
    rapidez = BALANCE.enemies["hexagon"].speed * BALANCE.director.endless.speed_cap
    assert rapidez < BALANCE.player.speed


def test_en_el_infinito_los_vivos_tambien_aceleran() -> None:
    # Con el tope lleno no nace nadie: si solo los nuevos trajeran el peligro, el
    # infinito se quedaría plano (ADR 0037).
    [infinito] = [s for s in BALANCE.director.sections if s.kind == "endless"]
    solo_hexagonos = replace(infinito, deck=(DeckEntry("hexagon", 1.0),))
    director = replace(BALANCE.director, sections=(solo_hexagonos,), max_alive=8)
    balance = replace(BALANCE, director=director)
    world = World(balance, random.Random(1), lethal=False, armed=False)
    pasos = round(25 / STEP)
    for _ in range(pasos):
        world.update(Vector2())
    viejos = list(world.enemies)
    antes = viejos[0].danger.speed
    for _ in range(pasos):
        world.update(Vector2())
    assert viejos == world.enemies
    assert all(viejo.danger.speed > antes for viejo in viejos)


# --- Los datos y el texto ---


@pytest.mark.parametrize(
    "price, campo",
    [
        (BudgetPrice(kind="budget", factor=0.0), "factor"),
        (EnemyPrice(kind="enemy", speed=0.0, cadence=1.0, sides=1.0), "speed"),
        (TimedPrice(kind="timed", bars=0.0, speed=1.0, cadence=1.0, sides=1.0), "bars"),
    ],
)
def test_precio_imposible_se_rechaza(price: PriceSpec, campo: str) -> None:
    with pytest.raises(ValueError, match=f"cards.cara.price.{campo}"):
        check_prices(con_tarjeta(price))


def test_el_texto_dice_que_cobra() -> None:
    assert price_text(NoPrice(kind="none")) == "precio: ninguno"
    assert (
        price_text(BudgetPrice(kind="budget", factor=1.12)) == "precio: enemigos × 1,12"
    )
    assert (
        price_text(EnemyPrice(kind="enemy", speed=0.9, cadence=1.0, sides=1.0))
        == "regalo: su rapidez × 0,9"
    )
    assert (
        price_text(
            TimedPrice(kind="timed", bars=8.0, speed=1.3, cadence=1.2, sides=1.0)
        )
        == "precio: su rapidez × 1,3 · sus ataques × 1,2 · por 8 compases"
    )
