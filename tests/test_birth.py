"""Tests de Nace: hacia dónde, cuándo, desde dónde y cuántos puntos suelta un disparo
(spec del catálogo de mejoras, "Nace")."""

import math
from dataclasses import replace

import pytest
from pygame.math import Vector2

from circlebh.balance import (
    BALANCE,
    CentroidAim,
    CooldownCadence,
    FanSpread,
    FollowAnchor,
    LastHitOrigin,
    MirrorCopy,
    MotionCadence,
    ParallelCopy,
    PlayerOrigin,
    RhythmCadence,
    RotatedSpread,
    SectorsSpread,
    StepAim,
    WeaponSpec,
)
from circlebh.world.birth import (
    BirthMemory,
    aim_unit,
    copy_variants,
    fires_now,
    points_per_shot,
    shot_origin,
    spread_directions,
)
from circlebh.world.context import WeaponContext
from circlebh.world.enemy import Enemy

POINT = BALANCE.weapon
HEXAGONO = BALANCE.enemies["hexagon"]
AUREO = math.pi * (3 - math.sqrt(5))


def enemigo(x: float, y: float) -> Enemy:
    return Enemy(HEXAGONO, Vector2(x, y))


def con_aim(aim: object) -> WeaponSpec:
    return replace(POINT, birth=replace(POINT.birth, aim=aim))


def angulo(u: Vector2) -> float:
    return math.atan2(u.y, u.x)


def disparos(spec: WeaponSpec, cuantos: int, enemigos: list[Enemy]) -> list[float]:
    """Los ángulos de `cuantos` disparos seguidos, recordando el último en `memory`."""
    memoria = BirthMemory()
    angulos = []
    for _ in range(cuantos):
        u = aim_unit(spec, Vector2(), enemigos, 0, memoria)
        assert u is not None
        memoria.last_angle = angulo(u)
        angulos.append(angulo(u))
    return angulos


# --- El paso angular (N6) ---


def test_paso_aureo_no_repite_angulo() -> None:
    angulos = disparos(con_aim(StepAim(kind="step", angle=AUREO)), 100, [])
    for i, a in enumerate(angulos):
        for b in angulos[:i]:
            assert abs(math.remainder(a - b, math.tau)) > 1e-3


def test_paso_racional_tiene_q_direcciones() -> None:
    # Borde: con `ψ = 2π/4` solo hay 4 direcciones, que se repiten.
    angulos = disparos(con_aim(StepAim(kind="step", angle=math.tau / 4)), 12, [])
    distintos = {round(math.remainder(a, math.tau), 9) for a in angulos}
    assert len(distintos) == 4


def test_paso_dispara_sin_enemigos() -> None:
    # Sin enemigos y sin disparo anterior, el primero sale a `+x`.
    u = aim_unit(
        con_aim(StepAim(kind="step", angle=AUREO)), Vector2(), [], 0, BirthMemory()
    )
    assert u == Vector2(1, 0)


def test_paso_parte_hacia_su_enemigo() -> None:
    u = aim_unit(
        con_aim(StepAim(kind="step", angle=AUREO)),
        Vector2(),
        [enemigo(0, 300)],
        0,
        BirthMemory(),
    )
    assert u is not None
    assert angulo(u) == math.pi / 2


# --- La cadencia (N11 y N12) ---


def contexto(pasos: int = 0, velocidad: Vector2 | None = None) -> WeaponContext:
    """Un paso del mundo con compases de 2 s: 7,5 pasos por semicorchea."""
    return WeaponContext(
        player_position=Vector2(),
        player_velocity=velocidad or Vector2(),
        player_radius=12.0,
        player_speed=240.0,
        enemies=[],
        steps=pasos,
        bar_seconds=2.0,
        charges=BALANCE.charges,
    )


def disparos_en_un_compas(cadencia: object) -> int:
    return sum(fires_now(cadencia, contexto(paso), 1) for paso in range(120))  # type: ignore[arg-type]


def test_ritmo_da_hits_por_compas() -> None:
    assert disparos_en_un_compas(RhythmCadence(kind="rhythm", hits=5)) == 5


def test_ritmo_16_dispara_cada_semicorchea() -> None:
    # Borde: una vez por semicorchea, en su primer paso.
    assert disparos_en_un_compas(RhythmCadence(kind="rhythm", hits=16)) == 16


def test_ritmo_sigue_el_patron_de_euclides() -> None:
    golpes = [
        paso
        for paso in range(120)
        if fires_now(RhythmCadence(kind="rhythm", hits=4), contexto(paso), 1)
    ]
    # E(4, 16) golpea en las semicorcheas 0, 4, 8 y 12: cada 30 pasos.
    assert golpes == [0, 30, 60, 90]


