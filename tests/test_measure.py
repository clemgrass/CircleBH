"""Tests de la medición del balance (ADR 0030): qué cuenta, cómo suma partidas, y que solo
abra los mundos que guardó ella misma."""

import inspect
import os
import pickle
import random
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

import pytest
from pygame.math import Vector2

import circlebh.measure
from circlebh.balance import BALANCE
from circlebh.fingerprint import balance_hash, code_hash
from circlebh.measure import (
    NEAR,
    Meter,
    Report,
    SectionTally,
    Tally,
    arrive,
    compare,
    goals,
    load_report,
    load_world,
    measure,
    save_report,
    save_world,
)
from circlebh.pilot import DodgingPilot, choose_at_random
from circlebh.world.cards import Offer
from circlebh.world.enemy import Enemy
from circlebh.world.events import (
    CardChosen,
    Death,
    Event,
    Hit,
    LevelUp,
    PlayerDeath,
    SectionStart,
    Spawn,
)
from circlebh.world.game import World

SECTIONS = BALANCE.director.sections
BAR = 4 * 60 / BALANCE.director.bpm
"""Los segundos de un compás."""
WAVE = next(i for i, s in enumerate(SECTIONS) if s.kind == "wave")
ENDLESS = next(i for i, s in enumerate(SECTIONS) if s.kind == "endless")


def mundo() -> World:
    return World(BALANCE, random.Random(1))


def hexagono(at: Vector2 | None = None) -> Enemy:
    where = Vector2(5000, 0) if at is None else at
    return Enemy(BALANCE.enemies["hexagon"], where)


def escuchar(meter: Meter, events: Sequence[Event], seconds: float = 1 / 60) -> None:
    """El medidor oye `events` en un paso, y nada en los que siguen."""
    meter.world.events = list(events)
    meter.listen()
    meter.world.events = []
    for _ in range(round(seconds * 60) - 1):
        meter.listen()


# --- Lo que cuenta ---


def test_riesgo_por_seccion_desde_eventos() -> None:
    meter = Meter(mundo())
    escuchar(meter, [SectionStart(0, SECTIONS[0])], seconds=30)
    escuchar(meter, [SectionStart(1, SECTIONS[1])], seconds=20)
    escuchar(meter, [PlayerDeath(hexagono())])
    first = meter.tally.sections[SECTIONS[0].name]
    second = meter.tally.sections[SECTIONS[1].name]
    assert first.risk == 0
    # Una muerte en 20 s y un paso: casi 3 por minuto.
    assert second.risk == pytest.approx(3, rel=0.01)


def test_una_seccion_sin_tiempo_no_tiene_riesgo() -> None:
    assert SectionTally().risk == 0


def test_secciones_salen_del_balance() -> None:
    source = inspect.getsource(circlebh.measure)
    for section in SECTIONS:
        assert f'"{section.name}"' not in source


def test_lo_que_entra_y_lo_que_sale() -> None:
    meter = Meter(mundo())
    enemy = hexagono()
    escuchar(meter, [SectionStart(0, SECTIONS[0]), Spawn(enemy)], seconds=2)
    escuchar(meter, [Hit(enemy, 0), Hit(enemy, 1)])
    escuchar(meter, [Death(enemy), LevelUp(2)])
    section = meter.tally.sections[SECTIONS[0].name]
    assert section.threat_in == enemy.spec.threat
    assert (section.lines_in, section.lines_out, section.levels) == (6, 2, 1)
    hexagons = meter.tally.enemies["hexagon"]
    assert (hexagons.spawned, hexagons.killed) == (1, 1)
    # Nació en el paso 1 y murió en el 122.
    assert hexagons.lives == pytest.approx((121 / 60,))


def test_un_drop_se_mide_en_compases_hasta_su_ultima_muerte() -> None:
    meter = Meter(mundo())
    enemy = hexagono()
    enemy.wave = WAVE
    escuchar(meter, [SectionStart(WAVE, SECTIONS[WAVE]), Spawn(enemy)], 3 * BAR)
    escuchar(meter, [Death(enemy)], 5 * BAR)
    escuchar(meter, [SectionStart(WAVE + 1, SECTIONS[WAVE + 1])])
    wave = meter.tally.sections[SECTIONS[WAVE].name]
    assert wave.clears == pytest.approx((3.0,), abs=0.05)
    assert wave.stuck == ()


