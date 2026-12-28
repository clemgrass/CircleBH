"""Tests de Pega: el golpe, el renacer y las reacciones (ADR 0034 y spec del catálogo de
mejoras, "Pega: renacer")."""

import math
from dataclasses import replace

import pytest
from arma_de_prueba import POINT
from hypothesis import given
from hypothesis import strategies as st
from pygame.math import Vector2

from circlebh.balance import (
    BALANCE,
    AdvanceTerm,
    BounceHit,
    BurstEnd,
    ChainHit,
    ChargeTerm,
    DragTerm,
    EndSpec,
    FollowAnchor,
    HitSpec,
    OrbitHit,
    PierceHit,
    PursuitTerm,
    PushHit,
    RefractHit,
    ReturnEnd,
    SplitHit,
    WeaponSpec,
    WrapEnd,
)
from circlebh.world.bullets import Bullet, GuidedBullet
from circlebh.world.context import WeaponContext
from circlebh.world.enemy import Enemy
from circlebh.world.events import Hit
from circlebh.world.rebirth import Strike, child, on_end, on_hit, reflect, refract
from circlebh.world.weapons import ProjectileWeapon

HEXAGONO = replace(
    BALANCE.enemies["hexagon"], speed=0.0, patterns=(), actions=(), charge_per_line=0.0
)
# 300 de rapidez: 5 por paso.
RECTA = replace(
    POINT, path=(AdvanceTerm(kind="advance", axis="along", coefficients=(0.0, 300.0)),)
)


def enemigo(x: float, y: float) -> Enemy:
    return Enemy(HEXAGONO, Vector2(x, y))


def contexto(enemigos: list[Enemy], jugador: Vector2 | None = None) -> WeaponContext:
    return WeaponContext(
        # `Vector2()` es falso: se compara con `None` y no con `or`.
        player_position=Vector2(5000, 5000) if jugador is None else jugador,
        player_velocity=Vector2(),
        player_radius=12.0,
        player_speed=240.0,
        enemies=enemigos,
        steps=0,
        bar_seconds=2.0,
        charges=BALANCE.charges,
    )


def con_una_bala(
    spec: WeaponSpec, origen: Vector2, direccion: Vector2
) -> ProjectileWeapon:
    """Un arma con una sola bala, que no vuelve a disparar durante el test: su cuenta
    de pasos desde el último disparo parte muy atrás."""
    weapon = ProjectileWeapon(spec, 0)
    weapon.bullets.append(Bullet(origen, direccion, spec))
    weapon._since_last = -(10**6)
    return weapon


def correr(weapon: ProjectileWeapon, enemigos: list[Enemy], pasos: int) -> list[Hit]:
    golpes = []
    for _ in range(pasos):
        golpes += [e for e in weapon.update(contexto(enemigos)) if isinstance(e, Hit)]
    return golpes


# --- El golpe y el renacer (D1) ---


def test_sin_reacciones_la_bala_muere_al_pegar() -> None:
    hexagono = enemigo(100, 0)
    weapon = con_una_bala(RECTA, Vector2(), Vector2(1, 0))
    golpes = correr(weapon, [hexagono], 30)
    assert len(golpes) == 1
    assert weapon.bullets == []


def test_la_hija_nace_en_el_golpe_con_t_cero() -> None:
    madre = Bullet(Vector2(), Vector2(1, 0), RECTA)
    for _ in range(10):
        madre.step()
    hexagono = enemigo(100, 0)
    madre.struck = (hexagono,)
    hija = child(madre, Vector2(76, 0), Vector2(0, 1), contexto([hexagono]))
    assert hija.age == 0
    assert hija.position == Vector2(76, 0)
    assert hija.generation == 1
    assert hija.struck == (hexagono,)
    assert hija.born_on is hexagono


def test_la_hija_no_pega_donde_nacio_en_su_primer_paso() -> None:
    # Borde: nace a 1,2 del lado izquierdo del hexágono (en x ≈ 79,2), y en su primer
    # paso lo cruzaría. A otro enemigo sí le pega.
    hexagono = enemigo(100, 0)
    madre = Bullet(Vector2(), Vector2(1, 0), RECTA)
    hija = child(madre, Vector2(78, 0), Vector2(1, 0), contexto([hexagono]))
    hija.born_on = hexagono
    hija.step()
    assert ProjectileWeapon._strike(hija, [hexagono]) is None
    otro = Bullet(Vector2(78, 0), Vector2(1, 0), RECTA)
    otro.step()
    assert ProjectileWeapon._strike(otro, [enemigo(100, 0)]) is not None


