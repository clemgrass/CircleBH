"""Tests del arma punto: una bala que se dispara sola al centro del enemigo más cercano."""

import math
import random
from dataclasses import replace

import pytest
from arma_de_prueba import POINT
from pygame.math import Vector2

from circlebh.balance import (
    BALANCE,
    AdvanceTerm,
    ChargeTerm,
    CooldownCadence,
    EnemyAnchor,
    EnemySpec,
    FollowAnchor,
    LastHitOrigin,
    MirrorCopy,
    ParallelCopy,
    PursuitTerm,
    RotatedSpread,
    SpinTerm,
    StarPolygonShape,
    TrailSpec,
    WeaponSpec,
)
from circlebh.pilot import pilot_intent
from circlebh.world.aim import intercept, ranked_target
from circlebh.world.bullets import Bullet, GuidedBullet
from circlebh.world.clock import STEP
from circlebh.world.context import WeaponContext
from circlebh.world.enemy import Enemy
from circlebh.world.events import Event, Hit, Shot
from circlebh.world.game import World
from circlebh.world.weapons import ProjectileWeapon, Weapon, check_weapons

# 0,5 s = 30 pasos entre disparos; 600 / 60 = 10 unidades por paso; 700 / 10 = 70 pasos
# de vida.
SPEED = 600.0


def con_cadencia_y_avance(spec: WeaponSpec, seconds: float, speed: float) -> WeaponSpec:
    return replace(
        spec,
        birth=replace(
            spec.birth, cadence=CooldownCadence(kind="cooldown", seconds=seconds)
        ),
        path=(AdvanceTerm(kind="advance", axis="along", coefficients=(0.0, speed)),),
    )


SPEC = replace(con_cadencia_y_avance(POINT, 0.5, SPEED), reach=700.0)
COOLDOWN = 30
VIDA = 70
# Sin patrones ni carga: aquí solo importa dónde está.
HEXAGON = EnemySpec(
    shape=StarPolygonShape(vertices=6, steps=(1,)),
    radius=24.0,
    speed=120.0,
    friction=0.0,
    spin=0.0,
    anchored=False,
    phantom=False,
    solitary=False,
    charge_per_line=0.0,
    mass_per_line=1.0,
    patterns=(),
    threat=1.0,
    actions=(),
    split_into="",
)


def enemigo(x: float, y: float) -> Enemy:
    return Enemy(HEXAGON, Vector2(x, y))


def contexto(origen: Vector2, enemigos: list[Enemy], pasos: int = 0) -> WeaponContext:
    """Lo que el mundo le pasa a un arma en un paso, con el jugador quieto en `origen`."""
    return WeaponContext(
        player_position=Vector2(origen),
        player_velocity=Vector2(),
        player_radius=BALANCE.player.radius,
        player_speed=BALANCE.player.speed,
        enemies=enemigos,
        steps=pasos,
        bar_seconds=4 * 60 / BALANCE.director.bpm,
        charges=BALANCE.charges,
    )


def paso(arma: Weapon, origen: Vector2, enemigos: list[Enemy]) -> list[Event]:
    """Avanza `arma` un paso, con el jugador quieto en `origen`."""
    return arma.update(contexto(origen, enemigos))


# --- La bala ---


@pytest.mark.parametrize("pasos", [0, 1, 30])
def test_bala_avanza_en_linea_recta(pasos: int) -> None:
    origen, direccion = Vector2(1, 2), Vector2(0, -1)
    bullet = Bullet(origen, direccion, SPEC)
    for _ in range(pasos):
        bullet.step()
    # p(t) = p₀ + v·t·û
    assert tuple(bullet.position) == pytest.approx(
        tuple(origen + direccion * SPEED * pasos * STEP)
    )
    assert bullet.position.distance_to(origen) == pytest.approx(SPEED / 60 * pasos)


def test_previous_es_la_posicion_un_paso_antes() -> None:
    bullet = Bullet(Vector2(0, 0), Vector2(1, 0), SPEC)
    assert bullet.previous == bullet.position
    bullet.step()
    antes = Vector2(bullet.position)
    bullet.step()
    assert tuple(bullet.previous) == pytest.approx(tuple(antes))


def test_bala_vence_al_recorrer_range() -> None:
    bullet = Bullet(Vector2(0, 0), Vector2(1, 0), SPEC)
    for _ in range(VIDA - 1):
        bullet.step()
    assert bullet.expired is False
    bullet.step()
    assert bullet.expired is True


# --- A quién apunta ---


def test_sin_enemigos_no_hay_objetivo() -> None:
    assert ranked_target(Vector2(0, 0), [], 0) is None