def test_movimiento_acorta_el_cooldown() -> None:
    # Con `c = −0,5` a toda velocidad, el cooldown es la mitad: 0,3 s = 18 pasos.
    cadencia = MotionCadence(kind="motion", seconds=0.6, rate=-0.5)
    corriendo = contexto(velocidad=Vector2(240, 0))
    assert not fires_now(cadencia, corriendo, 17)
    assert fires_now(cadencia, corriendo, 18)


def test_quieto_es_seconds() -> None:
    # Borde: quieto, el cooldown es `seconds`, con cualquier `c`.
    cadencia = MotionCadence(kind="motion", seconds=0.6, rate=-0.5)
    assert not fires_now(cadencia, contexto(), 35)
    assert fires_now(cadencia, contexto(), 36)


@pytest.mark.parametrize(
    "cadencia",
    [
        CooldownCadence(kind="cooldown", seconds=0.001),
        MotionCadence(kind="motion", seconds=0.6, rate=-1.0),
        RhythmCadence(kind="rhythm", hits=16),
    ],
)
def test_ninguna_cadencia_dispara_dos_veces_en_un_paso(cadencia: object) -> None:
    # Negativo (foco 4): en el paso en que disparó, ninguna vuelve a disparar.
    corriendo = contexto(velocidad=Vector2(240, 0))
    assert not fires_now(cadencia, corriendo, 0)  # type: ignore[arg-type]


def test_follow_apunta_con_velocidad_relativa() -> None:
    # V6: si el enemigo va a tu misma velocidad, en tu marco está quieto: se le apunta
    # derecho.
    sigue = replace(POINT, anchor=FollowAnchor(kind="follow"))
    objetivo = enemigo(0, 300)
    objetivo.velocity = Vector2(200, 0)
    u = aim_unit(
        sigue, Vector2(), [objetivo], 0, BirthMemory(), frame_velocity=Vector2(200, 0)
    )
    assert u is not None
    assert angulo(u) == pytest.approx(math.pi / 2)


# --- El centro de masa (N9) ---

CENTROIDE = con_aim(CentroidAim(kind="centroid", radius=300.0))


def test_centroide_apunta_al_medio_del_grupo() -> None:
    grupo = [enemigo(200, 50), enemigo(200, -50), enemigo(250, 0)]
    u = aim_unit(CENTROIDE, Vector2(), grupo, 0, BirthMemory())
    assert u is not None
    centro = Vector2(650 / 3, 0)
    assert abs(angulo(u) - angulo(centro)) < 1e-9


def test_centroide_rodeado_parejo_no_dispara() -> None:
    # Borde: el centro de masa cae en el jugador, y no hay hacia dónde.
    cruz = [enemigo(100, 0), enemigo(-100, 0), enemigo(0, 100), enemigo(0, -100)]
    assert aim_unit(CENTROIDE, Vector2(), cruz, 0, BirthMemory()) is None


def test_centroide_fuera_de_rho_no_cuenta() -> None:
    # Negativo: el de lejos no tira el centro hacia él, y sin nadie cerca no dispara.
    grupo = [enemigo(100, 0), enemigo(0, 1000)]
    u = aim_unit(CENTROIDE, Vector2(), grupo, 0, BirthMemory())
    assert u == Vector2(1, 0)
    assert aim_unit(CENTROIDE, Vector2(), [enemigo(0, 1000)], 0, BirthMemory()) is None


# --- El origen en el último golpe (N13) ---

ULTIMO_GOLPE = LastHitOrigin(kind="last_hit", window=1.0)


def test_ultimo_golpe_es_el_origen() -> None:
    memoria = BirthMemory(last_hit=(Vector2(300, 40), 100))
    assert shot_origin(ULTIMO_GOLPE, Vector2(), memoria, 159) == Vector2(300, 40)


def test_pasada_la_ventana_vuelve_al_jugador() -> None:
    # Borde: a 1 s justo (60 pasos), el golpe ya no cuenta.
    memoria = BirthMemory(last_hit=(Vector2(300, 40), 100))
    assert shot_origin(ULTIMO_GOLPE, Vector2(5, 5), memoria, 160) == Vector2(5, 5)


def test_sin_golpes_nace_en_el_jugador() -> None:
    # Negativo: sin golpe previo, y con el origen de siempre, nace en el jugador.
    assert shot_origin(ULTIMO_GOLPE, Vector2(5, 5), BirthMemory(), 10) == Vector2(5, 5)
    golpe = BirthMemory(last_hit=(Vector2(300, 40), 9))
    jugador = PlayerOrigin(kind="player")
    assert shot_origin(jugador, Vector2(5, 5), golpe, 10) == Vector2(5, 5)


# --- El reparto (N1, N2 y N3) ---


def con_reparto(reparto: object) -> WeaponSpec:
    return replace(POINT, birth=replace(POINT.birth, spread=reparto))


