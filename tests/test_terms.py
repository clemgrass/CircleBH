"""Tests del camino del punto en modo fórmula y de sus operadores (ADR 0034).

La posición de lo que dispara un arma es una función pura de su `spec` y del tiempo, en
el marco local del disparo, con `û = (1, 0)` y `n̂ = (0, 1)`.
"""

from dataclasses import replace

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pygame.math import Vector2

from circlebh.balance import BALANCE, AdvanceTerm, WeaponSpec
from circlebh.world.terms import derive, integrate, offset_at

POINT = BALANCE.weapon
TIEMPOS = st.floats(min_value=0, max_value=3, allow_nan=False)
COEFICIENTES = st.lists(
    # Sin subnormales: `τ·5e-324` se redondea a 0, y eso es del float, no del operador.
    st.floats(min_value=-500, max_value=500, allow_nan=False, allow_subnormal=False),
    min_size=1,
    max_size=4,
)


def con_avance(*coeficientes: float) -> WeaponSpec:
    return replace(
        POINT,
        path=(AdvanceTerm(kind="advance", axis="along", coefficients=coeficientes),),
    )


def cerca(a: Vector2, b: Vector2) -> bool:
    return a.x == pytest.approx(b.x, abs=1e-6) and a.y == pytest.approx(b.y, abs=1e-6)


# --- El camino ---


@given(TIEMPOS)
def test_punto_sigue_su_formula(t: float) -> None:
    # Confirmación del ADR 0034: el punto escrito por momentos es `p₀ + v·t·û`.
    assert cerca(offset_at(POINT, t), Vector2(300 * t, 0))


def test_sin_avance_no_se_mueve() -> None:
    # Negativo: sin términos, el punto se queda donde nació.
    quieto = replace(POINT, path=())
    for t in (0.0, 0.5, 2.0):
        assert offset_at(quieto, t) == Vector2()


# --- Los operadores ---


@given(TIEMPOS)
def test_derivar_el_punto_da_v_tau(t: float) -> None:
    # `d/dt` de `v·t`, por `τ = 0,5`, es `v·τ = 150`: la mina de hoy, con grado 0.
    mina = derive(POINT)
    assert mina.path[0].coefficients == (150.0,)
    assert cerca(offset_at(mina, t), Vector2(150, 0))


def test_integrar_el_punto_da_grado_dos() -> None:
    # `∫ v·t dt / τ` es `v·t²/(2τ)`: con `v = 300` y `τ = 0,5`, el coeficiente es 300.
    assert integrate(POINT).path[0].coefficients == (0.0, 0.0, 300.0)


@given(COEFICIENTES)
def test_derivar_deshace_integrar(coeficientes: list[float]) -> None:
    vuelta = derive(integrate(con_avance(*coeficientes)))
    assert _sin_ceros_finales(vuelta.path[0].coefficients) == pytest.approx(
        _sin_ceros_finales(tuple(coeficientes))
    )


@given(COEFICIENTES)
def test_integrar_deshace_derivar_sin_c0(coeficientes: list[float]) -> None:
    # Borde: `d/dt` pierde `c₀`, así que solo con `c₀ = 0` se recupera el original.
    arma = con_avance(0.0, *coeficientes)
    vuelta = integrate(derive(arma))
    assert _sin_ceros_finales(vuelta.path[0].coefficients) == pytest.approx(
        _sin_ceros_finales((0.0, *coeficientes))
    )


def test_derivar_una_constante_deja_sin_avance() -> None:
    # Negativo: la derivada de `[150]` es 0, y "sin avance" es la lista vacía.
    assert derive(derive(POINT)).path[0].coefficients == ()


def _sin_ceros_finales(coeficientes: tuple[float, ...]) -> tuple[float, ...]:
    lista = list(coeficientes)
    while lista and lista[-1] == 0:
        lista.pop()
    return tuple(lista)
