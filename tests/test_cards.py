"""Tests de la mano: las tarjetas, el reparto y la elección al subir de nivel (spec de
la 0.3.0, "La mano", y ADR 0029).

Los tests de `available`, `deal` y `apply` usan un catálogo propio, para no depender de
las tarjetas del balance. Los del mundo usan el balance real.
"""

import random
from dataclasses import replace

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pygame.math import Vector2

from circlebh.balance import (
    BALANCE,
    AddChange,
    AddElement,
    AdvanceTerm,
    Balance,
    BounceHit,
    BurstEnd,
    CardSpec,
    CooldownCadence,
    EnemyAnchor,
    HarmonicTerm,
    KnobChange,
    LevelUpSpec,
    MirrorCopy,
    NewWeaponChange,
    NoPrice,
    OperatorChange,
    PierceHit,
    PlayerChange,
    PushHit,
    RhythmCadence,
    RotatedSpread,
    SetChange,
    SetValue,
    SpinTerm,
    SplitHit,
    StepAim,
    WeaponSpec,
)
from circlebh.pilot import choose_at_random, pilot_intent
from circlebh.world.cards import (
    Loadout,
    Offer,
    apply,
    available,
    check_cards,
    deal,
    loadout_shape,
)
from circlebh.world.context import WeaponContext
from circlebh.world.enemy import Enemy
from circlebh.world.events import CardChosen, Shot
from circlebh.world.experience import Orb, level_cost
from circlebh.world.game import World
from circlebh.world.terms import offset_at
from circlebh.world.weapons import ProjectileWeapon

PUNTO = BALANCE.weapon
assert isinstance(PUNTO.birth.cadence, CooldownCadence)
ESPERA = PUNTO.birth.cadence.seconds
"""Los segundos entre disparos del arma del inicio."""
[_avance] = PUNTO.path
assert isinstance(_avance, AdvanceTerm)
RAPIDEZ = _avance.coefficients[1]
"""La rapidez del punto del inicio, que solo avanza derecho."""
MANO = LevelUpSpec(freeze_steps=12, hand_size=3, max_weapons=4, rerolls=1, banishes=1)
GRATIS = NoPrice(kind="none")


def perilla(
    field: str,
    op: str = "mul",
    values: tuple[float, ...] = (2.0,),
    weapons: tuple[str, ...] = (),
) -> CardSpec:
    """Una tarjeta de perilla de ejemplo."""
    change = KnobChange(kind="knob", field=field, op=op, values=values)  # type: ignore[arg-type]
    return CardSpec(
        title=field,
        symbol=field,
        family="knob",
        weapons=weapons,
        change=change,
        price=GRATIS,
    )


def del_jugador(field: str, values: tuple[float, ...] = (2.0,)) -> CardSpec:
    """Una tarjeta de ejemplo que cambia al jugador."""
    change = PlayerChange(kind="player", field=field, op="mul", values=values)  # type: ignore[arg-type]
    return CardSpec(
        title=field,
        symbol=field,
        family="player",
        weapons=(),
        change=change,
        price=GRATIS,
    )


def arma_nueva() -> CardSpec:
    """Una tarjeta de ejemplo que suma otra `fₖ`, igual a la base."""
    return CardSpec(
        title="otra",
        symbol="otra",
        family="weapon",
        weapons=(),
        change=NewWeaponChange(kind="weapon"),
        price=GRATIS,
    )


def agregar(
    *elementos: AddElement, field: str = "", values: tuple[float, ...] = (0.0,)
) -> CardSpec:
    """Una tarjeta de ejemplo que suma `elementos` a sus listas."""
    change = AddChange(
        kind="add", elements=elementos, field=field, values=values, lifetime=0.0
    )
    return CardSpec(
        title="suma",
        symbol="+",
        family="term",
        weapons=(),
        change=change,
        price=GRATIS,
    )


def poner(
    valor: SetValue, field: str = "", values: tuple[float, ...] = (0.0,)
) -> CardSpec:
    """Una tarjeta de ejemplo que pone un valor único."""
    change = SetChange(
        kind="set", value=valor, field=field, values=values, lifetime=0.0
    )
    return CardSpec(
        title="regla",
        symbol="=",
        family="rule",
        weapons=(),
        change=change,
        price=GRATIS,
    )


def operador(cual: str) -> CardSpec:
    """Una tarjeta de ejemplo de `d/dt` o `∫dt`."""
    change = OperatorChange(kind="operator", operator=cual, lifetime=0.0)  # type: ignore[arg-type]
    return CardSpec(
        title=cual,
        symbol=cual,
        family="operator",
        weapons=(),
        change=change,
        price=GRATIS,
    )


def avance(eje: str, *coeficientes: float) -> AdvanceTerm:
    return AdvanceTerm(kind="advance", axis=eje, coefficients=coeficientes)  # type: ignore[arg-type]


def equipo(*armas: str, base: WeaponSpec = PUNTO) -> Loadout:
    """Lo que tiene un jugador con las armas `armas`, todas iguales a `base`."""
    return Loadout(
        weapons=dict.fromkeys(armas, base),
        taken={arma: () for arma in armas},
        base=base,
        player=BALANCE.player,
        rerolls=1,
        banishes=1,
    )


def tomar(estado: Loadout, cartas: dict[str, CardSpec], *ofertas: Offer) -> Loadout:
    """`estado` después de elegir `ofertas`, en ese orden."""
    for oferta in ofertas:
        estado = apply(oferta, estado, cartas)
    return estado