def test_el_arma_no_le_apunta_al_fantasma() -> None:
    # Decisión 44: dentro de la gran estrella, el arma sigue apuntando al enjambre,
    # aunque el centro de la estrella esté más cerca.
    fantasma = Enemy(replace(HEXAGON, phantom=True, radius=150.0), Vector2(10, 0))
    hexagono = enemigo(0, -100)
    assert ranked_target(Vector2(0, 0), [fantasma, hexagono], 0) is hexagono
    assert ranked_target(Vector2(0, 0), [fantasma], 0) is None


def test_cada_arma_apunta_a_su_enemigo() -> None:
    # ADR 0033: `fₖ` apunta al `k`-ésimo más cercano. La lista va desordenada.
    cuarto, primero, tercero, segundo = (
        enemigo(400, 0),
        enemigo(100, 0),
        enemigo(0, -300),
        enemigo(0, 200),
    )
    enemigos = [cuarto, primero, tercero, segundo]
    objetivos = [ranked_target(Vector2(0, 0), enemigos, k) for k in range(4)]
    assert objetivos == [primero, segundo, tercero, cuarto]


@pytest.mark.parametrize(
    ("cuantos", "esperados"),
    [
        # Con 2 enemigos y 4 armas, `f₃` vuelve al más cercano y `f₄` al segundo.
        (2, [0, 1, 0, 1]),
        # Con uno, todas le apuntan a él.
        (1, [0, 0, 0, 0]),
    ],
)
def test_la_cuenta_da_la_vuelta(cuantos: int, esperados: list[int]) -> None:
    enemigos = [enemigo(100.0 * (i + 1), 0) for i in range(cuantos)]
    objetivos = [ranked_target(Vector2(0, 0), enemigos, k) for k in range(4)]
    assert objetivos == [enemigos[i] for i in esperados]


def test_la_cuenta_se_hace_con_los_que_se_pueden_apuntar() -> None:
    # Borde: el muerto, el fantasma y el que está sobre el jugador no cuentan. Con dos
    # apuntables, `f₃` vuelve al más cercano de ellos.
    muerto = enemigo(10, 0)
    for k in range(HEXAGON.shape.line_count):
        muerto.remove_edge(k)
    fantasma = Enemy(replace(HEXAGON, phantom=True), Vector2(20, 0))
    encima = enemigo(0, 0)
    cerca, lejos = enemigo(0, 100), enemigo(0, -200)
    enemigos = [muerto, fantasma, encima, lejos, cerca]
    objetivos = [ranked_target(Vector2(0, 0), enemigos, k) for k in range(3)]
    assert objetivos == [cerca, lejos, cerca]


def test_el_arma_de_rango_uno_dispara_al_segundo() -> None:
    weapon = ProjectileWeapon(SPEC, 1)
    paso(weapon, Vector2(0, 0), [enemigo(500, 0), enemigo(0, -100)])
    [bullet] = weapon.bullets
    assert bullet.direction == Vector2(1, 0)


def test_sin_enemigos_ninguna_dispara() -> None:
    # Negativo: sin nadie a quien apuntar, ningún rango dispara.
    armas = [ProjectileWeapon(SPEC, k) for k in range(4)]
    for arma in armas:
        paso(arma, Vector2(0, 0), [])
    assert all(arma.bullets == [] for arma in armas)


def test_la_bala_le_quita_una_linea_al_fantasma() -> None:
    # Las balas del jugador sí lo golpean: así se rompe la trampa.
    fantasma = Enemy(replace(HEXAGON, phantom=True), Vector2(100, 0))
    weapon = ProjectileWeapon(SPEC, 0)
    weapon.bullets.append(Bullet(Vector2(0, 0), Vector2(1, 0), SPEC))
    for _ in range(20):
        paso(weapon, Vector2(0, 0), [fantasma])
    assert len(fantasma.edges) < HEXAGON.shape.line_count


def test_dispara_al_centro_del_mas_cercano() -> None:
    weapon = ProjectileWeapon(SPEC, 0)
    paso(weapon, Vector2(0, 0), [enemigo(500, 0), enemigo(0, -100)])
    [bullet] = weapon.bullets
    assert bullet.direction == Vector2(0, -1)


def test_empate_gana_el_primero() -> None:
    weapon = ProjectileWeapon(SPEC, 0)
    paso(weapon, Vector2(0, 0), [enemigo(100, 0), enemigo(-100, 0)])
    [bullet] = weapon.bullets
    assert bullet.direction == Vector2(1, 0)


