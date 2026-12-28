"""Tests de las partidas grabadas (P3, ADR 0030): se repiten exactas, valen solo para su
código y su balance, y dicen a qué σ se parece quien juega."""

import json
import random
from dataclasses import replace
from pathlib import Path

import pytest
from pygame.math import Vector2

from circlebh.balance import BALANCE
from circlebh.datafile import DataFileError
from circlebh.pilot import DodgingPilot
from circlebh.replay import (
    Recorder,
    Recording,
    closest_sigma,
    load_folder,
    load_recording,
    measure_recordings,
    replay,
    save_new,
    save_recording,
    survival_distance,
)
from circlebh.world.game import World

BARATO = replace(BALANCE, experience=replace(BALANCE.experience, base=0.2))
"""El balance de siempre, con niveles baratos: así una partida corta elige tarjetas."""


def estado(world: World) -> tuple[object, ...]:
    """Lo que tiene que calzar entre la partida y su repetición."""
    return (
        world.steps,
        tuple(world.player.position),
        world.level,
        world.taken,
        world.banished,
        [(tuple(e.position), tuple(e.edges)) for e in world.enemies],
        world.rng.getstate(),
    )


def jugar(seconds: float) -> tuple[World, Recording]:
    """Una partida de P1 que cambia una mano, saca una tarjeta y elige siempre la
    última, grabada mientras se juega."""
    world = World(BARATO, random.Random(7))
    recorder = Recorder(world, seed=7)
    pilot = DodgingPilot(0.3, random.Random(7))
    while world.steps < seconds * 60 and not world.game_over:
        if world.hand:
            if world.rerolls:
                recorder.act("reroll", 0)
            if world.banishes:
                recorder.act("banish", 0)
            recorder.act("choose", len(world.hand) - 1)
        intent = pilot(world)
        recorder.move(intent)
        world.update(intent)
    return world, recorder.recording()


def test_grabacion_repite_la_partida(tmp_path: Path) -> None:
    world, recording = jugar(50)
    assert [what for _, what, _ in recording.choices][:3] == [
        "reroll",
        "banish",
        "choose",
    ]
    path = tmp_path / "partida.json"
    save_recording(recording, path)
    copy = replay(load_recording(path), BARATO)
    assert estado(copy) == estado(world)


def test_grabar_dos_veces_la_misma_semilla_no_pisa_la_primera(tmp_path: Path) -> None:
    _, recording = jugar(1)
    folder = tmp_path / "grabaciones"
    first, second = save_new(recording, folder), save_new(recording, folder)
    assert first != second
    assert load_folder(folder) == [recording, recording]


def test_borrar_una_grabacion_no_hace_pisar_otra(tmp_path: Path) -> None:
    # Lo encontró la revisión: el nombre salía de contar, y al borrar la primera, la
    # siguiente caía sobre la segunda.
    _, recording = jugar(1)
    first, second = save_new(recording, tmp_path), save_new(recording, tmp_path)
    first.unlink()
    other = replace(recording, intents=())
    assert save_new(other, tmp_path) != second
    assert load_recording(second) == recording


def test_una_carpeta_sin_grabaciones_da_una_lista_vacia(tmp_path: Path) -> None:
    assert load_folder(tmp_path / "no-existe") == []


def test_una_grabacion_vacia_es_una_partida_sin_empezar() -> None:
    recording = Recorder(World(BARATO, random.Random(1)), seed=1).recording()
    assert replay(recording, BARATO).steps == 0


def test_rechaza_grabacion_de_otro_balance() -> None:
    _, recording = jugar(1)
    with pytest.raises(ValueError, match="balance"):
        replay(recording, BALANCE)


def test_rechaza_grabacion_de_otro_codigo() -> None:
    _, recording = jugar(1)
    with pytest.raises(ValueError, match="código"):
        replay(replace(recording, code="otro"), BARATO)


def test_rechaza_un_archivo_que_no_es_una_grabacion(tmp_path: Path) -> None:
    path = tmp_path / "otro.json"
    path.write_text(json.dumps({"seed": "siete"}), encoding="utf-8")
    with pytest.raises(DataFileError):
        load_recording(path)


def test_rechaza_una_accion_que_no_existe() -> None:
    _, recording = jugar(1)
    with pytest.raises(ValueError, match="volar"):
        replay(replace(recording, choices=((0, "volar", 0),)), BARATO)


def test_las_grabaciones_se_miden_como_las_del_piloto() -> None:
    world, recording = jugar(10)
    tally = measure_recordings([recording, recording], BARATO)
    assert tally.games == 2
    assert tally.lifetimes == pytest.approx((world.elapsed, world.elapsed))


def test_grabar_no_cambia_la_intencion() -> None:
    recorder = Recorder(World(BARATO, random.Random(1)), seed=1)
    recorder.move(Vector2(0.1, -0.7))
    [(x, y)] = recorder.recording().intents
    assert (x, y) == (0.1, -0.7)


# --- A qué σ se parece ---


def test_distancia_entre_supervivencias() -> None:
    assert survival_distance([10, 20, 30], [10, 20, 30]) == 0
    # Todos los de una mueren antes que el primero de la otra.
    assert survival_distance([1, 2], [10, 20]) == 1
    # A los 15 s, de la primera queda la mitad, y de la segunda, todos.
    assert survival_distance([10, 20], [20, 20]) == 0.5


def test_el_sigma_mas_parecido() -> None:
    lives = {0.2: [100.0, 120.0], 0.5: [60.0, 70.0], 1.2: [20.0, 30.0]}
    assert closest_sigma([62.0, 68.0], lives) == 0.5
    assert closest_sigma([300.0], lives) == 0.2


def test_sin_partidas_no_hay_sigma() -> None:
    with pytest.raises(ValueError, match="partida"):
        closest_sigma([], {0.2: [1.0]})