# --- apply ---


def test_perilla_multiplica_su_campo() -> None:
    cartas = {"seguido": perilla("birth.cadence.seconds", values=(0.8,))}
    nuevo = apply(Offer("seguido", "a", 0.8), equipo("a"), cartas)
    assert nuevo.weapons["a"].birth.cadence.seconds == pytest.approx(ESPERA * 0.8)


def test_perilla_llega_a_una_lista_de_numeros() -> None:
    # Sobre `coefficients`, la perilla cambia cada número.
    cartas = {"rapido": perilla("path.advance.coefficients", values=(2.0,))}
    nuevo = apply(Offer("rapido", "a", 2.0), equipo("a"), cartas)
    assert nuevo.weapons["a"].path == (avance("along", 0.0, 2 * RAPIDEZ),)


def test_perilla_solo_cambia_su_arma() -> None:
    cartas = {"seguido": perilla("birth.cadence.seconds")}
    nuevo = apply(Offer("seguido", "a", 2.0), equipo("a", "b"), cartas)
    assert nuevo.weapons["b"] == PUNTO


def test_perilla_entera_queda_entera() -> None:
    # Borde: `lines` es un entero, y multiplicarlo no lo deja en 1.5.
    cartas = {"lineas": perilla("payload.lines", values=(1.5,))}
    nuevo = apply(Offer("lineas", "a", 1.5), equipo("a"), cartas)
    assert nuevo.weapons["a"].payload.lines == 2
    assert isinstance(nuevo.weapons["a"].payload.lines, int)


# --- El rearmado desde la base (decisión 6 de la spec del catálogo) ---

CATALOGO_DE_PRUEBA = {
    "mas": perilla("birth.cadence.seconds", op="add", values=(0.1,)),
    "por": perilla("birth.cadence.seconds", values=(0.5,)),
    "rapido": perilla("path.advance.coefficients", values=(2.0,)),
    "derivar": operador("derive"),
    "integrar": operador("integrate"),
    "curva": agregar(avance("normal", 0.0, 0.0, 40.0)),
}
OFERTAS = [
    Offer("mas", "a", 0.1),
    Offer("por", "a", 0.5),
    Offer("rapido", "a", 2.0),
    Offer("derivar", "a", 0.0),
    Offer("integrar", "a", 0.0),
    Offer("curva", "a", 0.0),
    Offer("curva", "a", 0.0),
]


@given(st.permutations(OFERTAS))
def test_cualquier_orden_da_el_mismo_spec(orden: list[Offer]) -> None:
    # ADR 0029: dos partidas con las mismas tarjetas dan la misma arma.
    en_orden = tomar(equipo("a"), CATALOGO_DE_PRUEBA, *OFERTAS)
    al_azar = tomar(equipo("a"), CATALOGO_DE_PRUEBA, *orden)
    assert al_azar.weapons == en_orden.weapons


@pytest.mark.parametrize(
    "base", [PUNTO, replace(PUNTO, path=(avance("along", 50, 300),))]
)
def test_derivar_e_integrar_se_cancelan(base: WeaponSpec) -> None:
    # Borde: los operadores se cuentan netos, así que se deshacen también con `c₀ ≠ 0`,
    # aunque `d/dt` lo pierda.
    estado = equipo("a", base=base)
    for orden in (["derivar", "integrar"], ["integrar", "derivar"]):
        ofertas = [Offer(nombre, "a", 0.0) for nombre in orden]
        assert tomar(estado, CATALOGO_DE_PRUEBA, *ofertas).weapons["a"] == base


def test_derivar_e_integrar_reales_dejan_el_arma_igual() -> None:
    # Con las tarjetas del balance: `derive` trae una duración, pero si se cancela con
    # `integrate` no queda mina, y el arma vuelve a ser la base.
    for orden in (["derive", "integrate"], ["integrate", "derive"]):
        ofertas = [Offer(nombre, "f1", 0.0) for nombre in orden]
        assert tomar(equipo("f1"), BALANCE.cards, *ofertas).weapons["f1"] == PUNTO


def test_dos_armonicos_iguales_quedan_dos() -> None:
    # Foco 1: una tarjeta tomada dos veces suma dos elementos iguales.
    onda = {"onda": agregar(HarmonicTerm("harmonic", "normal", 30.0, 8.0, 0.0))}
    nuevo = tomar(equipo("a"), onda, *[Offer("onda", "a", 0.0)] * 2)
    ondas = [t for t in nuevo.weapons["a"].path if t.kind == "harmonic"]
    assert len(ondas) == 2


def test_dos_avances_del_mismo_eje_se_suman_en_uno() -> None:
    # Dos curvas son una curva del doble: el orden canónico suma los avances por eje.
    nuevo = tomar(equipo("a"), CATALOGO_DE_PRUEBA, *[Offer("curva", "a", 0.0)] * 2)
    curvas = [t for t in nuevo.weapons["a"].path if t.axis == "normal"]
    assert curvas == [avance("normal", 0.0, 0.0, 80.0)]


def test_dos_curvas_que_se_anulan_no_se_ofrecen() -> None:
    # Negativo: con una curva de 60, la de −60 la anularía; no se ofrece ese valor.
    curva = agregar(
        avance("normal", 0.0, 0.0, 60.0), field="coefficients[2]", values=(60.0, -60.0)
    )
    cartas = {"curva": curva}
    con_curva = apply(Offer("curva", "a", 60.0), equipo("a"), cartas)
    valores = {
        oferta.value
        for semilla in range(30)
        for oferta in deal(con_curva, cartas, MANO, set(), random.Random(semilla))
    }
    assert valores == {60.0}


