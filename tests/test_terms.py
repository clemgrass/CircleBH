"""Tests del camino del punto en modo fórmula y de sus operadores (ADR 0034).

La posición de lo que dispara un arma es una función pura de su `spec` y del tiempo, en
el marco local del disparo, con `û = (1, 0)` y `n̂ = (0, 1)`.
"""

import itertools
import math
from dataclasses import replace

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pygame.math import Vector2

from circlebh.balance import (
    BALANCE,
    AdvanceTerm,
    DragTerm,
    HarmonicTerm,
    PathTerm,
    SpinTerm,
    WeaponSpec,
)
from circlebh.world.terms import (
    derive,
    has_normal_part,
    integrate,
    offset_at,
    turning,
)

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


# --- Los armónicos (V1 y V2) ---


def con_terminos(*terminos: PathTerm) -> WeaponSpec:
    return replace(POINT, path=(*POINT.path, *terminos))


def armonico(eje: str, amplitud: float, k: float, fase: float = 0.0) -> HarmonicTerm:
    return HarmonicTerm(
        kind="harmonic",
        axis=eje,  # type: ignore[arg-type]
        amplitude=amplitud,
        k=k,
        phase=fase,
    )


@given(TIEMPOS)
def test_armonico_normal_desvia_de_lado(t: float) -> None:
    # V1: `p(t) = v·t·û + A·sin(k·t)·n̂`.
    onda = con_terminos(armonico("normal", 30, 8))
    assert cerca(offset_at(onda, t), Vector2(300 * t, 30 * math.sin(8 * t)))


@given(TIEMPOS)
def test_armonico_along_avanza_a_tirones(t: float) -> None:
    # V2: el armónico va por `û`, y con `A·k > v` a ratos retrocede.
    tirones = con_terminos(armonico("along", 40, 12))
    assert cerca(offset_at(tirones, t), Vector2(300 * t + 40 * math.sin(12 * t), 0))


@given(TIEMPOS)
def test_dos_armonicos_se_suman(t: float) -> None:
    # Confirmación del ADR 0034.
    dos = con_terminos(armonico("normal", 30, 8), armonico("normal", 10, 20, 1.0))
    esperado = 30 * math.sin(8 * t) + 10 * math.sin(20 * t + 1.0)
    assert offset_at(dos, t).y == pytest.approx(esperado, abs=1e-6)


def test_armonico_de_amplitud_cero_no_cambia() -> None:
    # Negativo.
    plano = con_terminos(armonico("normal", 0, 8))
    for t in (0.1, 0.7, 2.0):
        assert cerca(offset_at(plano, t), offset_at(POINT, t))


def test_armonico_normal_tiene_parte_normal() -> None:
    # El reflejo (N5) se ofrece con una onda de lado, y no con una a lo largo.
    assert has_normal_part(con_terminos(armonico("normal", 30, 8)))
    assert not has_normal_part(con_terminos(armonico("along", 40, 12)))


# --- El giro (V3) ---


def giro(omega: float) -> SpinTerm:
    return SpinTerm(kind="spin", omega=omega)


@given(TIEMPOS)
def test_giro_gira_la_suma(t: float) -> None:
    # Confirmación del ADR 0034: un `spin` gira la suma de los términos en `Ω·t`.
    onda = con_terminos(armonico("normal", 30, 8))
    espiral = con_terminos(armonico("normal", 30, 8), giro(2.0))
    assert cerca(offset_at(espiral, t), offset_at(onda, t).rotate_rad(2.0 * t))


def test_dos_giros_se_suman() -> None:
    assert turning(con_terminos(giro(2.0), giro(0.5))) == 2.5


def test_giro_cero_no_cambia() -> None:
    # Negativo.
    quieto = con_terminos(giro(0.0))
    for t in (0.1, 0.7, 2.0):
        assert cerca(offset_at(quieto, t), offset_at(POINT, t))


def test_giro_tiene_parte_normal() -> None:
    assert has_normal_part(con_terminos(giro(2.0)))


# --- El bumerán, el rizo y la curva (V7, V8 y V9) ---