def test_centro_sobre_el_jugador_no_dispara() -> None:
    # Negativo: la dirección es nula y no se puede normalizar.
    weapon = ProjectileWeapon(SPEC, 0)
    paso(weapon, Vector2(5, 5), [enemigo(5, 5)])
    assert weapon.bullets == []


def test_centro_casi_sobre_el_jugador_no_falla() -> None:
    # Negativo: a 1e-200, la dirección no es nula, pero su largo al cuadrado se redondea
    # a 0 y `normalize` lanzaría ValueError.
    weapon = ProjectileWeapon(SPEC, 0)
    paso(weapon, Vector2(0, 0), [enemigo(1e-200, 0)])
    assert weapon.bullets == []


def test_un_enemigo_a_una_millonesima_si_recibe_disparo() -> None:
    # Borde: la igualdad de Vector2 tiene tolerancia 1e-6; a 1e-7 el enemigo no está
    # "encima" y se le dispara.
    weapon = ProjectileWeapon(SPEC, 0)
    paso(weapon, Vector2(0, 0), [enemigo(1e-7, 0)])
    [bullet] = weapon.bullets
    assert bullet.direction == Vector2(1, 0)


def test_ignora_al_enemigo_sobre_el_jugador_y_apunta_al_siguiente() -> None:
    # Un enemigo abierto puede quedar estacionado sobre el jugador quieto. No debe
    # callar el arma contra los demás.
    weapon = ProjectileWeapon(SPEC, 0)
    paso(weapon, Vector2(0, 0), [enemigo(0, 0), enemigo(0, 200)])
    [bullet] = weapon.bullets
    assert bullet.direction == Vector2(0, 1)


def test_no_apunta_a_un_enemigo_muerto() -> None:
    # Un enemigo que perdió su última línea en este mismo paso sigue en la lista hasta
    # que `World` lo quita.
    muerto = enemigo(50, 0)
    for k in range(HEXAGON.shape.line_count):
        muerto.remove_edge(k)
    weapon = ProjectileWeapon(SPEC, 0)
    paso(weapon, Vector2(0, 0), [muerto, enemigo(0, -300)])
    [bullet] = weapon.bullets
    assert bullet.direction == Vector2(0, -1)


# --- Cuándo dispara ---


def test_dispara_uno_cada_cooldown() -> None:
    weapon = ProjectileWeapon(SPEC, 0)
    lejos = [enemigo(10_000, 0)]
    disparos = []
    for numero in range(100):
        paso(weapon, Vector2(0, 0), lejos)
        if any(bullet.age == 0 for bullet in weapon.bullets):
            disparos.append(numero)
    assert disparos == [0, COOLDOWN, 2 * COOLDOWN, 3 * COOLDOWN]


def test_las_balas_vencidas_se_quitan() -> None:
    weapon = ProjectileWeapon(SPEC, 0)
    lejos = [enemigo(10_000, 0)]
    for _ in range(VIDA + 1):
        paso(weapon, Vector2(0, 0), lejos)
    # Nacieron en los pasos 0, 30 y 60; la del paso 0 ya recorrió `range`.
    assert len(weapon.bullets) == 2


def test_sin_enemigos_no_dispara_y_queda_lista() -> None:
    weapon = ProjectileWeapon(SPEC, 0)
    for _ in range(COOLDOWN * 3):
        paso(weapon, Vector2(0, 0), [])
    assert weapon.bullets == []
    paso(weapon, Vector2(0, 0), [enemigo(100, 0)])
    assert len(weapon.bullets) == 1


def test_la_bala_no_sigue_al_jugador() -> None:
    weapon = ProjectileWeapon(SPEC, 0)
    objetivo = [enemigo(10_000, 0)]
    paso(weapon, Vector2(0, 0), objetivo)
    for _ in range(10):
        paso(weapon, Vector2(0, 50), objetivo)
    bullet = weapon.bullets[0]
    assert bullet.position.y == 0
    assert bullet.position.x == pytest.approx(SPEED * 10 * STEP)


# --- La puntería con anticipación (decisión 55) ---


def test_intercepta_un_objetivo_que_cruza() -> None:
    # El punto está a la vez a `s·t` del origen y a `v·t` del objetivo.
    objetivo, velocidad = Vector2(300, 0), Vector2(0, 120)
    punto = intercept(Vector2(), objetivo, velocidad, 300.0)
    t = punto.length() / 300.0
    assert tuple(punto) == pytest.approx(tuple(objetivo + velocidad * t))
    assert punto.y > 0


def test_objetivo_quieto_apunta_igual_que_antes() -> None:
    objetivo = Vector2(120, -50)
    assert intercept(Vector2(10, 10), objetivo, Vector2(), 300.0) == objetivo