def test_el_rizo_parte_en_cero_con_perillas_y_operadores() -> None:
    # La constante del rizo no la escalan las perillas de avance ni los operadores, y
    # la de amplitud escala las tres partes juntas.
    for otras in (["point_speed"], ["wave_wider"], ["derive"], ["integrate"]):
        ofertas = [Offer("loop", "f1", 14.0)] + [Offer(n, "f1", 1.25) for n in otras]
        arma = tomar(equipo("f1"), BALANCE.cards, *ofertas).weapons["f1"]
        assert offset_at(arma, 0.0).y == pytest.approx(0.0, abs=1e-9), otras


def test_perilla_cambia_todos_los_de_su_kind() -> None:
    # Confirmación del ADR 0034: una perilla de un `kind` cambia todos sus elementos.
    nuevo = tomar(
        equipo("a"),
        CATALOGO_DE_PRUEBA,
        Offer("curva", "a", 0.0),
        Offer("rapido", "a", 2.0),
    )
    assert set(nuevo.weapons["a"].path) == {
        avance("along", 0.0, 2 * RAPIDEZ),
        avance("normal", 0.0, 0.0, 80.0),
    }


def test_perilla_de_un_kind_que_no_hay_no_se_ofrece() -> None:
    # Negativo: el punto no tiene reacciones al pegar.
    cartas = {"atravesar": perilla("hit.pierce.count", op="add", values=(1.0,))}
    assert available(equipo("a"), cartas, MANO, set()) == []


REACCIONES = {
    "dividir": agregar(SplitHit(kind="split", count=2, depth=1)),
    "atravesar": agregar(PierceHit(kind="pierce", count=1)),
    "empujar": agregar(PushHit(kind="push", strength=1.0)),
    "rebotar": agregar(BounceHit(kind="bounce", count=1)),
}


@given(st.permutations(list(REACCIONES)))
def test_cualquier_orden_de_hit_da_el_mismo_spec(orden: list[str]) -> None:
    # Confirmación del ADR 0034: `hit` queda en el orden fijo, tomadas como sea.
    ofertas = [Offer(nombre, "a", 0.0) for nombre in orden]
    arma = tomar(equipo("a"), REACCIONES, *ofertas).weapons["a"]
    assert [r.kind for r in arma.hit] == ["push", "pierce", "bounce", "split"]


def test_reparto_elegido_no_ofrece_otro() -> None:
    # Foco 5: lo que se excluye se elige una vez por arma.
    cartas = {
        "lenta": poner(CooldownCadence(kind="cooldown", seconds=1.0)),
        "rapida": poner(CooldownCadence(kind="cooldown", seconds=0.2)),
    }
    assert available(equipo("a"), cartas, MANO, set()) == [
        ("lenta", "a"),
        ("rapida", "a"),
    ]
    elegida = apply(Offer("lenta", "a", 0.0), equipo("a"), cartas)
    assert available(elegida, cartas, MANO, set()) == []


def test_add_reemplaza_un_coeficiente_por_semilla() -> None:
    # V7 y V9: la semilla sortea solo `c₂`, con `field = "coefficients[2]"`.
    curva = agregar(
        avance("normal", 0.0, 0.0, 60.0), field="coefficients[2]", values=(60.0, -60.0)
    )
    nuevo = apply(Offer("curva", "a", -60.0), equipo("a"), {"curva": curva})
    assert avance("normal", 0.0, 0.0, -60.0) in nuevo.weapons["a"].path


def test_rechaza_un_indice_fuera_de_los_coeficientes() -> None:
    # Negativo: `coefficients[5]` no existe en una plantilla de tres.
    mala = agregar(
        avance("normal", 0.0, 0.0, 60.0), field="coefficients[5]", values=(1.0,)
    )
    with pytest.raises(ValueError, match=r"cards\.mala\.change\.field"):
        check_cards(replace(BALANCE, cards={"mala": mala}))


def test_set_reemplaza_su_numero_por_semilla() -> None:
    cartas = {"cada": poner(CooldownCadence(kind="cooldown", seconds=1.0), "seconds")}
    nuevo = apply(Offer("cada", "a", 0.3), equipo("a"), cartas)
    assert nuevo.weapons["a"].birth.cadence == CooldownCadence("cooldown", 0.3)


def test_alargar_el_rastro_pide_tener_rastro() -> None:
    # Lo encontró el banco de tarjetas del #113: cambiaba un número que nadie usa.
    cartas = {
        "cada": perilla("trail.gap", op="set", values=(0.1,)),
        "largo": perilla("trail.lifetime", values=(1.25,)),
    }
    sin_rastro = equipo("a")
    assert available(sin_rastro, cartas, MANO, set()) == [("cada", "a")]
    con_rastro = apply(Offer("cada", "a", 0.1), sin_rastro, cartas)
    assert available(con_rastro, cartas, MANO, set()) == [("largo", "a")]


SIN_APUNTAR = {"paso": poner(StepAim(kind="step", angle=2.4))}


def test_dejar_de_apuntar_se_ofrece_si_otra_arma_apunta() -> None:
    estado = equipo("a", "b")
    assert available(estado, SIN_APUNTAR, MANO, set()) == [("paso", "a"), ("paso", "b")]


