"""Tests del progreso (ADR 0039): lo que se anota de una partida, lo que se guarda y los
hitos. Todo sale de los eventos del mundo, y nada cambia la partida."""

import json
import random
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from pygame.math import Vector2

from circlebh.balance import BALANCE, NoPrice
from circlebh.cli import parse_args
from circlebh.progress import (
    ENEMY_NOTES,
    HOME_REACH,
    MILESTONES,
    Progress,
    ProgressStore,
    RunLog,
    default_path,
    record,
)
from circlebh.scenes.app import App
from circlebh.settings import load_settings
from circlebh.world.cards import Offer
from circlebh.world.enemy import Enemy
from circlebh.world.events import (
    CardChosen,
    Death,
    Event,
    RingBroken,
    SectionStart,
    Spawn,
)
from circlebh.world.game import World

SECCIONES = BALANCE.director.sections
JEFE = next(i for i, s in enumerate(SECCIONES) if s.name == "jefe")


def mundo(seed: int = 1) -> World:
    return World(BALANCE, random.Random(seed))


def enemigo(name: str) -> Enemy:
    return Enemy(BALANCE.enemies[name], Vector2(300, 0))


def anotar(log: RunLog, world: World, *events: Event) -> None:
    """Hace que `log` lea un paso en que pasó `events`."""
    world.events = list(events)
    log.listen(world)


def con_precio(cuantas: int) -> list[str]:
    caras = [n for n, c in BALANCE.cards.items() if not isinstance(c.price, NoPrice)]
    return caras[:cuantas]


# --- Lo que se anota de una partida ---


def test_anota_lo_que_aparece_y_lo_que_muere() -> None:
    log, world = RunLog(), mundo()
    hexagono, cuadrado = enemigo("hexagon"), enemigo("square")
    anotar(log, world, Spawn(hexagono), Spawn(cuadrado))
    anotar(log, world, Death(hexagono))
    assert log.seen == {"hexagon", "square"}
    assert log.defeated == {"hexagon"}
    assert log.kills == 1


def test_las_lineas_sueltas_no_cuentan() -> None:
    # Borde: la línea que dona un médico es un cuerpo, no un tipo de enemigo.
    log, world = RunLog(), mundo()
    suelta = enemigo("stray_line")
    anotar(log, world, Spawn(suelta), Death(suelta))
    assert (log.seen, log.kills) == (set(), 0)


def test_anota_las_tarjetas_y_sus_precios() -> None:
    log, world = RunLog(), mundo()
    [cara] = con_precio(1)
    anotar(log, world, CardChosen(Offer("pierce", "f1", 1.0)))
    anotar(log, world, CardChosen(Offer(cara, "f1", 1.0)))
    assert log.cards == {"pierce", cara}
    assert log.priced == 1


def test_un_paso_sin_eventos_no_anota_nada() -> None:
    # Negativo.
    log = RunLog()
    anotar(log, mundo())
    assert log == RunLog()


def test_escuchar_no_cambia_la_partida() -> None:
    # Foco: el progreso lee al mundo y no saca números de su `Random`.
    solo, escuchado, log = mundo(5), mundo(5), RunLog()
    for paso in range(600):
        for world in (solo, escuchado):
            if world.hand:
                world.choose(0)
            world.update(Vector2(1, 0).rotate(paso))
        log.listen(escuchado)
    assert solo.rng.getstate() == escuchado.rng.getstate()
    assert [e.position for e in solo.enemies] == [e.position for e in escuchado.enemies]


# --- Los hitos ---


def cumplidos(log: RunLog, world: World, antes: Progress | None = None) -> set[str]:
    return set(record(antes or Progress(), log, world, seed=1).milestones)


def test_vencer_al_jefe() -> None:
    log, world = RunLog(), mundo()
    jefe = enemigo("boss")
    anotar(log, world, SectionStart(JEFE, SECCIONES[JEFE]), Spawn(jefe))
    assert "boss" not in cumplidos(log, world)
    anotar(log, world, Death(jefe))
    assert {"boss", "boss_clean"} <= cumplidos(log, world)