def angulos_del_reparto(
    reparto: object, enemigos: list[Enemy], rango: int = 0
) -> list[float]:
    spec = con_reparto(reparto)
    direcciones = spread_directions(spec, Vector2(1, 0), rango, Vector2(), enemigos)
    return [angulo(u) for u in direcciones]


def test_cn_grande_sin_tope() -> None:
    # Foco 3: `n = 64` da 64 direcciones exactas a `2π/64`, sin tope.
    angulos = angulos_del_reparto(RotatedSpread(kind="rotated", count=64), [])
    assert len(angulos) == 64
    for j, a in enumerate(angulos):
        assert abs(math.remainder(a - math.tau * j / 64, math.tau)) < 1e-9


def test_cn_uno_es_single() -> None:
    # Borde: `C₁` es un solo punto, hacia `û`.
    assert angulos_del_reparto(RotatedSpread(kind="rotated", count=1), []) == [0.0]


def test_rotated_apunta_la_copia_cero() -> None:
    angulos = angulos_del_reparto(RotatedSpread(kind="rotated", count=3), [])
    assert angulos[0] == 0.0


SECTORES = SectorsSpread(kind="sectors", count=4)


def test_sectores_rodeado_dispara_n() -> None:
    cruz = [enemigo(300, 0), enemigo(0, 300), enemigo(-300, 0), enemigo(0, -300)]
    angulos = sorted(angulos_del_reparto(SECTORES, cruz))
    assert angulos == pytest.approx([-math.pi / 2, 0.0, math.pi / 2, math.pi])


def test_sectores_un_enemigo_dispara_uno() -> None:
    # Borde: los sectores vacíos no disparan.
    assert angulos_del_reparto(SECTORES, [enemigo(0, 300)]) == pytest.approx(
        [math.pi / 2]
    )


def test_sectores_sin_enemigos_no_dispara() -> None:
    # Negativo.
    assert angulos_del_reparto(SECTORES, []) == []


def a_grados(grados: float) -> Enemy:
    return enemigo(
        300 * math.cos(math.radians(grados)), 300 * math.sin(math.radians(grados))
    )


def test_sectores_de_f2_estan_corridos() -> None:
    # Con `C₄`, los sectores de `f₁` van de −45° a 45°, de 45° a 135°… y `f₂` los
    # corre `π/4`: de 0° a 90°, de 90° a 180°… Dos enemigos a 30° y 60° caen en
    # sectores distintos para `f₁` y en el mismo para `f₂`.
    enemigos = [a_grados(30), a_grados(60)]
    assert len(angulos_del_reparto(SECTORES, enemigos, rango=0)) == 2
    assert len(angulos_del_reparto(SECTORES, enemigos, rango=1)) == 1


ABANICO = FanSpread(kind="fan", count=3, width=0.6)


def test_abanico_sigue_su_formula() -> None:
    assert angulos_del_reparto(ABANICO, []) == pytest.approx([-0.3, 0.0, 0.3])


def test_abanico_de_uno_es_single() -> None:
    # Borde: con `n = 1` no hay arco, y la fórmula dividiría por 0.
    uno = FanSpread(kind="fan", count=1, width=0.6)
    assert angulos_del_reparto(uno, []) == [0.0]


def test_abanico_sin_objetivo_no_dispara() -> None:
    # Negativo: el abanico se centra en su enemigo; sin enemigos, el arma no dispara.
    spec = con_reparto(ABANICO)
    assert aim_unit(spec, Vector2(), [], 0, BirthMemory()) is None


PARALELA = ParallelCopy(kind="parallel", distance=10.0)
REFLEJO = MirrorCopy(kind="mirror")


def test_paralela_corre_dos_rieles() -> None:
    assert copy_variants((PARALELA,)) == [(10.0, False), (-10.0, False)]


def test_dos_paralelas_dan_cuatro() -> None:
    # Borde: cada copia duplica lo que había.
    assert sorted(copy_variants((PARALELA, PARALELA))) == [
        (-20.0, False),
        (0.0, False),
        (0.0, False),
        (20.0, False),
    ]


def test_reflejo_suma_la_copia_invertida() -> None:
    assert copy_variants((REFLEJO,)) == [(0.0, False), (0.0, True)]


def test_sin_copias_es_un_punto() -> None:
    # Negativo.
    assert copy_variants(()) == [(0.0, False)]


def test_puntos_por_disparo_cuenta_el_reparto() -> None:
    assert points_per_shot(con_reparto(RotatedSpread(kind="rotated", count=5))) == 5
    assert points_per_shot(con_reparto(ABANICO)) == 3
    assert points_per_shot(POINT) == 1
    con_copias = replace(POINT, birth=replace(POINT.birth, copies=(PARALELA, REFLEJO)))
    assert points_per_shot(con_copias) == 4
