"""Tests de `aim_direction`: apuntar con cualquier camino en modo fórmula (spec del
catálogo de mejoras, "Apuntar")."""

import math
from dataclasses import replace

from arma_de_prueba import POINT
from hypothesis import given
from hypothesis import strategies as st
from pygame.math import Vector2

from circlebh.balance import BALANCE, AdvanceTerm, SpinTerm, WeaponSpec
from circlebh.world.aim import aim_direction, intercept, ranked_target
from circlebh.world.enemy import Enemy
from circlebh.world.terms import offset_at

COORDENADA = st.floats(min_value=-300, max_value=300, allow_nan=False)
RAPIDEZ = st.floats(min_value=-150, max_value=150, allow_nan=False)


def con_termino(spec: WeaponSpec, termino: AdvanceTerm) -> WeaponSpec:
    return replace(spec, path=(*spec.path, termino))


def angulo_entre(a: Vector2, b: Vector2) -> float:
    """El ángulo entre `a` y `b`, en `[0, π]`."""
    return abs(math.remainder(math.atan2(a.y, a.x) - math.atan2(b.y, b.x), math.tau))


def donde_llega(spec: WeaponSpec, origen: Vector2, u: Vector2, t: float) -> Vector2:
    offset = offset_at(spec, t)
    return origen + u * offset.x + Vector2(-u.y, u.x) * offset.y


@given(COORDENADA, COORDENADA, RAPIDEZ, RAPIDEZ)
def test_con_el_punto_apunta_como_intercept(
    x: float, y: float, vx: float, vy: float
) -> None:
    # Con un camino recto, apuntar con el camino entero es la anticipación de hoy
    # (decisión 55): el mismo rumbo, con una tolerancia de 1e-6.
    objetivo, velocidad, origen = Vector2(x, y), Vector2(vx, vy), Vector2(5, -3)
    if objetivo.distance_to(origen) < 1:
        return
    esperado = intercept(origen, objetivo, velocidad, 300.0) - origen
    u = aim_direction(POINT, origen, objetivo, velocidad)
    assert u.length() == 1.0 or abs(u.length() - 1) < 1e-12
    assert angulo_entre(u, esperado) < 1e-6


def test_curva_llega_al_quieto() -> None:
    # Borde: con una curva por la normal, el disparo sale torcido y llega igual.
    curva = con_termino(
        POINT, AdvanceTerm(kind="advance", axis="normal", coefficients=(0, 0, 200))
    )
    objetivo = Vector2(250, 100)
    u = aim_direction(curva, Vector2(), objetivo, Vector2())
    llegadas = [
        donde_llega(curva, Vector2(), u, paso / 600).distance_to(objetivo)
        for paso in range(3000)
    ]
    assert min(llegadas) < 0.5
    # Y no sale derecho hacia él: la curva lo lleva.
    assert angulo_entre(u, objetivo) > 0.05


def test_espiral_llega_al_quieto_despues_de_girar() -> None:
    # V3: con giro, el disparo sale adelantado y le llega al enemigo después de girar.
    espiral = replace(POINT, path=(*POINT.path, SpinTerm(kind="spin", omega=2.0)))
    objetivo = Vector2(-100, 350)
    u = aim_direction(espiral, Vector2(), objetivo, Vector2())
    llegadas = [
        donde_llega(espiral, Vector2(), u, paso / 600).distance_to(objetivo)
        for paso in range(2000)
    ]
    assert min(llegadas) < 0.5
    assert angulo_entre(u, objetivo) > 0.5


HEXAGONO = BALANCE.enemies["hexagon"]


def enemigo(x: float, y: float, **cambios: object) -> Enemy:
    return Enemy(replace(HEXAGONO, **cambios), Vector2(x, y))  # type: ignore[arg-type]


def test_farthest_apunta_al_mas_lejano() -> None:
    # N8: `f₁` toma el primero del orden al revés, y `f₂` el segundo.
    cerca, medio, lejos = enemigo(100, 0), enemigo(0, 200), enemigo(-300, 0)
    enemigos = [cerca, lejos, medio]
    assert ranked_target(Vector2(), enemigos, 0, "farthest") is lejos
    assert ranked_target(Vector2(), enemigos, 1, "farthest") is medio


def test_most_lines_empata_por_distancia() -> None:
    # Borde: los dos tienen todas sus líneas; gana el más cercano. El herido va último.
    herido, lejos, cerca = enemigo(50, 0), enemigo(0, 300), enemigo(0, 100)
    herido.remove_edge(0)
    enemigos = [herido, lejos, cerca]
    objetivos = [ranked_target(Vector2(), enemigos, k, "most_lines") for k in range(3)]
    assert objetivos == [cerca, lejos, herido]


def test_threat_apunta_al_mas_peligroso() -> None:
    manso, bravo = enemigo(100, 0, threat=1.0), enemigo(400, 0, threat=3.0)
    assert ranked_target(Vector2(), [manso, bravo], 0, "threat") is bravo


def test_orden_sin_enemigos_no_hay_objetivo() -> None:
    # Negativo: con cualquier orden, sin apuntables no hay a quién.
    for orden in ("nearest", "farthest", "most_lines", "threat"):
        assert ranked_target(Vector2(), [], 0, orden) is None  # type: ignore[arg-type]


BUMERAN = con_termino(
    POINT, AdvanceTerm(kind="advance", axis="along", coefficients=(0.0, 0.0, -90.0))
)
"""Llega a 250, `v²/(4c)`, y vuelve: pasa por el jugador y sigue de largo."""


def test_bumeran_apunta_de_frente_al_que_no_alcanza() -> None:
    # Lo encontró la foto del README: a 1000, el primer cruce es a la vuelta, por
    # detrás del jugador y más allá del alcance (700). El punto ya no existe ahí.
    objetivo = Vector2(1000, 0)
    u = aim_direction(BUMERAN, Vector2(), objetivo, Vector2())
    assert angulo_entre(u, objetivo) < 1e-12


def test_bumeran_que_vuelve_dentro_del_alcance_si_dispara_al_reves() -> None:
    # Borde: a 400, el cruce a la vuelta sí ocurre. Es la única forma de pegarle.
    objetivo = Vector2(400, 0)
    u = aim_direction(BUMERAN, Vector2(), objetivo, Vector2())
    assert angulo_entre(u, -objetivo) < 1e-6


def test_mina_que_no_llega_apunta_a_donde_esta() -> None:
    # Negativo: una mina a 150 nunca cruza a un enemigo a 400; apunta hacia él.
    mina = replace(
        POINT,
        path=(AdvanceTerm(kind="advance", axis="along", coefficients=(150.0,)),),
        lifetime=3.0,
    )
    objetivo = Vector2(0, 400)
    u = aim_direction(mina, Vector2(), objetivo, Vector2(30, 0))
    assert angulo_entre(u, objetivo) < 1e-12