def test_un_drop_que_nunca_se_limpia_queda_anotado() -> None:
    meter = Meter(mundo())
    escuchar(meter, [SectionStart(WAVE, SECTIONS[WAVE])], 6 * BAR)
    meter.close()
    wave = meter.tally.sections[SECTIONS[WAVE].name]
    assert wave.clears == ()
    assert wave.stuck == pytest.approx((6.0,), abs=0.05)


def test_morir_en_un_drop_no_es_un_drop_pegado() -> None:
    meter = Meter(mundo())
    escuchar(meter, [SectionStart(WAVE, SECTIONS[WAVE])], BAR)
    escuchar(meter, [PlayerDeath(hexagono())])
    meter.close()
    assert meter.tally.sections[SECTIONS[WAVE].name].stuck == ()


def test_el_infinito_se_parte_en_duplicaciones() -> None:
    meter = Meter(mundo())
    section = SECTIONS[ENDLESS]
    doubling = BALANCE.director.endless.doubling
    escuchar(meter, [SectionStart(ENDLESS, section)], 2.5 * doubling * BAR)
    names = [name for name in meter.tally.sections if name.startswith(section.name)]
    assert len(names) == 3


def test_una_amenaza_cerca_cuenta_una_vez_hasta_que_se_aleja() -> None:
    world = mundo()
    meter = Meter(world)
    enemy = hexagono(Vector2(400, 0))
    world.enemies = [enemy]
    escuchar(meter, [SectionStart(0, SECTIONS[0])], seconds=1)
    section = meter.tally.sections[SECTIONS[0].name]
    assert section.close == 0
    near = Vector2(enemy.radius + world.player.radius + NEAR / 2, 0)
    for where in (near, Vector2(400, 0), near):
        enemy.position = where
        escuchar(meter, [], seconds=1)
    assert section.close == 2


def test_cada_tarjeta_mide_el_tramo_hasta_la_siguiente() -> None:
    meter = Meter(mundo())
    enemy = hexagono()
    first, second = list(BALANCE.cards)[:2]
    escuchar(meter, [SectionStart(0, SECTIONS[0]), Hit(enemy, 0)], seconds=5)
    escuchar(meter, [CardChosen(Offer(first, "f1", 1.0)), Hit(enemy, 1)], seconds=10)
    escuchar(meter, [CardChosen(Offer(second, "f1", 1.0))], seconds=1)
    card = meter.tally.cards[first]
    assert card.chosen == 1
    assert card.lines_out == 1
    assert card.steps == 600


# --- Sumar partidas ---


def test_sumar_partidas() -> None:
    one = Tally(games=1, sections={"a": SectionTally(games=1, deaths=1, steps=60)})
    two = Tally(
        games=1,
        sections={
            "a": SectionTally(games=1, steps=60, clears=(2.0,)),
            "b": SectionTally(games=1),
        },
    )
    one.add(two)
    assert one.games == 2
    assert one.sections["a"] == SectionTally(
        games=2, deaths=1, steps=120, clears=(2.0,)
    )
    assert one.reach("a") == 1
    assert one.reach("b") == 0.5
    assert one.reach("no está") == 0


def test_medir_dos_semillas_da_siempre_lo_mismo() -> None:
    una = measure(BALANCE, [1, 2], [0.4], seconds=8, workers=1)
    otra = measure(BALANCE, [1, 2], [0.4], seconds=8, workers=1)
    assert una == otra
    [tally] = una.tallies.values()
    assert tally.games == 2
    assert tally.sections[SECTIONS[0].name].games == 2


def test_las_secciones_que_nadie_alcanza_tambien_salen() -> None:
    # Sin esto, el último drop alcanzado pasaría por el del jefe.
    report = measure(BALANCE, [1], [0.4], seconds=2, workers=1)
    [tally] = report.tallies.values()
    names = [s.name for s in SECTIONS if s.kind != "endless"]
    assert [name for name in tally.sections if name in names] == names
    last_wave = [s.name for s in SECTIONS if s.kind == "wave"][-1]
    assert tally.reach(last_wave) == 0
    text, fine = goals(tally)[last_wave]
    assert "llega" in text
    assert not fine
    assert "llega" not in goals(tally)[SECTIONS[WAVE].name][0]