def test_si_se_aleja_mas_rapido_apunta_a_donde_esta() -> None:
    objetivo = Vector2(100, 0)
    assert intercept(Vector2(), objetivo, Vector2(400, 0), 300.0) == objetivo


def test_le_acierta_al_que_cruza_de_lado() -> None:
    # Sin anticipar, la bala llega en 0,5 s y el hexágono ya avanzó 60, más que su
    # radio (24): fallaría.
    weapon = ProjectileWeapon(SPEC, 0)
    objetivo = enemigo(300, 0)
    objetivo.velocity = Vector2(0, 120)
    golpes = []
    for _ in range(round(0.6 / STEP)):
        golpes += [e for e in paso(weapon, Vector2(), [objetivo]) if isinstance(e, Hit)]
        objetivo.step(Vector2())
    assert golpes


def test_al_circulo_le_acierta_lejos() -> None:
    # El círculo del balance, solo, gira alrededor del jugador quieto. Sin anticipar,
    # el primer golpe llegaba recién a r ≈ 45. La anticipación supone que va derecho y
    # él curva, así que no acierta desde cualquier distancia: medido, a r ≈ 104.
    sin_apariciones = replace(
        BALANCE,
        director=replace(
            BALANCE.director,
            sections=(replace(BALANCE.director.sections[0], deck=()),),
        ),
    )
    world = World(sin_apariciones, random.Random(1), lethal=False)
    circulo = Enemy(BALANCE.enemies["circle"], Vector2(400, 0))
    world.enemies = [circulo]
    while circulo.alive:
        distancia = circulo.position.distance_to(world.player.position)
        world.update(Vector2())
    assert distancia > 80


# --- El arma por términos (ADR 0029) ---

# Los golpes de la demo con la semilla 1, sin morir, en 60 s, grabados en `main` antes de
# que el punto se escribiera con términos (#95): `(paso, enemigo, línea)`, con cada
# enemigo numerado en el orden en que entró al plano. Si un cambio de las reglas o del
# balance los cambia a propósito, se graban de nuevo con este mismo test.
GOLPES_DE_LA_DEMO = [
    (394, 0, 0), (520, 0, 3), (520, 0, 1), (547, 0, 2), (624, 1, 2), (692, 0, 5),
    (749, 1, 5), (784, 1, 3), (854, 1, 0), (898, 1, 1), (929, 2, 5), (958, 2, 4),
    (1037, 0, 4), (1110, 1, 4), (1151, 2, 0), (1184, 2, 1), (1220, 2, 2),
    (1258, 2, 3), (1417, 4, 2), (1425, 4, 3), (1517, 4, 0), (1662, 5, 3),
    (1684, 4, 1), (1770, 6, 2), (1786, 6, 4), (1823, 5, 0), (1860, 5, 1),
    (1900, 5, 2), (2042, 6, 5), (2082, 6, 0), (2124, 5, 5), (2162, 6, 3),
    (2229, 5, 4), (2375, 6, 1), (2477, 9, 2), (2496, 9, 0), (2541, 9, 1),
    (2591, 9, 5), (2702, 9, 3), (2729, 10, 3), (2747, 10, 1), (2800, 10, 4),
    (2838, 10, 2), (2904, 11, 1), (2933, 11, 3), (3019, 10, 5), (3051, 10, 0),
    (3183, 13, 0), (3197, 11, 2), (3303, 13, 3), (3338, 13, 1), (3371, 14, 1),
    (3400, 14, 3), (3533, 14, 2), (3576, 14, 0),
]  # fmt: skip


def golpes_de_la_demo(seed: int, seconds: float) -> list[tuple[int, int, int]]:
    """Los golpes de la demo, sin morir, como `(paso, enemigo, línea)`.

    Sin subir de nivel: la lista se grabó antes de que hubiera mano, y la mano detiene
    al mundo hasta que alguien elige. Con el arma de los tests: así, afinar el arma del
    balance no obliga a grabar la lista de nuevo."""
    sin_niveles = replace(
        BALANCE, weapon=POINT, experience=replace(BALANCE.experience, base=1e9)
    )
    world = World(sin_niveles, random.Random(seed), lethal=False)
    # Guardar a los enemigos, y no solo su `id`, evita que un muerto le preste su `id`
    # a uno nuevo.
    orden: dict[int, int] = {}
    vistos: list[Enemy] = []
    golpes = []
    for _ in range(round(seconds / STEP)):
        world.update(pilot_intent(world.steps))
        for enemy in world.enemies:
            if id(enemy) not in orden:
                orden[id(enemy)] = len(vistos)
                vistos.append(enemy)
        golpes += [
            (world.steps, orden[id(e.enemy)], e.edge)
            for e in world.events
            if isinstance(e, Hit)
        ]
    return golpes