def test_dejar_de_apuntar_no_se_ofrece_con_una_sola_arma() -> None:
    # Negativo: lo encontró el piloto en el #113. Con la única arma girando sin mirar a
    # nadie, el primer drop no terminaba nunca.
    assert available(equipo("a"), SIN_APUNTAR, MANO, set()) == []


def test_dejar_de_apuntar_siempre_deja_un_arma_que_apunta() -> None:
    # Borde: con dos armas, la segunda ya no se puede cambiar.
    estado = apply(Offer("paso", "a", 0.0), equipo("a", "b"), SIN_APUNTAR)
    assert available(estado, SIN_APUNTAR, MANO, set()) == []


def test_perilla_set_se_elige_una_vez() -> None:
    # Borde: dos perillas `set` sobre el mismo número dependerían del orden.
    cartas = {"rastro": perilla("trail.gap", op="set", values=(0.1, 0.2))}
    elegida = apply(Offer("rastro", "a", 0.1), equipo("a"), cartas)
    assert elegida.weapons["a"].trail.gap == 0.1
    assert available(elegida, cartas, MANO, set()) == []


def test_reflejo_sin_normal_no_se_ofrece() -> None:
    # Negativo (N5): sin nada que se desvíe por la normal, la copia coincide.
    cartas = {"reflejo": agregar(MirrorCopy(kind="mirror"))}
    assert available(equipo("a"), cartas, MANO, set()) == []


def test_reflejo_con_curva_se_ofrece() -> None:
    curva = replace(PUNTO, path=(*PUNTO.path, avance("normal", 0.0, 0.0, 40.0)))
    cartas = {"reflejo": agregar(MirrorCopy(kind="mirror"))}
    assert available(equipo("a", base=curva), cartas, MANO, set()) == [("reflejo", "a")]


def test_derivar_pone_duracion() -> None:
    # Foco 4: la mina no llega al alcance, así que `d/dt` deja una duración si no
    # había, y no cambia la que ya había.
    cartas = {
        "derivar": replace(
            operador("derive"), change=OperatorChange("operator", "derive", 3.0)
        )
    }
    mina = apply(Offer("derivar", "a", 0.0), equipo("a"), cartas)
    assert mina.weapons["a"].lifetime == 3.0
    con_duracion = equipo("a", base=replace(PUNTO, lifetime=2.0))
    assert (
        apply(Offer("derivar", "a", 0.0), con_duracion, cartas).weapons["a"].lifetime
        == 2.0
    )


def test_operador_sin_avance_no_se_ofrece() -> None:
    # Negativo: sin avance, derivar e integrar no cambian nada.
    quieto = replace(PUNTO, path=(avance("along"),), lifetime=1.0)
    cartas = {"derivar": operador("derive"), "integrar": operador("integrate")}
    assert available(equipo("a", base=quieto), cartas, MANO, set()) == []


def test_tarjeta_del_jugador_cambia_su_spec() -> None:
    cartas = {"chico": del_jugador("radius", (0.9,))}
    nuevo = apply(Offer("chico", "", 0.9), equipo("a"), cartas)
    assert nuevo.player.radius == pytest.approx(BALANCE.player.radius * 0.9)
    assert nuevo.weapons == equipo("a").weapons


def test_tarjeta_de_rerolls_suma_usos() -> None:
    cartas = {"otra": del_jugador("rerolls", (2.0,))}
    nuevo = apply(Offer("otra", "", 2.0), equipo("a"), cartas)
    assert nuevo.rerolls == 2
    assert nuevo.player == BALANCE.player


def test_arma_nueva_suma_otra_funcion_igual_a_la_base() -> None:
    # ADR 0033: `f₂` parte igual al punto del inicio, aunque `f₁` ya esté mejorada.
    cartas = {"otra": arma_nueva(), "seguido": perilla("birth.cadence.seconds")}
    estado = apply(Offer("seguido", "f1", 2.0), equipo("f1"), cartas)
    nuevo = apply(Offer("otra", "f2", 0.0), estado, cartas)
    assert nuevo.weapons == {"f1": estado.weapons["f1"], "f2": PUNTO}
    assert nuevo.taken["f2"] == ()


# --- available ---


def test_tarjeta_sin_armas_sirve_para_todas() -> None:
    cartas = {"seguido": perilla("birth.cadence.seconds")}
    pares = available(equipo("a", "b"), cartas, MANO, set())
    assert pares == [("seguido", "a"), ("seguido", "b")]


def test_tarjeta_de_otra_arma_no_se_ofrece() -> None:
    # Negativo: la tarjeta es del arma "c", y no la tienes.
    cartas = {"seguido": perilla("birth.cadence.seconds", weapons=("c",))}
    assert available(equipo("a"), cartas, MANO, set()) == []


def test_tarjeta_sin_efecto_no_se_ofrece() -> None:
    # Negativo: multiplicar un avance sin coeficientes no cambia nada.
    quieto = replace(PUNTO, path=(avance("along"),), lifetime=1.0)
    cartas = {"rapido": perilla("path.advance.coefficients")}
    assert available(equipo("a", base=quieto), cartas, MANO, set()) == []


def test_tarjeta_del_jugador_va_sin_arma() -> None:
    cartas = {"rapido": del_jugador("speed")}
    assert available(equipo("a", "b"), cartas, MANO, set()) == [("rapido", "")]