def test_la_normal_de_una_linea_apunta_hacia_afuera() -> None:
    hexagono = enemigo(100, 0)
    for k in hexagono.edges:
        a, b = hexagono.lines()[hexagono.edges.index(k)]
        mitad = (a + b) / 2
        assert hexagono.line_normal(k).dot(mitad - hexagono.position) > 0
        assert hexagono.line_normal(k).length() == pytest.approx(1.0)


def con_reacciones(*reacciones: HitSpec) -> WeaponSpec:
    return replace(RECTA, hit=reacciones)


# --- Empujar (P7) ---

MASA = 6.0
"""El hexágono tiene 6 líneas de masa 1."""


def test_golpe_al_centro_empuja_sin_girar() -> None:
    hexagono = enemigo(100, 0)
    hexagono.apply_impulse(Vector2(60, 0), Vector2(hexagono.position))
    assert hexagono.velocity == Vector2(60 / MASA, 0)
    assert hexagono.omega == 0


def test_golpe_al_borde_hace_girar() -> None:
    # Borde: `Δω = (r × J)/I`, con `r = (0, 20)` y `J = (60, 0)`: gira horario.
    hexagono = enemigo(100, 0)
    hexagono.apply_impulse(Vector2(60, 0), hexagono.position + Vector2(0, 20))
    assert hexagono.omega == pytest.approx(-20 * 60 / hexagono.inertia)
    assert hexagono.omega < 0


def test_anclado_no_se_mueve() -> None:
    # Negativo.
    anclado = Enemy(replace(HEXAGONO, anchored=True), Vector2(100, 0))
    anclado.apply_impulse(Vector2(60, 0), anclado.position + Vector2(0, 20))
    assert anclado.velocity == Vector2()
    assert anclado.omega == 0


def test_la_bala_que_empuja_mueve_al_enemigo() -> None:
    empuja = con_reacciones(PushHit(kind="push", strength=1.0))
    hexagono = enemigo(100, 0)
    weapon = con_una_bala(empuja, Vector2(), Vector2(1, 0))
    correr(weapon, [hexagono], 30)
    # `J = μ·v·û` = (300, 0): `Δv` = 300 / 5 líneas que le quedan.
    assert hexagono.velocity.x == pytest.approx(300 / 5)


# --- Atravesar (P1) ---


def test_atraviesa_a_count_mas_uno() -> None:
    fila = [enemigo(100, 0), enemigo(200, 0), enemigo(300, 0)]
    weapon = con_una_bala(
        con_reacciones(PierceHit(kind="pierce", count=1)), Vector2(), Vector2(1, 0)
    )
    golpes = correr(weapon, fila, 80)
    assert [g.enemy for g in golpes] == fila[:2]


def test_no_cuenta_dos_veces_al_mismo() -> None:
    # Borde: al atravesar, no le quita la línea de salida al mismo hexágono.
    fila = [enemigo(100, 0), enemigo(200, 0)]
    weapon = con_una_bala(
        con_reacciones(PierceHit(kind="pierce", count=3)), Vector2(), Vector2(1, 0)
    )
    correr(weapon, fila, 80)
    assert [len(e.edges) for e in fila] == [5, 5]


UNITARIOS = st.floats(min_value=0, max_value=math.tau, allow_nan=False)


@given(UNITARIOS, UNITARIOS)
def test_rebote_sale_con_el_angulo_de_entrada(a: float, b: float) -> None:
    # P4: `û' = û − 2(û·n̂)·n̂` invierte la parte normal y conserva el largo.
    u, n = Vector2(math.cos(a), math.sin(a)), Vector2(math.cos(b), math.sin(b))
    rebotado = reflect(u, n)
    assert rebotado.dot(n) == pytest.approx(-u.dot(n), abs=1e-9)
    assert rebotado.length() == pytest.approx(1.0)


