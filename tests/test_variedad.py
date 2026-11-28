"""El test de variedad (#106): las partidas llegan a formas distintas (ADR 0029).

Se juega sin mundo, sobre `Loadout`: en cada nivel, la mano de verdad (`deal`) reparte
sus tres tarjetas, con la que favorece a las de forma, y se elige una al azar, como un
jugador sin preferencias. Tras 3 tarjetas se mide la clase de forma de lo que quedó
(`loadout_shape`): qué tan común es la más común, y `2^H`, el número efectivo de formas.
"""

import math
import random
from collections import Counter

import pytest

from circlebh.balance import BALANCE
from circlebh.world.cards import Loadout, apply, deal, loadout_shape

PARTIDAS = 500
TARJETAS = 3
"""Con 8 tarjetas la medida satura: las 500 partidas terminan en 500 formas distintas.
Con 3 todavía distingue (decisión del autor, 2026-11-28)."""

TOPE = 0.03
"""La forma más común no pasa de esta proporción. Medido el 2026-11-28: 0,8 %."""

PISO = 300.0
"""`2^H`, el número efectivo de formas, no baja de esto. Medido el 2026-11-28: 431."""


def jugar(rng: random.Random) -> Loadout:
    """Una partida de `TARJETAS` tarjetas al azar con efecto, desde el punto solo."""
    estado = Loadout(
        weapons={"f1": BALANCE.weapon},
        taken={"f1": ()},
        base=BALANCE.weapon,
        player=BALANCE.player,
        rerolls=0,
        banishes=0,
    )
    for _ in range(TARJETAS):
        mano = deal(estado, BALANCE.cards, BALANCE.level_up, set(), rng)
        if not mano:
            break
        estado = apply(rng.choice(mano), estado, BALANCE.cards)
    return estado


def medir(partidas: int, semilla: int) -> tuple[float, float]:
    """La proporción de la forma más común y `2^H`, en `partidas` partidas."""
    rng = random.Random(semilla)
    formas = Counter(loadout_shape(jugar(rng)) for _ in range(partidas))
    total = sum(formas.values())
    entropia = -sum(n / total * math.log2(n / total) for n in formas.values())
    return max(formas.values()) / total, 2**entropia


@pytest.mark.simulacion
def test_variedad_de_formas() -> None:
    comun, efectivas = medir(PARTIDAS, semilla=1)
    assert comun <= TOPE
    assert efectivas >= PISO