def test_jefe_con_un_anillo_perdido_no_es_limpio() -> None:
    # Borde: el anillo tiene que caer desde que aparece el jefe, no antes.
    log, world = RunLog(), mundo()
    jefe = enemigo("boss")
    anotar(log, world, RingBroken(2, jefe))
    anotar(log, world, Spawn(jefe))
    anotar(log, world, RingBroken(1, jefe))
    anotar(log, world, Death(jefe))
    assert "boss" in cumplidos(log, world)
    assert "boss_clean" not in cumplidos(log, world)


def test_volver_al_origen() -> None:
    log, world = RunLog(), mundo()
    anotar(log, world)
    # Estar en el origen al empezar no es volver.
    assert "home" not in cumplidos(log, world)
    world.player.position = Vector2(HOME_REACH + 1, 0)
    anotar(log, world)
    world.player.position = Vector2(3, -4)
    anotar(log, world)
    assert "home" in cumplidos(log, world)


def test_por_un_pelo_pide_durar_despues_del_ultimo_anillo() -> None:
    log, world = RunLog(), mundo()
    anotar(log, world, RingBroken(0, enemigo("hexagon")))
    assert "last_ring" not in cumplidos(log, world)
    world._steps = 60 * 60
    anotar(log, world)
    assert "last_ring" in cumplidos(log, world)


def test_por_un_pelo_se_corta_al_ganar_otro_anillo() -> None:
    # Negativo: con un anillo de nuevo, ya no es por un pelo.
    log, world = RunLog(), mundo()
    anotar(log, world, RingBroken(0, enemigo("hexagon")))
    world.take(Offer("ring", "", 1.0))
    world._steps = 60 * 60
    anotar(log, world)
    assert "last_ring" not in cumplidos(log, world)


def test_la_misma_semilla_otra_vez() -> None:
    log, world = RunLog(), mundo()
    primera = record(Progress(), log, world, seed=7)
    assert "rematch" not in primera.milestones
    assert "rematch" in record(primera, log, world, seed=7).milestones
    assert "rematch" not in record(primera, log, world, seed=8).milestones


def test_un_hito_no_se_pierde_ni_se_repite() -> None:
    log, world = RunLog(), mundo()
    anotar(log, world, Death(enemigo("boss")))
    una = record(Progress(), log, world, seed=1)
    otra = record(una, RunLog(), mundo(), seed=2)
    assert "boss" in otra.milestones
    assert len(otra.milestones) == len(set(otra.milestones))


def test_cada_hito_tiene_su_nombre_y_su_tipo() -> None:
    claves = [m.key for m in MILESTONES]
    assert len(claves) == len(set(claves))
    # ADR 0035: ningún tipo de BrainHex queda sin nada fuera de una partida.
    assert {m.player_type for m in MILESTONES} == {
        "seeker",
        "survivor",
        "daredevil",
        "mastermind",
        "conqueror",
        "socialiser",
        "achiever",
    }


def test_cada_enemigo_tiene_su_ficha() -> None:
    # Un tipo nuevo en el balance sin ficha dejaría un hueco en el cuaderno.
    assert set(ENEMY_NOTES) == set(BALANCE.enemies) - {"stray_line"}


# --- Lo que queda de todas las partidas ---


def test_junta_lo_mejor_de_cada_partida() -> None:
    world = mundo()
    log = RunLog()
    anotar(log, world, Spawn(enemigo("hexagon")), Death(enemigo("hexagon")))
    world._steps, world.level = 60 * 90, 7
    una = record(Progress(), log, world, seed=1)
    assert (una.games, una.best_seconds, una.best_level) == (1, 90.0, 7)

    corta = mundo()
    corta._steps, corta.level = 60 * 30, 9
    anotar(RunLog(), corta)
    dos = record(una, RunLog(), corta, seed=2)
    assert (dos.games, dos.best_seconds, dos.best_level) == (2, 90.0, 9)
    assert (dos.kills, dos.seen, dos.last_seed) == (1, ("hexagon",), 2)


# --- El archivo ---


