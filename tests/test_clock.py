"""Tests del reloj de pasos fijos y de los pasos de captura (ADR 0005)."""

import itertools

import pytest
from hypothesis import given
from hypothesis import strategies as st

from circlebh.world.clock import (
    FixedStepClock,
    capture_steps,
    resume_distance,
    resume_rate,
    resume_steps,
    slowdown_distance,
    slowdown_rate,
    slowdown_steps,
    step_fraction,
)


def test_advance_un_paso() -> None:
    assert FixedStepClock().advance(1 / 60) == 1


def test_advance_acumula_el_resto() -> None:
    clock = FixedStepClock()
    assert clock.advance(1 / 120) == 0
    assert clock.advance(1 / 120) == 1


def test_advance_un_cuarto_de_segundo() -> None:
    assert FixedStepClock().advance(0.25) == 15


def test_advance_topa_una_pausa_larga() -> None:
    # Una pausa de 10 s no debe hacer correr 600 pasos de golpe.
    assert FixedStepClock().advance(10) == 15


def test_advance_multiplica_por_la_velocidad_despues_del_tope() -> None:
    # El tope es del tiempo real (ADR 0005): un frame normal a 20× da 20 pasos, no 15.
    assert FixedStepClock().advance(1 / 60, speed=20) == 20
    # Una pausa larga se topa en 0,25 s reales y recién ahí se multiplica: 15 × 2.
    assert FixedStepClock().advance(10, speed=2) == 30


def test_capture_steps_segundos_enteros() -> None:
    assert capture_steps([0, 1, 2]) == [0, 60, 120]


def test_capture_steps_medio_segundo() -> None:
    assert capture_steps([0.5]) == [30]


def test_capture_steps_redondea_al_paso_mas_cercano() -> None:
    # 2,05 s son exactamente 123 pasos, pero 2.05 / (1/60) da 122.99999999999999 en flotante:
    # truncar daría 122.
    assert capture_steps([2.05]) == [123]
    # Un tiempo entre dos pasos va al más cercano.
    assert capture_steps([1 / 60 * 0.4]) == [0]
    assert capture_steps([1 / 60 * 0.6]) == [1]


def test_capture_steps_vacio() -> None:
    assert capture_steps([]) == []


# --- El frenado antes de la mano ---


def test_frenado_da_sus_pasos_en_el_doble_de_tiempo() -> None:
    # Con 12 pasos del mundo, frena hasta quedar quieto en 24 pasos de escena (0,4 s).
    assert slowdown_steps(0, 12) == 0
    assert slowdown_steps(23, 12) < 12
    assert slowdown_steps(24, 12) == 12


def test_frenado_no_pasa_de_sus_pasos() -> None:
    # Negativo: después del frenado, el mundo ya no avanza.
    assert slowdown_steps(1000, 12) == 12


def test_sin_frenado_no_avanza() -> None:
    # Borde: con 0 pasos, la mano sale al tiro.
    assert slowdown_steps(0, 0) == 0
    assert slowdown_steps(5, 0) == 0


@given(n=st.integers(min_value=1, max_value=120))
def test_frenado_nunca_da_mas_de_un_paso_por_escena(n: int) -> None:
    hechos = [slowdown_steps(j, n) for j in range(2 * n + 1)]
    assert all(0 <= b - a <= 1 for a, b in itertools.pairwise(hechos))


@given(n=st.integers(min_value=3, max_value=120))
def test_frenado_espacia_cada_vez_mas_sus_pasos(n: int) -> None:
    # Los pasos de escena en que avanza el mundo quedan cada vez más separados. Caen en
    # pasos enteros, así que un hueco puede quedar uno más corto que el anterior por
    # redondeo, nunca más.
    cuando = [
        j
        for j in range(1, 2 * n + 1)
        if slowdown_steps(j, n) > slowdown_steps(j - 1, n)
    ]
    assert len(cuando) == n
    huecos = [b - a for a, b in itertools.pairwise(cuando)]
    assert all(b >= a - 1 for a, b in itertools.pairwise(huecos))
    assert huecos[-1] > huecos[0]


def test_velocidad_del_frenado() -> None:
    # La derivada de lo recorrido: baja en línea recta de 1 a 0 en 2N pasos.
    assert slowdown_rate(0, 12) == 1
    assert slowdown_rate(12, 12) == pytest.approx(0.5)
    assert slowdown_rate(24, 12) == 0
    assert slowdown_rate(100, 12) == 0