def test_medir_sin_semillas_falla() -> None:
    with pytest.raises(ValueError, match="semilla"):
        measure(BALANCE, [], [0.4], seconds=1, workers=1)


# --- El informe ---


def informe(deaths: int) -> Report:
    sections = {
        s.name: SectionTally(kind=s.kind, games=10, steps=36_000) for s in SECTIONS[:3]
    }
    sections[SECTIONS[1].name].deaths = deaths
    return Report("código", "balance", (1,), 60.0, {"0.2": Tally(10, sections)})


def test_el_informe_nombra_cada_seccion_y_su_meta() -> None:
    text = informe(deaths=5).to_markdown()
    for section in SECTIONS[:3]:
        assert section.name in text
    assert "0.50" in text  # 5 muertes en 10 min
    assert "Meta" in text


def test_comparar_pone_antes_y_despues() -> None:
    text = compare(informe(deaths=5), informe(deaths=2))
    assert "0.50 → 0.20" in text


def test_comparar_sin_un_error_en_comun_falla() -> None:
    other = replace(informe(2), tallies={"9.9": Tally()})
    with pytest.raises(ValueError, match="σ"):
        compare(informe(5), other)


def test_el_informe_se_guarda_y_se_lee(tmp_path: Path) -> None:
    report = measure(BALANCE, [3], [0.4], seconds=5, workers=1)
    save_report(report, tmp_path / "informe.json")
    assert load_report(tmp_path / "informe.json") == report


# --- Guardar un mundo ---


def seguir(world: World, seconds: float) -> list[tuple[str, tuple[float, ...]]]:
    """Los eventos de los próximos segundos, y dónde queda el jugador en cada uno."""
    pilot = DodgingPilot(0.3, random.Random(5))
    seen = []
    for _ in range(round(seconds * 60)):
        # Con la mano abierta, el mundo no avanza.
        choose_at_random(world, pilot.chooser)
        world.update(pilot(world))
        where = tuple(world.player.position)
        seen += [(type(event).__name__, where) for event in world.events]
    return seen


def test_guardar_y_retomar_da_los_mismos_eventos(tmp_path: Path) -> None:
    world = mundo()
    seguir(world, 15)
    save_world(world, tmp_path / "uno.mundo")
    copy = load_world(tmp_path / "uno.mundo", BALANCE)
    assert copy.steps == world.steps
    events = seguir(world, 5)
    assert events
    assert seguir(copy, 5) == events


def test_no_carga_un_pickle_ajeno(tmp_path: Path) -> None:
    # Un pickle puede traer una llamada a cualquier función. Esta crearía un archivo.
    trap = tmp_path / "trampa"

    class Evil:
        def __reduce__(self) -> tuple[object, tuple[str]]:
            return (os.mkdir, (str(trap),))

    header = f"circlebh {code_hash()} {balance_hash(BALANCE)}\n".encode()
    path = tmp_path / "ajeno.mundo"
    path.write_bytes(header + pickle.dumps(Evil()))
    with pytest.raises(ValueError, match="mkdir"):
        load_world(path, BALANCE)
    assert not trap.exists()


def test_no_carga_un_archivo_sin_firma(tmp_path: Path) -> None:
    path = tmp_path / "otro.mundo"
    path.write_bytes(pickle.dumps([1, 2, 3]))
    with pytest.raises(ValueError, match="firma"):
        load_world(path, BALANCE)


def test_no_carga_un_mundo_de_otro_balance(tmp_path: Path) -> None:
    path = tmp_path / "uno.mundo"
    save_world(mundo(), path)
    other = replace(BALANCE, player=replace(BALANCE.player, speed=1.0))
    with pytest.raises(ValueError, match="balance"):
        load_world(path, other)


def test_llegar_a_una_seccion() -> None:
    world = arrive(BALANCE, seed=2, sigma=0.3, section=SECTIONS[0].name, seconds=5)
    assert world is not None
    assert world.director.section_index == 0
    # En 5 s no se llega a la última.
    last = SECTIONS[-1].name
    assert arrive(BALANCE, seed=2, sigma=0.3, section=last, seconds=5) is None