def test_ofrece_arma_nueva_con_menos_de_cuatro() -> None:
    # La tarjeta va a la `fₖ` que sigue.
    cartas = {"otra": arma_nueva()}
    estado = equipo("f1", "f2", "f3")
    assert available(estado, cartas, MANO, set()) == [("otra", "f4")]


def test_sin_armas_la_nueva_es_f1() -> None:
    # Borde: un jugador sin armas suma la primera.
    cartas = {"otra": arma_nueva()}
    assert available(equipo(), cartas, MANO, set()) == [("otra", "f1")]


def test_no_ofrece_arma_nueva_con_cuatro() -> None:
    # Negativo: con `max_weapons` armas, no cabe otra.
    cartas = {"otra": arma_nueva()}
    estado = equipo("f1", "f2", "f3", "f4")
    assert available(estado, cartas, MANO, set()) == []


def test_tarjeta_desterrada_no_se_ofrece() -> None:
    cartas = {
        "seguido": perilla("birth.cadence.seconds"),
        "rapido": del_jugador("speed"),
    }
    pares = available(equipo("a"), cartas, MANO, {"seguido"})
    assert pares == [("rapido", "")]


# --- deal ---

CINCO = {f"c{i}": perilla("birth.cadence.seconds", values=(0.5, 0.8)) for i in range(5)}
"""Cinco tarjetas con efecto sobre cualquier arma, sin cambiar la forma."""


@given(seed=st.integers(min_value=0, max_value=10**6))
def test_mano_trae_tres_distintas(seed: int) -> None:
    mano = deal(equipo("a"), CINCO, MANO, set(), random.Random(seed))
    assert len(mano) == 3
    assert len({oferta.card for oferta in mano}) == 3


@given(seed=st.integers(min_value=0, max_value=10**6))
def test_valor_sale_de_su_lista(seed: int) -> None:
    mano = deal(equipo("a"), CINCO, MANO, set(), random.Random(seed))
    assert all(oferta.value in (0.5, 0.8) for oferta in mano)


@given(seed=st.integers(min_value=0, max_value=10**6))
def test_misma_semilla_misma_mano(seed: int) -> None:
    una = deal(equipo("a"), CINCO, MANO, set(), random.Random(seed))
    otra = deal(equipo("a"), CINCO, MANO, set(), random.Random(seed))
    assert una == otra


@given(seed=st.integers(min_value=0, max_value=10**6))
def test_mano_favorece_las_formas(seed: int) -> None:
    # Con una sola tarjeta de forma entre seis, siempre sale. Es de forma porque cambia
    # la clase de forma: suma un giro.
    cartas = CINCO | {"forma": agregar(SpinTerm(kind="spin", omega=2.0))}
    mano = deal(equipo("a"), cartas, MANO, set(), random.Random(seed))
    assert "forma" in {oferta.card for oferta in mano}


# --- La clase de forma (#106) ---


def cambia_la_forma(nombre: str, valor: float = 0.0, arma: str = "f1") -> bool:
    """Si la tarjeta `nombre` del balance cambia la clase de forma del punto."""
    antes = equipo("f1")
    despues = apply(Offer(nombre, arma, valor), antes, BALANCE.cards)
    return loadout_shape(despues) != loadout_shape(antes)


@pytest.mark.parametrize(
    ("nombre", "valor", "de_forma"),
    [
        ("wave_normal", 8.0, True),
        ("spin", 2.0, True),
        ("spread_rotated", 3.0, True),
        ("aim_step", 2.399963229728653, True),
        ("pierce", 1.0, True),
        ("end_burst", 3.0, True),
        ("trail", 0.15, True),
        ("point_speed", 1.25, False),
        ("point_cooldown", 0.8, False),
        ("reach_longer", 1.25, False),
        ("grow", 6.0, False),
    ],
)
def test_es_de_forma_si_cambia_la_clase(
    nombre: str, valor: float, de_forma: bool
) -> None:
    assert cambia_la_forma(nombre, valor) is de_forma


def test_perilla_de_amplitud_no_es_de_forma() -> None:
    # Negativo: la amplitud solo escala la onda.
    onda = apply(Offer("wave_normal", "f1", 8.0), equipo("f1"), BALANCE.cards)
    mas_ancha = apply(Offer("wave_wider", "f1", 1.25), onda, BALANCE.cards)
    assert loadout_shape(mas_ancha) == loadout_shape(onda)


def test_arma_nueva_es_de_forma() -> None:
    # Borde: no cambia ningún arma, pero cambia lo que tienes.
    assert cambia_la_forma("new_weapon", 0.0, arma="f2")


@given(seed=st.integers(min_value=0, max_value=10**6))
def test_misma_semilla_mismos_valores_de_tarjeta(seed: int) -> None:
    # #106: con el balance real, la misma semilla da las mismas tarjetas y valores.
    una = deal(equipo("f1"), BALANCE.cards, MANO, set(), random.Random(seed))
    otra = deal(equipo("f1"), BALANCE.cards, MANO, set(), random.Random(seed))
    assert una == otra


@given(seed=st.integers(min_value=0, max_value=10**6))
def test_mano_trae_una_de_forma_si_hay(seed: int) -> None:
    estado = equipo("f1")
    mano = deal(estado, BALANCE.cards, MANO, set(), random.Random(seed))
    assert any(
        loadout_shape(apply(oferta, estado, BALANCE.cards)) != loadout_shape(estado)
        for oferta in mano
    )