def test_rebota_de_un_hexagono_al_otro() -> None:
    # Pega de frente en el lado izquierdo del de (100, 0), rebota hacia atrás y pega al
    # de (−60, 0). Con un solo rebote, ahí muere.
    adelante, atras = enemigo(100, 0), enemigo(-60, 0)
    weapon = con_una_bala(
        con_reacciones(BounceHit(kind="bounce", count=1)), Vector2(), Vector2(1, 0)
    )
    golpes = correr(weapon, [adelante, atras], 60)
    assert [g.enemy for g in golpes] == [adelante, atras]
    assert weapon.bullets == []


def test_rebote_gastado_desaparece() -> None:
    # Negativo: sin usos, la bala muere en el primer golpe.
    adelante, atras = enemigo(100, 0), enemigo(-60, 0)
    weapon = con_una_bala(
        con_reacciones(BounceHit(kind="bounce", count=0)), Vector2(), Vector2(1, 0)
    )
    assert [g.enemy for g in correr(weapon, [adelante, atras], 60)] == [adelante]


def test_refraccion_con_eta_uno_sigue_derecho() -> None:
    # Borde: con `η = 1`, la luz no se tuerce.
    u = Vector2(1, 1).normalize()
    assert tuple(refract(u, Vector2(-1, 0), 1.0)) == pytest.approx(tuple(u))


def test_refraccion_se_tuerce_por_snell() -> None:
    # `sin θ₂ = sin θ₁ / η`: con `η = 1,3` se tuerce hacia la normal.
    u = Vector2(1, 1).normalize()
    torcido = refract(u, Vector2(-1, 0), 1.3)
    assert math.asin(abs(torcido.y)) == pytest.approx(
        math.asin(math.sin(math.pi / 4) / 1.3)
    )
    assert torcido.x > 0


def test_refraccion_rasante_se_refleja() -> None:
    # Borde: la normal mira hacia abajo y la bala sube a 60° de ella. Con `η = 0,8`,
    # `sin θ₂ = sin 60° / 0,8 ≈ 1,08` pasaría de 1: reflexión total.
    normal = Vector2(0, -1)
    entrada = Vector2(math.sin(math.radians(60)), math.cos(math.radians(60)))
    reflejado = reflect(entrada, normal)
    assert tuple(refract(entrada, normal, 0.8)) == pytest.approx(tuple(reflejado))


def test_refractada_puede_pegar_al_otro_lado() -> None:
    # Con `η = 1` cruza derecho el hexágono y le quita también la línea de salida.
    hexagono = enemigo(100, 0)
    weapon = con_una_bala(
        con_reacciones(RefractHit(kind="refract", count=2, eta=1.0)),
        Vector2(),
        Vector2(1, 0),
    )
    golpes = correr(weapon, [hexagono], 40)
    assert len(golpes) == 2
    assert len(hexagono.edges) == 4


def salta(radio: float = 150.0) -> WeaponSpec:
    return con_reacciones(ChainHit(kind="chain", count=2, radius=radio))


def test_salta_al_vecino_mas_cercano_no_golpeado() -> None:
    # P5: desde el golpe en el de (100, 0), el más cercano es el de (100, 100).
    primero, vecino, lejos = enemigo(100, 0), enemigo(100, 100), enemigo(100, -170)
    weapon = con_una_bala(salta(), Vector2(), Vector2(1, 0))
    golpes = correr(weapon, [primero, vecino, lejos], 60)
    assert [g.enemy for g in golpes][:2] == [primero, vecino]


def test_sin_vecino_cerca_no_salta() -> None:
    # Negativo: el vecino está a más de `ρ` = 50; la bala muere en el primero.
    primero, vecino = enemigo(100, 0), enemigo(100, 100)
    weapon = con_una_bala(salta(50.0), Vector2(), Vector2(1, 0))
    assert [g.enemy for g in correr(weapon, [primero, vecino], 60)] == [primero]
    assert weapon.bullets == []