def test_bumeran_vuelve_en_t() -> None:
    # V7: con `[0, 300]` y `[0, 0, −c]`, el avance `300·t − c·t²` vuelve a 0 en `300/c`.
    bumeran = con_terminos(
        AdvanceTerm(kind="advance", axis="along", coefficients=(0, 0, -60))
    )
    assert cerca(offset_at(bumeran, 300 / 60), Vector2())
    assert offset_at(bumeran, 2.5).x == pytest.approx(375.0)


def test_bumeran_sigue_de_largo_y_vence() -> None:
    # Borde: después de volver, sigue por detrás de donde nació, y vence por distancia.
    bumeran = con_terminos(
        AdvanceTerm(kind="advance", axis="along", coefficients=(0, 0, -60))
    )
    assert offset_at(bumeran, 8.0).x < 0
    assert offset_at(bumeran, 9.0).length() > POINT.reach


RIZO = (
    armonico("along", 30, 20, math.pi),
    armonico("normal", 30, 20, -math.pi / 2),
    # La constante `R` es un armónico de `k = 0`: `R·sin(π/2)`. Así la escala la
    # amplitud, como a los otros dos, y no la tocan las perillas de avance.
    armonico("normal", 30, 0, math.pi / 2),
)


def test_rizo_parte_en_cero() -> None:
    assert cerca(offset_at(con_terminos(*RIZO), 0.0), Vector2())


@given(TIEMPOS)
def test_rizo_es_la_trocoide(t: float) -> None:
    # V8: `R·(−sin kt, 1 − cos kt)` sumado al avance.
    esperado = Vector2(300 * t - 30 * math.sin(20 * t), 30 * (1 - math.cos(20 * t)))
    assert cerca(offset_at(con_terminos(*RIZO), t), esperado)


def test_rizo_hace_rulos_si_r_mayor_que_v_sobre_k() -> None:
    # Con `R = 30 > v/k = 15`, a ratos el punto retrocede: dibuja rulos.
    xs = [offset_at(con_terminos(*RIZO), paso / 600).x for paso in range(600)]
    assert any(b < a for a, b in itertools.pairwise(xs))


def test_curva_se_tuerce_hacia_su_signo() -> None:
    # V9: `c·t²` por la normal: hacia `+n̂` con `c > 0` y hacia `−n̂` con `c < 0`.
    for c in (60.0, -60.0):
        curva = con_terminos(
            AdvanceTerm(kind="advance", axis="normal", coefficients=(0, 0, c))
        )
        assert offset_at(curva, 1.0).y == pytest.approx(c)


# --- El roce (T4) ---


def roce(tau: float) -> DragTerm:
    return DragTerm(kind="drag", tau=tau)


@given(st.floats(min_value=0, max_value=20, allow_nan=False))
def test_roce_tiende_a_v_tau_f(t: float) -> None:
    # T4: `a(t) = v·τ_f·(1 − e^{−t/τ_f})` nunca pasa de `v·τ_f` = 150.
    frena = con_terminos(roce(0.5))
    assert offset_at(frena, t).x <= 150.0
    assert offset_at(frena, t).x == pytest.approx(150 * (1 - math.exp(-t / 0.5)))


def test_roce_llega_casi_a_su_anillo() -> None:
    assert offset_at(con_terminos(roce(0.5)), 5.0).x == pytest.approx(150.0, rel=1e-3)


def test_dos_roces_se_componen() -> None:
    # Borde: el tiempo del camino pasa por los dos roces, en orden.
    s1 = 0.5 * (1 - math.exp(-1.0 / 0.5))
    s2 = 0.8 * (1 - math.exp(-s1 / 0.8))
    dos = con_terminos(roce(0.5), roce(0.8))
    assert offset_at(dos, 1.0).x == pytest.approx(300 * s2)


def test_roce_con_tau_grande_casi_no_frena() -> None:
    # Negativo: con `τ_f` mucho mayor que su vida, es casi el punto.
    assert offset_at(con_terminos(roce(1000.0)), 1.0).x == pytest.approx(300, rel=1e-3)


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