def test_mano_sin_tarjetas_de_forma_no_falla() -> None:
    # Borde: solo perillas que escalan; la mano sale igual, sin una de forma.
    cartas = {"seguido": perilla("birth.cadence.seconds"), "lejos": perilla("reach")}
    mano = deal(equipo("a"), cartas, MANO, set(), random.Random(1))
    assert {oferta.card for oferta in mano} == {"seguido", "lejos"}


def test_mano_corta_trae_las_que_hay() -> None:
    # Borde: dos tarjetas con efecto, y la mano es de tres.
    cartas = {"c0": CINCO["c0"], "c1": CINCO["c1"]}
    mano = deal(equipo("a"), cartas, MANO, set(), random.Random(1))
    assert sorted(oferta.card for oferta in mano) == ["c0", "c1"]


def test_sin_tarjetas_la_mano_queda_vacia() -> None:
    assert deal(equipo("a"), {}, MANO, set(), random.Random(1)) == ()


# --- check_cards ---


def test_rechaza_perilla_de_un_campo_que_no_existe() -> None:
    balance = replace(BALANCE, cards={"mala": perilla("path.advance.speed")})
    with pytest.raises(ValueError, match=r"cards\.mala\.change\.field"):
        check_cards(balance)


def test_rechaza_perilla_de_un_campo_que_no_es_numero() -> None:
    balance = replace(BALANCE, cards={"mala": perilla("anchor")})
    with pytest.raises(ValueError, match=r"cards\.mala\.change\.field"):
        check_cards(balance)


@pytest.mark.parametrize("arma", ["f5", "f0", "point"])
def test_rechaza_tarjeta_de_un_arma_que_no_puede_haber(arma: str) -> None:
    # Negativo: con `max_weapons = 4`, las armas son `f1` a `f4`.
    balance = replace(
        BALANCE, cards={"mala": perilla("birth.cadence.seconds", weapons=(arma,))}
    )
    with pytest.raises(ValueError, match=r"cards\.mala\.weapons"):
        check_cards(balance)


def test_acepta_tarjeta_de_la_ultima_arma() -> None:
    # Borde: `f4` existe con `max_weapons = 4`.
    check_cards(
        replace(
            BALANCE, cards={"buena": perilla("birth.cadence.seconds", weapons=("f4",))}
        )
    )


def test_rechaza_tarjeta_sin_valores() -> None:
    balance = replace(
        BALANCE, cards={"mala": perilla("birth.cadence.seconds", values=())}
    )
    with pytest.raises(ValueError, match=r"cards\.mala\.change\.values"):
        check_cards(balance)


def test_add_de_un_kind_que_ya_esta_no_se_ofrece() -> None:
    # Negativo: un segundo giro sería un `Ω` mayor, y eso lo hace su perilla.
    girar = agregar(SpinTerm(kind="spin", omega=2.0))
    cartas = {"girar": girar}
    elegida = apply(Offer("girar", "a", 0.0), equipo("a"), cartas)
    assert available(equipo("a"), cartas, MANO, set()) == [("girar", "a")]
    assert available(elegida, cartas, MANO, set()) == []


def test_avance_y_armonico_se_suman() -> None:
    # Borde: dos armónicos o dos avances sí se suman.
    cartas = {"onda": agregar(HarmonicTerm("harmonic", "normal", 30.0, 8.0, 0.0))}
    elegida = apply(Offer("onda", "a", 0.0), equipo("a"), cartas)
    assert available(elegida, cartas, MANO, set()) == [("onda", "a")]


@pytest.mark.parametrize(
    "plantilla",
    [
        SplitHit(kind="split", count=0, depth=1),
        BurstEnd(kind="burst", count=0),
        RotatedSpread(kind="rotated", count=0),
        RhythmCadence(kind="rhythm", hits=0),
    ],
)
def test_rechaza_una_plantilla_con_cuenta_cero(plantilla: object) -> None:
    # Negativo: una división, un estallido o un reparto de 0 no se puede armar.
    mala = (
        agregar(plantilla)  # type: ignore[arg-type]
        if isinstance(plantilla, SplitHit)
        else poner(plantilla)  # type: ignore[arg-type]
    )
    with pytest.raises(ValueError, match=r"cards\.mala\.change"):
        check_cards(replace(BALANCE, cards={"mala": mala}))


def test_rechaza_set_del_ancla_en_el_enemigo() -> None:
    # Negativo: el ancla en el enemigo solo la pone `orbit` al pegar (P8).
    mala = poner(EnemyAnchor(kind="enemy"))
    with pytest.raises(ValueError, match=r"cards\.mala\.change\.value"):
        check_cards(replace(BALANCE, cards={"mala": mala}))


def test_las_tarjetas_del_balance_pasan_el_chequeo() -> None:
    check_cards(BALANCE)


# --- La mano en el mundo ---

SIN_APARICIONES = replace(
    BALANCE,
    director=replace(
        BALANCE.director,
        sections=(replace(BALANCE.director.sections[0], deck=()),),
    ),
)
"""El balance real con un director que no compra: los tests ponen a mano lo que haga
falta."""
FRENADO = BALANCE.level_up.freeze_steps


def mundo_que_sube(
    niveles: int = 1, balance: Balance = SIN_APARICIONES, **kwargs: bool
) -> World:
    """Un mundo con un punto encima del jugador que alcanza justo para `niveles`
    niveles: los sube en el primer `update`."""
    world = World(balance, random.Random(1), **kwargs)
    valor = sum(level_cost(n, balance.experience) for n in range(1, niveles + 1))
    world.orbs = [Orb(Vector2(), valor)]
    return world