def test_sin_frenado_la_velocidad_es_cero() -> None:
    # Borde: con 0 pasos, la mano sale al tiro y el mundo ya está quieto.
    assert slowdown_rate(0, 0) == 0


@given(n=st.integers(min_value=1, max_value=120))
def test_lo_recorrido_es_la_suma_de_la_velocidad(n: int) -> None:
    # Sumar la velocidad paso a paso da lo que recorre `slowdown_steps`, a menos de un
    # paso.
    recorrido = sum(slowdown_rate(j, n) for j in range(2 * n))
    assert abs(recorrido - slowdown_steps(2 * n, n)) <= 1


# --- El arranque después de la mano (#124) ---


def test_el_arranque_recorre_la_mitad_de_su_tiempo() -> None:
    # Con 30 pasos (0,5 s), la velocidad sube en línea recta de 0 a 1: el área es 15.
    assert resume_steps(0, 30) == 0
    assert resume_steps(15, 30) == 3
    assert resume_steps(30, 30) == 15


def test_velocidad_del_arranque() -> None:
    assert resume_rate(0, 30) == 0
    assert resume_rate(15, 30) == pytest.approx(0.5)
    assert resume_rate(30, 30) == 1
    # Después del arranque, el mundo va a su velocidad.
    assert resume_rate(500, 30) == 1


def test_sin_arranque_el_mundo_vuelve_de_golpe() -> None:
    # Borde: con 0 s en la configuración.
    assert resume_rate(0, 0) == 1
    assert resume_steps(1, 0) == 1


@given(total=st.integers(min_value=1, max_value=240))
def test_el_arranque_da_a_lo_mas_un_paso_por_escena(total: int) -> None:
    hechos = [resume_steps(j, total) for j in range(total + 5)]
    assert all(0 <= b - a <= 1 for a, b in itertools.pairwise(hechos))


@given(n=st.integers(min_value=1, max_value=60))
def test_el_arranque_es_el_frenado_al_reves(n: int) -> None:
    # Las dos rampas son simétricas: juntas cubren la velocidad completa.
    assert resume_rate(n, 2 * n) == pytest.approx(1 - slowdown_rate(n, n))


# --- El dibujo entre dos pasos (ADR 0038) ---


@given(
    cuadros=st.lists(st.floats(min_value=0, max_value=0.3), max_size=60),
    speed=st.floats(min_value=0.1, max_value=5),
)
def test_alpha_es_lo_que_falta_del_paso(cuadros: list[float], speed: float) -> None:
    clock = FixedStepClock()
    assert clock.alpha == 0
    for real_dt in cuadros:
        clock.advance(real_dt, speed)
        assert 0 <= clock.alpha < 1


def test_alpha_a_medio_paso() -> None:
    clock = FixedStepClock()
    clock.advance(1.5 / 60)
    assert clock.alpha == pytest.approx(0.5)


@given(
    n=st.integers(min_value=1, max_value=60), alpha=st.floats(min_value=0, max_value=1)
)
def test_frenando_lo_dibujado_nunca_retrocede(n: int, alpha: float) -> None:
    # Lo que se ve es `pasos dados − 1 + fracción`: tiene que crecer siempre, y quedar
    # quieto justo al abrirse la mano.
    antes = -1.0
    for j in range(2 * n + 1):
        dados = slowdown_steps(j, n)
        visto = dados - 1 + step_fraction(slowdown_distance(j + alpha, n), dados)
        assert visto >= antes - 1e-9
        antes = visto
    assert antes == pytest.approx(n - 1)


@given(
    total=st.integers(min_value=1, max_value=240),
    alpha=st.floats(min_value=0, max_value=1),
)
def test_arrancando_lo_dibujado_nunca_retrocede(total: int, alpha: float) -> None:
    antes = -1.0
    for j in range(total):
        dados = resume_steps(j, total)
        visto = dados - 1 + step_fraction(resume_distance(j + alpha, total), dados)
        assert visto >= antes - 1e-9
        antes = visto


def test_la_fraccion_queda_entre_0_y_1() -> None:
    # Negativo: un paso que se atrasó no dibuja más allá de donde está el mundo.
    assert step_fraction(3.4, 3) == pytest.approx(0.4)
    assert step_fraction(4.7, 3) == 1
    assert step_fraction(2.5, 3) == 0