def test_misma_semilla_mismos_golpes() -> None:
    # Escribir el punto con términos no cambia la partida (#95).
    assert golpes_de_la_demo(seed=1, seconds=60.0) == GOLPES_DE_LA_DEMO


def test_balance_trae_una_sola_funcion_base() -> None:
    # ADR 0033: el balance guarda el punto, y no un catálogo de armas con nombre.
    assert BALANCE.weapon.title == "Punto"
    check_weapons(BALANCE)


@pytest.mark.parametrize(
    ("cambio", "campo"),
    [
        # Valores imposibles: el arma no termina, no tiene unidades o no quita nada.
        ({"reach": 0.0}, "reach"),
        ({"tau": 0.0}, "tau"),
        ({"payload": replace(POINT.payload, lines=0)}, "payload.lines"),
        ({"lifetime": -1.0}, "lifetime"),
    ],
)
def test_rechaza_lo_que_no_se_puede_armar(
    cambio: dict[str, object], campo: str
) -> None:
    # Negativo: el balance solo puede pedir lo que el código sabe armar, y el error
    # nombra el campo. Así un dato no queda ignorado en silencio.
    arma = replace(POINT, **cambio)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match=rf"weapon\.{campo}"):
        check_weapons(replace(BALANCE, weapon=arma))


def test_rechaza_cadencia_sin_tiempo() -> None:
    arma = con_cadencia_y_avance(POINT, 0.0, 300.0)
    with pytest.raises(ValueError, match=r"weapon\.birth\.cadence\.seconds"):
        check_weapons(replace(BALANCE, weapon=arma))


def test_rechaza_una_base_que_no_termina() -> None:
    # Negativo (foco 4): sin avance y sin duración, la bala nunca llega al alcance.
    quieta = replace(POINT, path=())
    with pytest.raises(ValueError, match=r"weapon\.lifetime"):
        check_weapons(replace(BALANCE, weapon=quieta))


# --- El alcance y la duración (spec del catálogo) ---


def vida_en_pasos(spec: WeaponSpec) -> int:
    """En qué paso vence una bala de `spec` que nace en el origen hacia `+x`."""
    bullet = Bullet(Vector2(), Vector2(1, 0), spec)
    pasos = 0
    while not bullet.expired:
        bullet.step()
        pasos += 1
    return pasos


def test_alcance_es_distancia_a_donde_nacio() -> None:
    # 700 / 300 = 2,33 s = 140 pasos, igual que cuando se medía con el avance.
    assert vida_en_pasos(POINT) == 140


def test_vence_con_lo_primero() -> None:
    # Con 1 s de duración, vence a los 60 pasos, antes de llegar al alcance.
    assert vida_en_pasos(replace(POINT, lifetime=1.0)) == 60


def test_remaining_baja_de_1_a_0() -> None:
    bullet = Bullet(Vector2(), Vector2(1, 0), POINT)
    assert bullet.remaining == 1.0
    for _ in range(70):
        bullet.step()
    # A 350 de donde nació, la mitad del alcance.
    assert bullet.remaining == pytest.approx(0.5)
    for _ in range(70):
        bullet.step()
    assert bullet.remaining == pytest.approx(0.0)


def test_remaining_con_lifetime_mira_lo_que_queda_menos() -> None:
    # Borde: con 1 s, a los 0,5 s queda la mitad del tiempo y 0,79 del alcance.
    bullet = Bullet(Vector2(), Vector2(1, 0), replace(POINT, lifetime=1.0))
    for _ in range(30):
        bullet.step()
    assert bullet.remaining == pytest.approx(0.5)


# --- Nace, en el arma (grupo B del plan del catálogo) ---


def test_el_disparo_nace_donde_pego_el_anterior() -> None:
    # N13: después del golpe, el disparo siguiente nace junto al hexágono.
    salta = replace(
        SPEC,
        birth=replace(SPEC.birth, origin=LastHitOrigin(kind="last_hit", window=2.0)),
    )
    weapon = ProjectileWeapon(salta, 0)
    hexagono = enemigo(200, 0)
    for numero in range(COOLDOWN + 1):
        weapon.update(contexto(Vector2(), [hexagono], pasos=numero))
    origenes = [bullet.origin for bullet in weapon.bullets]
    assert origenes[-1].distance_to(hexagono.position) < HEXAGON.radius + 10