def test_chain_no_salta_a_un_muerto() -> None:
    # Foco 2: el vecino más cercano murió en este paso (sigue en la lista sin líneas);
    # la bala salta al siguiente.
    primero, muerto, otro = enemigo(100, 0), enemigo(100, 100), enemigo(100, -120)
    for k in range(6):
        muerto.remove_edge(k)
    weapon = con_una_bala(salta(), Vector2(), Vector2(1, 0))
    golpes = correr(weapon, [primero, muerto, otro], 60)
    assert [g.enemy for g in golpes][:2] == [primero, otro]


def orbita(segundos: float = 3.0) -> WeaponSpec:
    # `Ω` = 6 rad/s: una vuelta cada 2π/6 ≈ 1,05 s, 63 pasos.
    return con_reacciones(OrbitHit(kind="orbit", count=1, omega=6.0, seconds=segundos))


def test_orbita_quita_una_linea_por_vuelta() -> None:
    # P8: el golpe quita una, y cada vuelta otra: en 130 pasos, dos vueltas.
    hexagono = enemigo(100, 0)
    weapon = con_una_bala(orbita(), Vector2(), Vector2(1, 0))
    golpes = correr(weapon, [hexagono], 16 + 130)
    assert len(golpes) == 3
    assert all(g.enemy is hexagono for g in golpes)
    [hija] = weapon.bullets
    assert hija.position.distance_to(hexagono.position) == pytest.approx(1.2 * 24)


def test_orbita_sigue_a_su_enemigo() -> None:
    hexagono = enemigo(100, 0)
    weapon = con_una_bala(orbita(), Vector2(), Vector2(1, 0))
    correr(weapon, [hexagono], 20)
    hexagono.position += Vector2(0, 50)
    correr(weapon, [hexagono], 1)
    [hija] = weapon.bullets
    assert hija.position.distance_to(hexagono.position) == pytest.approx(1.2 * 24)


def test_orbita_muere_con_su_enemigo() -> None:
    # Borde: con dos líneas, el golpe quita una y la primera vuelta la otra. Le quedan
    # las dos del lado derecho: la bala pega cerca del paso 24.
    herido = enemigo(100, 0)
    for k in range(4):
        herido.remove_edge(k)
    weapon = con_una_bala(orbita(), Vector2(), Vector2(1, 0))
    golpes = correr(weapon, [herido], 24 + 70)
    assert len(golpes) == 2
    assert not herido.alive
    assert weapon.bullets == []


def test_orbita_termina_a_los_seconds() -> None:
    # Negativo: con 0,5 s no alcanza a dar una vuelta, y desaparece.
    hexagono = enemigo(100, 0)
    weapon = con_una_bala(orbita(0.5), Vector2(), Vector2(1, 0))
    golpes = correr(weapon, [hexagono], 16 + 40)
    assert len(golpes) == 1
    assert weapon.bullets == []


# --- Dividirse (P3) ---


def divide(m: int = 3, profundidad: int = 1) -> SplitHit:
    return SplitHit(kind="split", count=m, depth=profundidad)


def golpe_en(hexagono: Enemy) -> Strike:
    return Strike(hexagono, 0, Vector2(80, 0), Vector2(-1, 0))


def disparada(spec: WeaponSpec) -> Bullet:
    bala = Bullet(Vector2(), Vector2(1, 0), spec)
    bala.step()
    return bala


def test_split_suelta_m_en_cm() -> None:
    hexagono = enemigo(100, 0)
    sigue, hijas = on_hit(
        disparada(con_reacciones(divide(3))), golpe_en(hexagono), contexto([hexagono])
    )
    assert not sigue
    angulos = sorted(
        round(math.degrees(math.atan2(h.direction.y, h.direction.x))) for h in hijas
    )
    assert angulos == [-120, 0, 120]
    assert all(h.position == Vector2(80, 0) and h.generation == 1 for h in hijas)


def test_split_gastado_no_se_divide() -> None:
    # Negativo: con `d = 1`, las hijas ya no se dividen.
    hexagono = enemigo(100, 0)
    _, [hija, *_] = on_hit(
        disparada(con_reacciones(divide(3))), golpe_en(hexagono), contexto([hexagono])
    )
    hija.step()
    _, nietas = on_hit(hija, golpe_en(hexagono), contexto([hexagono]))
    assert nietas == []