def avanzar(world: World, pasos: int) -> None:
    for _ in range(pasos):
        world.update(Vector2())


def con_mano(niveles: int = 1, **kwargs: bool) -> World:
    """Un mundo con la mano abierta."""
    world = mundo_que_sube(niveles, **kwargs)
    avanzar(world, 1 + FRENADO)
    assert world.hand
    return world


def test_mano_despues_del_frenado() -> None:
    world = mundo_que_sube()
    world.update(Vector2())
    assert world.pending_levels == 1
    for _ in range(FRENADO - 1):
        world.update(Vector2())
        assert world.hand == ()
        assert world.freezing > 0
    world.update(Vector2())
    assert len(world.hand) == 3
    assert world.freezing == 0


def test_con_la_mano_el_mundo_no_avanza() -> None:
    world = con_mano()
    pasos = world.steps
    avanzar(world, 30)
    assert world.steps == pasos
    world.choose(0)
    world.update(Vector2())
    assert world.steps == pasos + 1
    assert world.hand == ()
    assert world.pending_levels == 0


def test_elegir_cambia_el_arma() -> None:
    world = con_mano()
    # La mano se fija para no depender del sorteo.
    world.hand = (Offer("point_cooldown", "f1", 0.8),)
    world.choose(0)
    [arma] = world.weapons
    assert arma.spec.birth.cadence.seconds == pytest.approx(ESPERA * 0.8)


def test_tomar_sin_mano_cambia_el_arma_y_no_toca_los_niveles() -> None:
    # Los escenarios parten con tarjetas puestas, sin pasar por la mano.
    world = World(SIN_APARICIONES, random.Random(1), lethal=False)
    world.take(Offer("spread_rotated", "f1", 3.0))
    [arma] = world.weapons
    assert arma.spec.birth.spread == RotatedSpread(kind="rotated", count=3)
    assert world.pending_levels == 0
    assert world.hand == ()


def test_elegir_arma_nueva_suma_f2() -> None:
    # La tarjeta de arma nueva del balance suma otro punto, que apunta al segundo.
    world = con_mano()
    world.hand = (Offer("new_weapon", "f2", 0.0),)
    world.choose(0)
    assert list(world.arsenal) == ["f1", "f2"]
    nueva = world.arsenal["f2"]
    assert (nueva.spec, nueva.rank) == (BALANCE.weapon, 1)


def test_mejorar_f2_no_cambia_f1() -> None:
    # Negativo: cada arma se mejora por su lado. Dos niveles: dos manos seguidas.
    world = con_mano(niveles=2)
    world.hand = (Offer("new_weapon", "f2", 0.0),)
    world.choose(0)
    world.hand = (Offer("point_cooldown", "f2", 0.8),)
    world.choose(0)
    assert world.arsenal["f1"].spec == BALANCE.weapon
    segunda = world.arsenal["f2"].spec
    assert segunda.birth.cadence.seconds == pytest.approx(ESPERA * 0.8)


def test_elegir_emite_card_chosen_en_el_paso_siguiente() -> None:
    world = con_mano()
    oferta = world.hand[0]
    world.choose(0)
    world.update(Vector2())
    assert CardChosen(oferta) in world.events


def test_elegir_cambia_al_jugador() -> None:
    world = con_mano()
    world.hand = (Offer("player_speed", "", 2.0),)
    world.choose(0)
    world.update(Vector2(1, 0))
    assert world.player.position.x == pytest.approx(BALANCE.player.speed * 2 / 60)


def test_la_carga_elegida_atrae_la_experiencia() -> None:
    # El mundo lee la carga del jugador de su spec de ahora, no la del balance.
    def pasos_hasta_juntar(world: World) -> int:
        world.orbs = [Orb(Vector2(300, 0), 1.0)]
        for paso in range(1, 2000):
            world.update(Vector2())
            if not world.orbs:
                return paso
        raise AssertionError("no llegó")

    normal = con_mano(armed=False)
    normal.hand = (Offer("player_speed", "", 1.5),)
    normal.choose(0)
    cargado = con_mano(armed=False)
    cargado.hand = (Offer("player_charge", "", 4.0),)
    cargado.choose(0)
    assert pasos_hasta_juntar(cargado) < pasos_hasta_juntar(normal)


def test_dos_niveles_dos_manos_seguidas() -> None:
    # Borde: al elegir la primera, la segunda sale sin otro frenado.
    world = con_mano(niveles=2)
    pasos = world.steps
    world.choose(0)
    assert len(world.hand) == 3
    assert world.pending_levels == 1
    world.choose(0)
    assert world.hand == ()
    world.update(Vector2())
    assert world.steps == pasos + 1


def test_morir_al_frenar_no_muestra_la_mano() -> None:
    # Foco 1: si algo te toca en el frenado, mueres como siempre.
    world = mundo_que_sube(armed=False)
    world.update(Vector2())
    hexagono = replace(BALANCE.enemies["hexagon"], speed=0.0, patterns=(), actions=())
    world.enemies.append(Enemy(hexagono, Vector2(30, 0)))
    avanzar(world, FRENADO + 5)
    assert world.game_over
    assert world.hand == ()