def test_paralela_dispara_dos_rieles() -> None:
    # N4: las dos balas van a `±d` por la normal, paralelas.
    rieles = replace(
        SPEC,
        birth=replace(
            SPEC.birth, copies=(ParallelCopy(kind="parallel", distance=10.0),)
        ),
    )
    weapon = ProjectileWeapon(rieles, 0)
    for _ in range(11):
        paso(weapon, Vector2(), [enemigo(10_000, 0)])
    ys = sorted(round(bullet.position.y, 9) for bullet in weapon.bullets)
    assert ys == [-10.0, 10.0]
    assert all(bullet.position.x == pytest.approx(100.0) for bullet in weapon.bullets)


def test_reflejo_invierte_la_normal() -> None:
    # N5: con una curva por la normal, la copia reflejada se curva al otro lado.
    curva = replace(
        SPEC,
        path=(
            *SPEC.path,
            AdvanceTerm(kind="advance", axis="normal", coefficients=(0.0, 0.0, 100.0)),
        ),
        birth=replace(SPEC.birth, copies=(MirrorCopy(kind="mirror"),)),
    )
    original = Bullet(Vector2(), Vector2(1, 0), curva)
    reflejada = Bullet(Vector2(), Vector2(1, 0), curva, mirrored=True)
    for _ in range(30):
        original.step()
        reflejada.step()
    assert original.position.y == pytest.approx(25.0)
    assert reflejada.position.y == pytest.approx(-25.0)
    assert reflejada.position.x == pytest.approx(original.position.x)


def test_reflejo_invierte_el_giro() -> None:
    # Borde (N5): la copia reflejada de una espiral gira al revés.
    espiral = replace(SPEC, path=(*SPEC.path, SpinTerm(kind="spin", omega=2.0)))
    original = Bullet(Vector2(), Vector2(1, 0), espiral)
    reflejada = Bullet(Vector2(), Vector2(1, 0), espiral, mirrored=True)
    for _ in range(30):
        original.step()
        reflejada.step()
    assert original.position.y > 0
    assert reflejada.position.y == pytest.approx(-original.position.y)


SIGUE = replace(SPEC, anchor=FollowAnchor(kind="follow"))


def test_follow_se_mueve_con_el_jugador() -> None:
    # V6: el origen de la trayectoria es el jugador de ahora.
    bullet = Bullet(Vector2(), Vector2(1, 0), SIGUE, anchor=Vector2())
    for numero in range(1, 11):
        bullet.step(anchor=Vector2(0, 5 * numero))
    assert bullet.position.x == pytest.approx(SPEED * 10 * STEP)
    assert bullet.position.y == pytest.approx(50.0)
    assert bullet.previous.y == pytest.approx(45.0)


def test_follow_con_jugador_quieto_es_birth() -> None:
    # Borde: sin moverte, es el punto de siempre.
    sigue = Bullet(Vector2(), Vector2(1, 0), SIGUE, anchor=Vector2())
    fija = Bullet(Vector2(), Vector2(1, 0), SPEC)
    for _ in range(10):
        sigue.step(anchor=Vector2())
        fija.step()
    assert sigue.position == fija.position


def test_birth_no_sigue_al_ancla() -> None:
    # Negativo: con `anchor: birth`, la bala no se mueve con el jugador.
    bullet = Bullet(Vector2(), Vector2(1, 0), SPEC, anchor=Vector2())
    bullet.step(anchor=Vector2(0, 100))
    assert bullet.position.y == 0


def test_base_con_ancla_enemy_se_rechaza() -> None:
    # Negativo: el ancla en el enemigo la pone `orbit` al pegar, no el balance.
    arma = replace(POINT, anchor=EnemyAnchor(kind="enemy"))
    with pytest.raises(ValueError, match=r"weapon\.anchor"):
        check_weapons(replace(BALANCE, weapon=arma))


# --- El modo integrado: persecución y carga (V10 y V11) ---


def con_termino(spec: WeaponSpec, termino: object) -> WeaponSpec:
    return replace(spec, path=(*spec.path, termino))


def guiada(spec: WeaponSpec, objetivo: Enemy | None = None) -> GuidedBullet:
    return GuidedBullet(Vector2(), Vector2(1, 0), spec, target=objetivo)