def test_rebotada_todavia_se_divide() -> None:
    # Borde: `depth` cuenta las divisiones, no la generación. La primera vez rebota;
    # la segunda, sin rebotes, se divide.
    spec = con_reacciones(BounceHit(kind="bounce", count=1), divide(2))
    hexagono = enemigo(100, 0)
    _, [rebotada] = on_hit(disparada(spec), golpe_en(hexagono), contexto([hexagono]))
    rebotada.step()
    _, hijas = on_hit(rebotada, golpe_en(hexagono), contexto([hexagono]))
    assert len(hijas) == 2


def test_split_profundo_tiene_su_cuenta() -> None:
    # Foco 3: con `m = 3` y `d = 4`, si todas pegan, nacen 3 + 9 + 27 + 81 = 120 hijas y
    # la cuenta termina.
    hexagono = enemigo(100, 0)
    pendientes = [disparada(con_reacciones(divide(3, 4)))]
    nacidas = 0
    while pendientes:
        bala = pendientes.pop()
        _, hijas = on_hit(bala, golpe_en(hexagono), contexto([hexagono]))
        for hija in hijas:
            hija.step()
        nacidas += len(hijas)
        pendientes += hijas
    assert nacidas == 120


def test_las_hijas_conservan_el_end() -> None:
    spec = con_reacciones(divide(2))
    hexagono = enemigo(100, 0)
    _, hijas = on_hit(disparada(spec), golpe_en(hexagono), contexto([hexagono]))
    assert all(h.spec.end == spec.end for h in hijas)


def con_rastro(spec: WeaponSpec) -> WeaponSpec:
    return replace(spec, trail=replace(spec.trail, gap=0.1))


def test_las_que_nacen_de_a_varias_no_dejan_rastro() -> None:
    # Con rastro, división y estallido, cada disparo se multiplicaba dos veces y el
    # plano llegaba a 20 mil puntos (ADR 0040).
    hexagono = enemigo(100, 0)
    madre = disparada(con_rastro(con_reacciones(divide())))
    _, hijas = on_hit(madre, golpe_en(hexagono), contexto([hexagono]))
    assert len(hijas) == 3
    assert all(hija.spec.trail.gap == 0 for hija in hijas)

    vencida = disparada(con_rastro(con_final(BurstEnd(kind="burst", count=5))))
    puntos = on_end(vencida, contexto([]))
    assert len(puntos) == 5
    assert all(punto.spec.trail.gap == 0 for punto in puntos)


def test_la_que_sigue_de_a_una_conserva_su_rastro() -> None:
    hexagono = enemigo(100, 0)
    madre = disparada(con_rastro(con_reacciones(BounceHit(kind="bounce", count=1))))
    _, [rebotada] = on_hit(madre, golpe_en(hexagono), contexto([hexagono]))
    assert rebotada.spec.trail.gap == madre.spec.trail.gap > 0


def test_hijas_no_pegan_donde_nacieron_al_nacer() -> None:
    hexagono = enemigo(100, 0)
    _, hijas = on_hit(
        disparada(con_reacciones(divide(3))), golpe_en(hexagono), contexto([hexagono])
    )
    assert all(h.born_on is hexagono for h in hijas)


# --- Varias líneas por golpe (P2) ---


def test_tres_lineas_seguidas() -> None:
    # La golpeada, después la siguiente y la anterior en el anillo de sus líneas.
    assert enemigo(0, 0).remove_edges(0, 3) == [0, 1, 5]


def test_con_menos_lineas_quita_las_que_hay() -> None:
    # Borde.
    herido = enemigo(0, 0)
    for k in range(4):
        herido.remove_edge(k)
    assert herido.remove_edges(4, 5) == [4, 5]
    assert not herido.alive


def test_una_linea_es_lo_de_hoy() -> None:
    # Negativo: con `lines = 1`, quita solo la golpeada.
    hexagono = enemigo(0, 0)
    assert hexagono.remove_edges(2, 1) == [2]
    assert hexagono.edges == [0, 1, 3, 4, 5]