def test_sin_tarjetas_no_se_detiene() -> None:
    # Borde: sin ninguna tarjeta con efecto, el nivel sube y el mundo sigue.
    balance = replace(SIN_APARICIONES, cards={})
    world = mundo_que_sube(balance=balance)
    avanzar(world, 1 + FRENADO + 10)
    assert world.steps == 1 + FRENADO + 10
    assert world.hand == ()
    assert world.pending_levels == 0


def test_mano_corta_en_el_mundo() -> None:
    # Borde: sin armas, y con todo lo demás sacado de la partida, quedan solo dos
    # tarjetas del jugador, y la mano sale de a dos.
    world = mundo_que_sube(armed=False)
    quedan = {"player_speed", "player_radius"}
    world.banished |= set(BALANCE.cards) - quedan
    avanzar(world, 1 + FRENADO)
    assert {o.card for o in world.hand} == quedan


def test_elegir_sin_mano_falla() -> None:
    # Negativo: no hay nada que elegir.
    world = mundo_que_sube()
    with pytest.raises(IndexError):
        world.choose(0)


def test_elegir_fuera_de_la_mano_falla() -> None:
    world = con_mano()
    with pytest.raises(IndexError):
        world.choose(3)


def test_reroll_cambia_la_mano_y_gasta_un_uso() -> None:
    world = con_mano()
    estado = world.rng.getstate()
    world.reroll()
    assert world.rerolls == BALANCE.level_up.rerolls - 1
    assert len(world.hand) == 3
    assert world.rng.getstate() != estado


def test_banish_saca_la_tarjeta_de_las_manos_siguientes() -> None:
    world = con_mano(niveles=2)
    desterrada = world.hand[0].card
    world.banish(0)
    assert world.banishes == BALANCE.level_up.banishes - 1
    assert desterrada not in {o.card for o in world.hand}
    assert len(world.hand) == 2
    world.choose(0)
    assert desterrada not in {o.card for o in world.hand}


def test_banish_de_la_ultima_tarjeta_cierra_la_mano() -> None:
    # Borde: si la mano queda vacía, el nivel se pierde y el mundo sigue.
    world = con_mano()
    world.hand = world.hand[:1]
    world.banish(0)
    assert world.hand == ()
    assert world.pending_levels == 0


def test_reroll_y_banish_sin_usos_no_hacen_nada() -> None:
    # Negativo.
    world = con_mano()
    world.rerolls = 0
    world.banishes = 0
    mano, estado = world.hand, world.rng.getstate()
    world.reroll()
    world.banish(0)
    assert world.hand == mano
    assert world.rng.getstate() == estado
    assert world.rerolls == 0
    assert world.banishes == 0


def test_reroll_y_banish_sin_mano_no_hacen_nada() -> None:
    world = mundo_que_sube()
    world.reroll()
    world.banish(0)
    assert world.rerolls == BALANCE.level_up.rerolls
    assert world.banishes == BALANCE.level_up.banishes


def test_cooldown_no_baja_de_un_paso() -> None:
    # Foco 4: un cooldown menor que un paso dispara una vez por paso, nunca más.
    hexagono = replace(BALANCE.enemies["hexagon"], speed=0.0, patterns=(), actions=())
    cada_milesima = CooldownCadence(kind="cooldown", seconds=0.001)
    arma = ProjectileWeapon(
        replace(PUNTO, birth=replace(PUNTO.birth, cadence=cada_milesima)), 0
    )
    contexto = WeaponContext(
        player_position=Vector2(),
        player_velocity=Vector2(),
        player_radius=BALANCE.player.radius,
        player_speed=BALANCE.player.speed,
        enemies=[Enemy(hexagono, Vector2(10_000, 0))],
        steps=0,
        bar_seconds=2.0,
        charges=BALANCE.charges,
    )
    disparos = [
        sum(isinstance(e, Shot) for e in arma.update(contexto)) for _ in range(30)
    ]
    assert disparos == [1] * 30


def jugar(seed: int, pasos: int) -> list[tuple[object, ...]]:
    """Una partida con el piloto, eligiendo siempre la tarjeta `nivel % largo`. Devuelve
    un resumen de cada paso: lo que pasó, dónde está todo y la mano."""
    balance = replace(BALANCE, experience=replace(BALANCE.experience, base=1.0))
    world = World(balance, random.Random(seed), lethal=False)
    resumen: list[tuple[object, ...]] = []
    for _ in range(pasos):
        if world.hand:
            world.choose(world.level % len(world.hand))
        world.update(pilot_intent(world.steps))
        resumen.append(
            (
                world.steps,
                tuple(type(e).__name__ for e in world.events),
                tuple(world.player.position),
                tuple(tuple(e.position) for e in world.enemies),
                world.hand,
            )
        )
    return resumen


def test_misma_semilla_mismas_elecciones_misma_partida() -> None:
    una, otra = jugar(3, 3000), jugar(3, 3000)
    assert any("CardChosen" in paso[1] for paso in una)
    assert una == otra


# --- La elección al azar de la demo ---


def test_eleccion_al_azar_no_usa_la_random_del_mundo() -> None:
    world = con_mano()
    estado = world.rng.getstate()
    choose_at_random(world, random.Random(7))
    assert world.hand == ()
    assert world.rng.getstate() == estado


def test_eleccion_al_azar_sin_mano_no_hace_nada() -> None:
    world = mundo_que_sube()
    azar = random.Random(7)
    estado = azar.getstate()
    choose_at_random(world, azar)
    assert azar.getstate() == estado