def test_persecucion_alcanza_al_que_gira() -> None:
    # V10: un hexágono da vueltas de radio 100 en torno a (300, 0), a 100 por segundo;
    # la bala lo persigue y le pega antes de 3 s.
    persigue = con_termino(POINT, PursuitTerm(kind="pursuit", turn=3.0))
    objetivo = enemigo(300, 100)
    bala = guiada(persigue, objetivo)
    for numero in range(1, 181):
        angulo = numero * STEP
        objetivo.previous = Vector2(objetivo.position)
        objetivo.position = Vector2(
            300 + 100 * math.sin(angulo), 100 * math.cos(angulo)
        )
        bala.step(context=contexto(Vector2(), [objetivo], numero))
        if objetivo.hit_by(bala.previous, bala.position) is not None:
            return
    pytest.fail("la bala no alcanzó al hexágono en 3 s")


def test_persecucion_cero_va_derecho() -> None:
    # Borde: sin giro máximo, la bala sigue su rumbo.
    persigue = con_termino(POINT, PursuitTerm(kind="pursuit", turn=0.0))
    bala = guiada(persigue, enemigo(0, 300))
    for numero in range(30):
        bala.step(context=contexto(Vector2(), [enemigo(0, 300)], numero))
    assert bala.position.y == pytest.approx(0.0)
    assert bala.position.x == pytest.approx(300 * 30 * STEP)


def test_persecucion_no_cambia_la_rapidez() -> None:
    # Decisión 4 de la spec: las fuerzas tuercen el rumbo; la rapidez la da el avance.
    persigue = con_termino(POINT, PursuitTerm(kind="pursuit", turn=3.0))
    objetivo = enemigo(0, 300)
    bala = guiada(persigue, objetivo)
    for numero in range(60):
        bala.step(context=contexto(Vector2(), [objetivo], numero))
        largo = bala.position.distance_to(bala.previous)
        assert largo == pytest.approx(300 * STEP, abs=1e-9)
    assert bala.position.y > 0


def test_si_su_enemigo_muere_sigue_al_mas_cercano() -> None:
    persigue = con_termino(POINT, PursuitTerm(kind="pursuit", turn=3.0))
    muerto, otro = enemigo(300, 0), enemigo(0, -300)
    for k in range(6):
        muerto.remove_edge(k)
    bala = guiada(persigue, muerto)
    for numero in range(30):
        bala.step(context=contexto(Vector2(), [muerto, otro], numero))
    assert bala.position.y < 0


CARGADO = replace(HEXAGON, charge_per_line=1.0)


def test_carga_contraria_se_tuerce_hacia_el_enemigo() -> None:
    # V11: una carga negativa siente la atracción de un hexágono de carga 6 y se le
    # acerca, sin acelerar.
    carga = con_termino(POINT, ChargeTerm(kind="charge", charge=-5.0))
    hexagono = Enemy(CARGADO, Vector2(150, 60))
    bala = guiada(carga)
    for numero in range(20):
        bala.step(context=contexto(Vector2(), [hexagono], numero))
        assert bala.position.distance_to(bala.previous) == pytest.approx(300 * STEP)
    assert bala.position.y > 1.0


def test_carga_cero_va_derecho() -> None:
    # Negativo.
    carga = con_termino(POINT, ChargeTerm(kind="charge", charge=0.0))
    hexagono = Enemy(CARGADO, Vector2(150, 60))
    bala = guiada(carga)
    for numero in range(20):
        bala.step(context=contexto(Vector2(), [hexagono], numero))
    assert bala.position.y == pytest.approx(0.0)


def test_el_arma_dispara_guiadas_si_persiguen() -> None:
    persigue = con_termino(SPEC, PursuitTerm(kind="pursuit", turn=3.0))
    weapon = ProjectileWeapon(persigue, 0)
    paso(weapon, Vector2(), [enemigo(300, 0)])
    [bala] = weapon.bullets
    assert isinstance(bala, GuidedBullet)


def test_el_radio_crece_con_la_edad() -> None:
    # V12: `s(t) = size + growth·t`.
    crece = replace(SPEC, payload=replace(SPEC.payload, size=2.0, growth=6.0))
    bala = Bullet(Vector2(), Vector2(1, 0), crece)
    for _ in range(30):
        bala.step()
    assert bala.size == pytest.approx(5.0)


def golpea_al_pasar(spec: WeaponSpec, enemigo_al_lado: Enemy) -> bool:
    """Si una bala de `spec` hacia `+x` le quita una línea a `enemigo_al_lado`."""
    bala = Bullet(Vector2(), Vector2(1, 0), spec)
    for _ in range(60):
        bala.step()
        if ProjectileWeapon._strike(bala, [enemigo_al_lado]) is not None:
            return True
    return False