def test_el_arma_quita_lines_por_golpe() -> None:
    tres = replace(RECTA, payload=replace(RECTA.payload, lines=3))
    hexagono = enemigo(100, 0)
    weapon = con_una_bala(tres, Vector2(), Vector2(1, 0))
    golpes = correr(weapon, [hexagono], 30)
    assert len(golpes) == 3
    assert len(hexagono.edges) == 3


# --- Termina: el estallido (T2) ---


def con_final(final: EndSpec) -> WeaponSpec:
    return replace(RECTA, end=final)


def test_estallido_suelta_m_al_vencer() -> None:
    # Vence a 700, en el paso 140: ahí suelta 3 puntos en `C₃`, que nacen en el final.
    weapon = con_una_bala(
        con_final(BurstEnd(kind="burst", count=3)), Vector2(), Vector2(1, 0)
    )
    correr(weapon, [], 140)
    assert len(weapon.bullets) == 3
    assert all(b.position.distance_to(Vector2(700, 0)) < 1e-6 for b in weapon.bullets)
    angulos = sorted(
        round(math.degrees(math.atan2(b.direction.y, b.direction.x)))
        for b in weapon.bullets
    )
    assert angulos == [-120, 0, 120]


def test_hijas_del_estallido_no_estallan() -> None:
    # Borde: las hijas terminan con `vanish`, y la cuenta se acaba.
    weapon = con_una_bala(
        con_final(BurstEnd(kind="burst", count=3)), Vector2(), Vector2(1, 0)
    )
    correr(weapon, [], 140 + 141)
    assert weapon.bullets == []


def test_morir_al_pegar_no_estalla() -> None:
    # Negativo: el `end` actúa al llegar al alcance o a la duración, no al pegar.
    weapon = con_una_bala(
        con_final(BurstEnd(kind="burst", count=3)), Vector2(), Vector2(1, 0)
    )
    correr(weapon, [enemigo(100, 0)], 30)
    assert weapon.bullets == []


# --- Termina: volver a ti (T3) ---


def correr_con_jugador(weapon: ProjectileWeapon, jugador: Vector2, pasos: int) -> None:
    for _ in range(pasos):
        weapon.update(contexto([], jugador))


def test_vuelve_y_desaparece_al_tocarte() -> None:
    vuelve = con_final(ReturnEnd(kind="return"))
    weapon = con_una_bala(vuelve, Vector2(), Vector2(1, 0))
    correr_con_jugador(weapon, Vector2(), 140)
    [hija] = weapon.bullets
    assert hija.direction.x == pytest.approx(-1.0)
    # A 300 por segundo, recorre los 700 − 12 hasta tu círculo en unos 138 pasos.
    correr_con_jugador(weapon, Vector2(), 136)
    assert weapon.bullets == [hija]
    correr_con_jugador(weapon, Vector2(), 3)
    assert weapon.bullets == []


def test_si_la_esquivas_vence_en_su_alcance() -> None:
    # Borde: te corres de su camino y la hija sigue de largo hasta su alcance, y ahí
    # desaparece sin volver otra vez.
    vuelve = con_final(ReturnEnd(kind="return"))
    weapon = con_una_bala(vuelve, Vector2(), Vector2(1, 0))
    correr_con_jugador(weapon, Vector2(), 140)
    correr_con_jugador(weapon, Vector2(0, 400), 1)
    correr_con_jugador(weapon, Vector2(0, 400), 150)
    assert weapon.bullets == []


def test_vuelta_con_rapidez_media() -> None:
    # Negativo: no vuelve a la rapidez de su último paso. Con roce y 1 s de vida, llega
    # a 150·(1 − e⁻²) ≈ 129,7, y vuelve a ≈ 129,7 por segundo, no a la de su final (≈ 40).
    frena = replace(
        RECTA,
        path=(*RECTA.path, DragTerm(kind="drag", tau=0.5)),
        lifetime=1.0,
        end=ReturnEnd(kind="return"),
    )
    weapon = con_una_bala(frena, Vector2(), Vector2(1, 0))
    correr_con_jugador(weapon, Vector2(-500, 0), 60)
    [hija] = weapon.bullets
    [avance] = hija.spec.path
    assert avance.coefficients[1] == pytest.approx(150 * (1 - math.exp(-2)), rel=1e-3)


# --- Termina: reaparecer (T5) ---