def test_se_guarda_y_se_lee_igual(tmp_path: Path) -> None:
    store = ProgressStore(tmp_path / "progreso.json")
    guardado = replace(Progress(), games=3, best_seconds=12.5, seen=("square",))
    store.save(guardado)
    assert ProgressStore(tmp_path / "progreso.json").load() == guardado


def test_sin_archivo_parte_de_cero(tmp_path: Path) -> None:
    assert ProgressStore(tmp_path / "progreso.json").load() == Progress()


@pytest.mark.parametrize("texto", ["{", "[]", '{"version": 999}', '{"version": 1}'])
def test_un_archivo_roto_no_impide_jugar(tmp_path: Path, texto: str) -> None:
    # Negativo: se empieza de cero, y el viejo queda a mano.
    path = tmp_path / "progreso.json"
    path.write_text(texto, encoding="utf-8")
    store = ProgressStore(path)
    assert store.load() == Progress()
    assert (tmp_path / "progreso.json.roto").read_text(encoding="utf-8") == texto
    store.save(Progress())
    assert store.load() == Progress()


def test_un_archivo_que_no_es_texto_no_impide_jugar(tmp_path: Path) -> None:
    path = tmp_path / "progreso.json"
    path.write_bytes(b"\xff\xfe\x00")
    assert ProgressStore(path).load() == Progress()


def test_no_poder_escribir_no_corta_la_partida(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Negativo: una carpeta donde debería ir el archivo.
    path = tmp_path / "progreso.json"
    path.mkdir()
    ProgressStore(path).save(Progress())
    assert "progreso" in capsys.readouterr().err


def test_lo_que_no_se_pudo_leer_no_se_pisa(tmp_path: Path) -> None:
    # Lo encontró la revisión: un archivo sin permiso de lectura se tomaba por vacío, y
    # al terminar la partida se perdía todo lo guardado.
    path = tmp_path / "progreso.json"
    ProgressStore(path).save(replace(Progress(), games=50))
    path.chmod(0o000)
    store = ProgressStore(path)
    assert store.load() == Progress()
    store.save(replace(Progress(), games=1))
    path.chmod(0o600)
    assert ProgressStore(path).load().games == 50


def test_un_archivo_roto_que_no_se_puede_apartar_no_impide_jugar(
    tmp_path: Path,
) -> None:
    # Negativo: donde iría el `.roto` hay una carpeta, así que cambiarle el nombre falla.
    path = tmp_path / "progreso.json"
    path.write_text("{", encoding="utf-8")
    (tmp_path / "progreso.json.roto").mkdir()
    store = ProgressStore(path)
    assert store.load() == Progress()
    store.save(Progress())
    assert path.read_text(encoding="utf-8") == "{"


def test_sin_carpeta_de_datos_se_juega_sin_guardar(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Negativo: la carpeta de datos cuelga de un archivo, así que no se puede crear.
    # Fuera de Linux, SDL no lee `XDG_DATA_HOME`: ahí solo se ve que no lanza.
    archivo = tmp_path / "archivo"
    archivo.write_text("", encoding="utf-8")
    monkeypatch.setenv("XDG_DATA_HOME", str(archivo))
    assert default_path() is None or sys.platform != "linux"


def test_la_demo_no_lee_ni_escribe_el_progreso(tmp_path: Path) -> None:
    # La Confirmación del ADR 0039.
    path = tmp_path / "progreso.json"
    ProgressStore(path).save(replace(Progress(), games=5))
    antes = path.read_text(encoding="utf-8")
    settings = load_settings()
    settings = replace(settings, audio=replace(settings.audio, music=False))
    app = App(parse_args(["--demo", "--seed", "1"]), settings, ProgressStore(path))
    for _ in range(60):
        app.scene.step()
    app.close()
    assert app.progress.games == 0
    assert path.read_text(encoding="utf-8") == antes


def test_guardar_no_deja_archivos_a_medias(tmp_path: Path) -> None:
    store = ProgressStore(tmp_path / "progreso.json")
    store.save(Progress())
    assert [p.name for p in tmp_path.iterdir()] == ["progreso.json"]
    json.loads((tmp_path / "progreso.json").read_text(encoding="utf-8"))