def test_el_arma_pega_con_el_radio_de_la_bala() -> None:
    # La bala que crece pega a un hexágono que el punto deja pasar de largo: su punta
    # de abajo queda a 26 − 24 = 2 del camino.
    crece = replace(SPEC, payload=replace(SPEC.payload, growth=30.0))
    assert not golpea_al_pasar(SPEC, enemigo(300, 26))
    assert golpea_al_pasar(crece, enemigo(300, 26))


# --- El rastro (T6) ---

CON_RASTRO = replace(SPEC, trail=TrailSpec(gap=0.1, lifetime=0.5))


def puntos_del_rastro(weapon: ProjectileWeapon) -> list[Bullet]:
    return [bala for bala in weapon.bullets if bala.spec.path == ()]


def un_disparo(spec: WeaponSpec) -> ProjectileWeapon:
    """Un arma con una sola bala hacia `+x`, que no vuelve a disparar."""
    weapon = ProjectileWeapon(spec, 0)
    weapon.bullets.append(Bullet(Vector2(), Vector2(1, 0), spec))
    return weapon


def test_rastro_deja_un_punto_cada_gap() -> None:
    # Cada 0,1 s (6 pasos) queda un punto quieto; en 30 pasos, cinco.
    weapon = un_disparo(CON_RASTRO)
    for _ in range(30):
        paso(weapon, Vector2(), [])
    puntos = puntos_del_rastro(weapon)
    assert len(puntos) == 5
    assert [round(p.position.x) for p in puntos] == [60, 120, 180, 240, 300]


def test_punto_del_rastro_dura_su_lifetime() -> None:
    # El primero nace en el paso 6 y dura 0,5 s (30 pasos): en el paso 36 ya no está.
    weapon = un_disparo(CON_RASTRO)
    for _ in range(36):
        paso(weapon, Vector2(), [])
    assert round(puntos_del_rastro(weapon)[0].position.x) == 120


def test_enemigo_que_pasa_por_el_rastro_pierde_una_linea() -> None:
    # Un punto quieto del rastro: el hexágono le pasa por encima y pierde una línea.
    weapon = un_disparo(CON_RASTRO)
    for _ in range(6):
        paso(weapon, Vector2(), [])
    [punto] = puntos_del_rastro(weapon)
    weapon.bullets = [punto]
    # Baja a su rapidez, 120: su punta de abajo (a 24) cruza el punto en unos 13 pasos.
    # El jugador está lejos: lo que el arma dispare no llega.
    cruza = enemigo(60, 50)
    cruza.velocity = Vector2(0, -120)
    golpes: list[Event] = []
    for _ in range(40):
        cruza.step(Vector2())
        golpes += weapon.update(contexto(Vector2(5000, 0), [cruza]))
    assert sum(isinstance(e, Hit) for e in golpes) == 1
    assert punto not in weapon.bullets


def test_los_puntos_no_dejan_rastro() -> None:
    # Borde: un punto del rastro tiene `gap` 0.
    weapon = un_disparo(CON_RASTRO)
    for _ in range(12):
        paso(weapon, Vector2(), [])
    assert all(p.spec.trail.gap == 0 for p in puntos_del_rastro(weapon))
    assert len(puntos_del_rastro(weapon)) == 2


def test_un_punto_que_crece_alcanza_al_que_estaba_lejos() -> None:
    # Borde: el punto no se mueve, pero su radio sí crece. A 176 de la línea, la toca
    # recién cuando mide eso: buscar vecinos con su tamaño al nacer no la vería nunca.
    crece = replace(
        SPEC,
        payload=replace(SPEC.payload, size=0.0, growth=200.0),
        trail=TrailSpec(gap=0.1, lifetime=2.0),
    )
    weapon = un_disparo(crece)
    for _ in range(6):
        paso(weapon, Vector2(), [])
    weapon.bullets = puntos_del_rastro(weapon)
    lejos = enemigo(260, 0)
    golpes: list[Event] = []
    for _ in range(100):
        golpes += weapon.update(contexto(Vector2(5000, 0), [lejos]))
    assert sum(isinstance(e, Hit) for e in golpes) == 1


def test_gap_cero_no_deja_rastro() -> None:
    # Negativo.
    weapon = un_disparo(SPEC)
    for _ in range(30):
        paso(weapon, Vector2(), [])
    assert puntos_del_rastro(weapon) == []


def test_cn_suelta_n_balas_por_disparo() -> None:
    con_tres = replace(
        SPEC, birth=replace(SPEC.birth, spread=RotatedSpread(kind="rotated", count=3))
    )
    weapon = ProjectileWeapon(con_tres, 0)
    eventos = paso(weapon, Vector2(), [enemigo(500, 0)])
    assert len(weapon.bullets) == 3
    assert sum(isinstance(e, Shot) for e in eventos) == 1