def test_reaparece_en_el_punto_opuesto() -> None:
    # Al llegar a (700, 0), reaparece en (−700, 0) con el mismo `û`.
    vuelta = con_final(WrapEnd(kind="wrap", count=1))
    weapon = con_una_bala(vuelta, Vector2(), Vector2(1, 0))
    correr(weapon, [], 140)
    [hija] = weapon.bullets
    assert tuple(hija.position) == pytest.approx((-700.0, 0.0))
    assert hija.direction == Vector2(1, 0)


def test_cruza_el_circulo_entero_con_el_centro_original() -> None:
    # Borde: la hija cruza todo el diámetro (1400, 280 pasos), y con su único uso
    # gastado, desaparece al otro lado.
    vuelta = con_final(WrapEnd(kind="wrap", count=1))
    weapon = con_una_bala(vuelta, Vector2(), Vector2(1, 0))
    correr(weapon, [], 140 + 279)
    [hija] = weapon.bullets
    assert hija.position.x == pytest.approx(695.0)
    correr(weapon, [], 1)
    assert weapon.bullets == []


def test_dos_vueltas_vuelven_al_mismo_punto_opuesto() -> None:
    vuelta = con_final(WrapEnd(kind="wrap", count=2))
    weapon = con_una_bala(vuelta, Vector2(), Vector2(1, 0))
    correr(weapon, [], 140 + 280)
    [nieta] = weapon.bullets
    assert tuple(nieta.position) == pytest.approx((-700.0, 0.0))


def test_wrap_gastado_desaparece() -> None:
    # Negativo: sin vueltas, termina como `vanish`.
    vuelta = con_final(WrapEnd(kind="wrap", count=0))
    weapon = con_una_bala(vuelta, Vector2(), Vector2(1, 0))
    correr(weapon, [], 140)
    assert weapon.bullets == []


# --- Lo que encontró la revisión final ---


def duradero(x: float, y: float) -> Enemy:
    """Un hexágono que no muere: cada línea quitada vuelve en el mismo paso."""
    hexagono = enemigo(x, y)
    original = hexagono.remove_edge

    def quitar(k: int) -> None:
        original(k)
        hexagono.restore_edge(k, 0)

    hexagono.remove_edge = quitar  # type: ignore[method-assign]
    return hexagono


def test_una_bala_que_persigue_siempre_termina() -> None:
    # Con un objetivo dentro de su círculo de giro, daba vueltas para siempre: la
    # distancia a donde nació nunca llegaba al alcance. Mide su alcance por el camino.
    persigue = con_reacciones()
    persigue = replace(persigue, path=(*persigue.path, PursuitTerm("pursuit", 2.0)))
    bala = GuidedBullet(Vector2(), Vector2(1, 0), persigue, target=enemigo(0, 80))
    for _ in range(60 * 10):
        bala.step(context=contexto([bala.target]))  # type: ignore[list-item]
        if bala.expired:
            return
    pytest.fail("la bala que persigue no terminó en 10 s")


def test_atravesar_y_perseguir_no_acumula_balas() -> None:
    # Una que atraviesa no vuelve a perseguir a quien ya golpeó, y todas terminan.
    spec = replace(
        con_reacciones(PierceHit(kind="pierce", count=1)),
        path=(*RECTA.path, PursuitTerm("pursuit", 3.0)),
    )
    jefe = duradero(300, 0)
    weapon = ProjectileWeapon(spec, 0)
    for _ in range(60 * 10):
        weapon.update(contexto([jefe], Vector2()))
    assert len(weapon.bullets) <= 6


def test_salto_que_persigue_va_al_vecino() -> None:
    spec = replace(salta(), path=(*RECTA.path, PursuitTerm("pursuit", 3.0)))
    primero, vecino = enemigo(150, 0), enemigo(150, 110)
    weapon = con_una_bala(spec, Vector2(), Vector2(1, 0))
    golpes = correr(weapon, [primero, vecino], 90)
    assert [g.enemy for g in golpes][:2] == [primero, vecino]


def test_el_reflejo_de_una_carga_tambien_se_atrae() -> None:
    # La carga es una fuerza del plano: la copia reflejada no la invierte.
    cargado = replace(HEXAGONO, charge_per_line=1.0)
    spec = replace(RECTA, path=(*RECTA.path, ChargeTerm("charge", -5.0)))
    for mirrored in (False, True):
        hexagono = Enemy(cargado, Vector2(150, 60))
        bala = GuidedBullet(Vector2(), Vector2(1, 0), spec, mirrored=mirrored)
        for _ in range(20):
            bala.step(context=contexto([hexagono]))
        assert bala.position.y > 1.0


def test_reaparecer_con_ancla_en_ti_usa_tu_centro() -> None:
    # Con `follow`, el círculo del alcance se corre contigo: reaparece al otro lado de
    # donde estás, no de donde naciste.
    spec = replace(
        RECTA, anchor=FollowAnchor(kind="follow"), end=WrapEnd(kind="wrap", count=1)
    )
    weapon = ProjectileWeapon(spec, 0)
    weapon.bullets.append(Bullet(Vector2(), Vector2(1, 0), spec, anchor=Vector2()))
    weapon._since_last = -(10**6)
    for paso in range(1, 141):
        weapon.update(contexto([], Vector2(0, 2 * paso)))
    [hija] = weapon.bullets
    jugador = Vector2(0, 280)
    assert hija.position.distance_to(jugador) == pytest.approx(700, abs=6)
    assert hija.position.x < 0


def test_la_vuelta_de_una_bala_quieta_termina() -> None:
    # Una bala sin avance (dos derivadas) que vuelve no tiene a qué rapidez volver: no
    # suelta una hija que nunca termina.
    quieta = replace(RECTA, path=(), lifetime=1.0, end=ReturnEnd(kind="return"))
    weapon = con_una_bala(quieta, Vector2(), Vector2(1, 0))
    for _ in range(60 * 5):
        weapon.update(contexto([], Vector2(300, 0)))
    assert weapon.bullets == []


def test_la_orbita_de_una_copia_reflejada_nace_en_el_golpe() -> None:
    # La hija de la órbita no hereda el reflejo: su círculo ya está en el plano.
    hexagono = enemigo(100, 0)
    madre = disparada(orbita())
    madre.mirrored = True
    golpe = Strike(hexagono, 0, Vector2(100, 24), Vector2(0, 1))
    _, [hija] = on_hit(madre, golpe, contexto([hexagono]))
    esperado = hexagono.position + Vector2(0, 1.2 * 24)
    assert tuple(hija.position) == pytest.approx(tuple(esperado))


def test_rebote_en_el_circulo_usa_la_normal_del_golpe() -> None:
    # El borde del círculo no tiene una sola normal: es la que sale del centro al punto.
    circulo = Enemy(BALANCE.enemies["circle"], Vector2(100, 0))
    normal = circulo.line_normal(0, Vector2(100, 8))
    assert tuple(normal) == pytest.approx((0.0, 1.0))


def test_el_giro_del_empujon_se_apaga() -> None:
    # El giro que da un empujón se frena con el roce del enemigo hasta su `spin`.
    hexagono = Enemy(replace(HEXAGONO, friction=2.0), Vector2(100, 0))
    hexagono.apply_impulse(Vector2(60, 0), hexagono.position + Vector2(0, 20))
    girando = abs(hexagono.omega)
    for _ in range(120):
        hexagono.step(Vector2())
    assert abs(hexagono.omega) < girando * 0.05


def test_dividir_en_cero_no_cae() -> None:
    # Negativo: una plantilla con `count` 0 suelta al menos una hija, sin dividir por 0.
    hexagono = enemigo(100, 0)
    _, hijas = on_hit(
        disparada(con_reacciones(divide(0))), golpe_en(hexagono), contexto([hexagono])
    )
    assert len(hijas) == 1


def test_sin_usos_desaparece() -> None:
    # Negativo: gastó su único uso en el primero, y muere en el segundo.
    fila = [enemigo(100, 0), enemigo(200, 0)]
    weapon = con_una_bala(
        con_reacciones(PierceHit(kind="pierce", count=1)), Vector2(), Vector2(1, 0)
    )
    correr(weapon, fila, 60)
    assert weapon.bullets == []
