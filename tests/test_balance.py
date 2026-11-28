"""Tests de la coordinación entre `balance.py` y `balance.json` (ADR 0004)."""

import importlib.util
import json
import shutil
from dataclasses import dataclass, replace
from pathlib import Path
from types import ModuleType

import pytest

import circlebh.balance
from circlebh.balance import (
    BALANCE,
    AdvanceTerm,
    Balance,
    CooldownCadence,
    CoulombSpec,
    PlayerSpec,
    SeekSpec,
)
from circlebh.balance_tools import (
    check,
    differences,
    export_json,
    import_json,
    load_json,
)
from circlebh.datafile import DataFileError, dump
from circlebh.world.clock import STEP

BALANCE_PY = Path(circlebh.balance.__file__)


def copia_de_balance_py(tmp_path: Path) -> Path:
    copia = tmp_path / "balance.py"
    shutil.copy(BALANCE_PY, copia)
    return copia


def con_jugador(speed: float, radius: float) -> Balance:
    """El balance real, con otro jugador: el resto no cambia entre los dos lados."""
    return replace(BALANCE, player=replace(BALANCE.player, speed=speed, radius=radius))


def json_con_jugador(player: dict[str, object]) -> str:
    """El JSON del balance real, con otro objeto `player`."""
    data = dump(BALANCE)
    assert isinstance(data, dict)
    return json.dumps(data | {"player": player})


def cargar_modulo(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location("balance_copia", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- El chequeo ---


def test_balance_real_calza() -> None:
    assert differences(BALANCE, load_json()) == []


def test_chequeo_real_sin_errores() -> None:
    assert check() == []


def test_diferencia_nombra_el_campo() -> None:
    en_python = con_jugador(speed=3.0, radius=12.0)
    en_json = con_jugador(speed=2.5, radius=12.0)
    assert differences(en_python, en_json) == [
        "player.speed: balance.py=3.0, balance.json=2.5"
    ]


def test_todas_las_diferencias_se_reportan() -> None:
    en_python = con_jugador(speed=3.0, radius=12.0)
    en_json = con_jugador(speed=2.5, radius=10.0)
    assert differences(en_python, en_json) == [
        "player.speed: balance.py=3.0, balance.json=2.5",
        "player.radius: balance.py=12.0, balance.json=10.0",
    ]


@dataclass(frozen=True)
class Roster:
    enemies: dict[str, PlayerSpec]


def test_una_entrada_que_solo_esta_en_un_lado() -> None:
    hexagono = PlayerSpec(speed=60.0, radius=20.0, charge=0.0)
    pentagono = PlayerSpec(speed=80.0, radius=16.0, charge=0.0)
    en_python = Roster(enemies={"hexagon": hexagono})
    en_json = Roster(enemies={"hexagon": hexagono, "pentagon": pentagono})
    assert differences(en_python, en_json) == [
        'enemies.pentagon: balance.py=(no está), balance.json={"speed": 80.0, "radius": 16.0, "charge": 0.0}'
    ]


def test_chequeo_nombra_el_campo_de_un_json_invalido(tmp_path: Path) -> None:
    roto = tmp_path / "balance.json"
    roto.write_text(
        json_con_jugador({"speed": True, "radius": 12.0, "charge": -14.0}),
        encoding="utf-8",
    )
    assert check(roto) == [
        "balance.json: player.speed: se esperaba un número, llegó true"
    ]


def json_con_arma(tmp_path: Path, cambio: dict[str, object]) -> Path:
    """Un `balance.json` como el real, con `cambio` sobre los campos de `weapon`."""
    data = dump(BALANCE)
    assert isinstance(data, dict)
    weapon = data["weapon"]
    assert isinstance(weapon, dict)
    weapon.update(cambio)
    path = tmp_path / "balance.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_aim_desconocido_nombra_su_campo(tmp_path: Path) -> None:
    # Negativo (Confirmación del ADR 0034): un `aim` que no se construye no carga, y el
    # error nombra su ruta. Apuntar con tu movimiento (N7) quedó fuera del catálogo.
    weapon = dump(BALANCE.weapon)
    assert isinstance(weapon, dict)
    birth = weapon["birth"]
    assert isinstance(birth, dict)
    roto = json_con_arma(tmp_path, {"birth": birth | {"aim": {"kind": "motion"}}})
    [linea] = check(roto)
    assert linea.startswith("balance.json: weapon.birth.aim.kind: se esperaba uno de")
    assert linea.endswith('llegó "motion"')


def test_el_punto_tiene_la_forma_por_momentos() -> None:
    # La función base del ADR 0034: un avance por `û` de grado 1, cada 0,6 s.
    assert BALANCE.weapon.path == (
        AdvanceTerm(kind="advance", axis="along", coefficients=(0.0, 300.0)),
    )
    assert BALANCE.weapon.birth.cadence == CooldownCadence(kind="cooldown", seconds=0.6)


def test_frame_ya_no_existe(tmp_path: Path) -> None:
    # Negativo: el marco polar desaparece como campo (ADR 0034).
    roto = json_con_arma(tmp_path, {"frame": "polar"})
    assert check(roto) == ["balance.json: weapon.frame: sobra el campo"]


def test_chequeo_con_un_json_que_no_es_json(tmp_path: Path) -> None:
    roto = tmp_path / "balance.json"
    roto.write_text('{"player": ', encoding="utf-8")
    [linea] = check(roto)
    assert linea.startswith("balance.json: no es JSON válido")


# --- Exportar e importar ---


def test_exportar_escribe_el_balance(tmp_path: Path) -> None:
    destino = tmp_path / "balance.json"
    export_json(destino)
    assert json.loads(destino.read_text(encoding="utf-8")) == {
        "player": {
            "speed": 240.0,
            "radius": 12.0,
            "charge": -14.0,
        },
        "charges": {
            "k": 171000.0,
            "cutoff": 150.0,
            "softening": 1.0,
            "player_softening": 24.0,
            "core_strength": 30000.0,
            "core_reach": 1.2,
            "core_exponent": 4.0,
        },
        "enemies": {
            "hexagon": {
                "shape": {"kind": "star_polygon", "vertices": 6, "steps": [1]},
                "radius": 24.0,
                "speed": 120.0,
                "friction": 2.0,
                "spin": 0.0,
                "anchored": False,
                "phantom": False,
                "solitary": False,
                "charge_per_line": 1.0,
                "mass_per_line": 1.0,
                "patterns": [{"kind": "seek", "strength": 240.0}, {"kind": "coulomb"}],
                "threat": 1.0,
                "actions": [],
                "split_into": "",
            },
            "square": {
                "shape": {"kind": "star_polygon", "vertices": 4, "steps": [1]},
                "radius": 20.0,
                "speed": 120.0,
                "friction": 2.0,
                "spin": 1.5,
                "anchored": False,
                "phantom": False,
                "solitary": False,
                "charge_per_line": 1.0,
                "mass_per_line": 1.0,
                "patterns": [{"kind": "seek", "strength": 240.0}, {"kind": "coulomb"}],
                "threat": 1.0,
                "actions": [],
                "split_into": "",
            },
            "triangle": {
                "shape": {"kind": "star_polygon", "vertices": 3, "steps": [1]},
                "radius": 14.0,
                "speed": 150.0,
                "friction": 3.0,
                "spin": 0.0,
                "anchored": False,
                "phantom": False,
                "solitary": False,
                "charge_per_line": 1.0,
                "mass_per_line": 1.0,
                "patterns": [
                    {
                        "kind": "orbit",
                        "radius": 280.0,
                        "stiffness": 4.0,
                        "tangential": 0.0,
                        "follow": False,
                    },
                    {"kind": "coulomb"},
                ],
                "threat": 1.5,
                "actions": [
                    {
                        "kind": "charge",
                        "watch_distance": 320.0,
                        "telegraph": 0.5,
                        "recoil": 14.0,
                        "speed": 720.0,
                        "duration": 0.8,
                        "cooldown": 2.0,
                        "turn_rate": 6.0,
                        "lead_chance": 0.1,
                        "lead_angle": 0.3,
                    }
                ],
                "split_into": "",
            },
            "pentagon": {
                "shape": {"kind": "star_polygon", "vertices": 5, "steps": [1]},
                "radius": 22.0,
                "speed": 100.0,
                "friction": 2.0,
                "spin": 1.0,
                "anchored": False,
                "phantom": False,
                "solitary": False,
                "charge_per_line": 1.0,
                "mass_per_line": 1.0,
                "patterns": [
                    {
                        "kind": "orbit",
                        "radius": 300.0,
                        "stiffness": 6.0,
                        "tangential": 0.0,
                        "follow": False,
                    },
                    {"kind": "coulomb"},
                ],
                "threat": 2.0,
                "actions": [
                    {
                        "kind": "volley",
                        "min_distance": 120.0,
                        "max_distance": 320.0,
                        "telegraph": 0.6,
                        "shots": 4,
                        "interval": 0.15,
                        "cooldown": 2.5,
                    }
                ],
                "split_into": "",
            },
            "octagon": {
                "shape": {"kind": "star_polygon", "vertices": 8, "steps": [1]},
                "radius": 26.0,
                "speed": 300.0,
                "friction": 4.0,
                "spin": 0.0,
                "anchored": False,
                "phantom": False,
                "solitary": False,
                "charge_per_line": 1.0,
                "mass_per_line": 1.0,
                "patterns": [
                    {
                        "kind": "orbit",
                        "radius": 200.0,
                        "stiffness": 12.0,
                        "tangential": 240.0,
                        "follow": True,
                    },
                    {"kind": "coulomb"},
                ],
                "threat": 1.5,
                "actions": [],
                "split_into": "",
            },
            "magnet": {
                "shape": {"kind": "star_polygon", "vertices": 6, "steps": [2]},
                "radius": 26.0,
                "speed": 120.0,
                "friction": 2.0,
                "spin": 0.0,
                "anchored": False,
                "phantom": False,
                "solitary": True,
                "charge_per_line": -2.0,
                "mass_per_line": 1.0,
                "patterns": [
                    {"kind": "seek", "strength": 240.0},
                    {"kind": "coulomb"},
                ],
                "threat": 2.0,
                "actions": [],
                "split_into": "",
            },
            "regenerator": {
                "shape": {"kind": "star_polygon", "vertices": 7, "steps": [3]},
                "radius": 24.0,
                "speed": 120.0,
                "friction": 2.0,
                "spin": 0.0,
                "anchored": False,
                "phantom": False,
                "solitary": True,
                "charge_per_line": 3.0,
                "mass_per_line": 1.0,
                "patterns": [
                    {
                        "kind": "orbit",
                        "radius": 300.0,
                        "stiffness": 6.0,
                        "tangential": 0.0,
                        "follow": False,
                    },
                    {"kind": "coulomb"},
                ],
                "threat": 3.0,
                "actions": [
                    {"kind": "regenerate", "interval": 2.0, "stray": "stray_line"}
                ],
                "split_into": "",
            },
            "stray_line": {
                "shape": {"kind": "segment"},
                "radius": 12.0,
                "speed": 200.0,
                "friction": 3.0,
                "spin": 0.0,
                "anchored": False,
                "phantom": False,
                "solitary": True,
                "charge_per_line": 0.2,
                "mass_per_line": 1.0,
                "patterns": [{"kind": "coulomb"}],
                "threat": 0.0,
                "actions": [{"kind": "deliver", "speed": 180.0}],
                "split_into": "",
            },
            "star": {
                "shape": {"kind": "star_polygon", "vertices": 5, "steps": [1, 2]},
                "radius": 40.0,
                "speed": 0.0,
                "friction": 0.0,
                "spin": 0.0,
                "anchored": True,
                "phantom": False,
                "solitary": True,
                "charge_per_line": 0.6,
                "mass_per_line": 1.0,
                "patterns": [],
                "threat": 2.0,
                "actions": [],
                "split_into": "",
            },
            "red_star": {
                "shape": {"kind": "star_polygon", "vertices": 5, "steps": [2]},
                "radius": 150.0,
                "speed": 0.0,
                "friction": 0.0,
                "spin": 0.0,
                "anchored": True,
                "phantom": True,
                "solitary": True,
                "charge_per_line": 0.0,
                "mass_per_line": 1.0,
                "patterns": [],
                "threat": 0.0,
                "actions": [],
                "split_into": "",
            },
            "circle": {
                "shape": {"kind": "circle"},
                "radius": 8.0,
                "speed": 0.0,
                "friction": 0.0,
                "spin": 0.0,
                "anchored": False,
                "phantom": False,
                "solitary": False,
                "charge_per_line": 60.0,
                "mass_per_line": 600.0,
                "patterns": [],
                "threat": 0.0,
                "actions": [
                    {
                        "kind": "spiral",
                        "angular_speed": 1.2,
                        "decay": 0.3,
                        "cross_speed": 360.0,
                        "carry_speed": 100.0,
                        "carry_radius": 250.0,
                    }
                ],
                "split_into": "",
            },
            "divider": {
                "shape": {"kind": "star_polygon", "vertices": 7, "steps": [1]},
                "radius": 36.0,
                "speed": 120.0,
                "friction": 2.0,
                "spin": 0.0,
                "anchored": False,
                "phantom": False,
                "solitary": False,
                "charge_per_line": 1.0,
                "mass_per_line": 1.0,
                "patterns": [{"kind": "seek", "strength": 240.0}, {"kind": "coulomb"}],
                "threat": 2.5,
                "actions": [],
                "split_into": "shard",
            },
            "shard": {
                "shape": {"kind": "star_polygon", "vertices": 3, "steps": [1]},
                "radius": 7.0,
                "speed": 150.0,
                "friction": 3.0,
                "spin": 0.0,
                "anchored": False,
                "phantom": False,
                "solitary": False,
                "charge_per_line": 1.0,
                "mass_per_line": 1.0,
                "patterns": [
                    {
                        "kind": "orbit",
                        "radius": 280.0,
                        "stiffness": 4.0,
                        "tangential": 0.0,
                        "follow": False,
                    },
                    {"kind": "coulomb"},
                ],
                "threat": 0.0,
                "actions": [
                    {
                        "kind": "charge",
                        "watch_distance": 320.0,
                        "telegraph": 0.5,
                        "recoil": 14.0,
                        "speed": 720.0,
                        "duration": 0.8,
                        "cooldown": 2.0,
                        "turn_rate": 6.0,
                        "lead_chance": 0.1,
                        "lead_angle": 0.3,
                    }
                ],
                "split_into": "",
            },
        },
        "spawning": {
            "distance": 800.0,
            "max_per_step": 4,
            "formation_gap": 20.0,
            "formation_size": [3, 6],
        },
        # El tema es largo; basta con que salga entero y en su lugar.
        "director": dump(BALANCE.director),
        "merge": {
            "enemy": "star",
            "count": 5,
            "into": "red_star",
            "beats": 3,
            "release": 1.5,
            "fade_beats": 1.0,
        },
        "critical_mass": {
            "enemy": "circle",
            "count": 30,
            "imbalance": 0.5,
            "cooldown_bars": 8.0,
        },
        "weapon": {
            "title": "Punto",
            "birth": {
                "aim": {"kind": "ranked", "order": "nearest"},
                "cadence": {"kind": "cooldown", "seconds": 0.6},
                "origin": {"kind": "player"},
                "spread": {"kind": "single"},
                "copies": [],
            },
            "path": [
                {"kind": "advance", "axis": "along", "coefficients": [0.0, 300.0]}
            ],
            "anchor": {"kind": "birth"},
            "hit": [],
            "end": {"kind": "vanish"},
            "trail": {"gap": 0.0, "lifetime": 2.0},
            "payload": {"size": 0.0, "growth": 0.0, "lines": 1},
            "reach": 700.0,
            "lifetime": 0.0,
            "tau": 0.5,
        },
        "enemy_bullet": {"speed": 330.0, "radius": 4.0},
        "regrow": {"fade": 0.4},
        "experience": {
            "charge": 3.0,
            "friction": 3.0,
            "base": 6.0,
            "exponent": 1.5,
        },
        "level_up": {
            "freeze_steps": 12,
            "hand_size": 3,
            "max_weapons": 4,
            "rerolls": 1,
            "banishes": 1,
        },
        "cards": {
            "point_speed": {
                "title": "Acelerar el punto",
                "symbol": "v × 1,25",
                "family": "knob",
                "weapons": [],
                "change": {
                    "kind": "knob",
                    "field": "path.advance.coefficients",
                    "op": "mul",
                    "values": [1.25],
                },
                "shape": False,
            },
            "point_cooldown": {
                "title": "Disparar más seguido",
                "symbol": "cooldown × 0,8",
                "family": "knob",
                "weapons": [],
                "change": {
                    "kind": "knob",
                    "field": "birth.cadence.seconds",
                    "op": "mul",
                    "values": [0.8],
                },
                "shape": False,
            },
            "player_speed": {
                "title": "Moverte más rápido",
                "symbol": "speed × 1,1",
                "family": "player",
                "weapons": [],
                "change": {
                    "kind": "player",
                    "field": "speed",
                    "op": "mul",
                    "values": [1.1],
                },
                "shape": False,
            },
            "player_radius": {
                "title": "Achicar tu círculo",
                "symbol": "r × 0,9",
                "family": "player",
                "weapons": [],
                "change": {
                    "kind": "player",
                    "field": "radius",
                    "op": "mul",
                    "values": [0.9],
                },
                "shape": False,
            },
            "player_charge": {
                "title": "Cargarte más",
                "symbol": "q × 1,25",
                "family": "player",
                "weapons": [],
                "change": {
                    "kind": "player",
                    "field": "charge",
                    "op": "mul",
                    "values": [1.25],
                },
                "shape": False,
            },
            "new_weapon": {
                "title": "Sumar otro punto",
                "symbol": "+ f",
                "family": "weapon",
                "weapons": [],
                "change": {"kind": "weapon"},
                "shape": True,
            },
        },
    }


def test_exportar_e_importar_ida_y_vuelta(tmp_path: Path) -> None:
    json_path = tmp_path / "balance.json"
    py_path = copia_de_balance_py(tmp_path)
    export_json(json_path)
    import_json(json_path, py_path)
    assert py_path.read_text(encoding="utf-8") == BALANCE_PY.read_text(encoding="utf-8")


def test_importar_cambia_solo_el_bloque_de_datos(tmp_path: Path) -> None:
    json_path = tmp_path / "balance.json"
    json_path.write_text(
        json_con_jugador({"speed": 300, "radius": 12.0, "charge": -14.0}),
        encoding="utf-8",
    )
    py_path = copia_de_balance_py(tmp_path)
    import_json(json_path, py_path)

    assert dump(cargar_modulo(py_path).BALANCE) == dump(
        con_jugador(speed=300.0, radius=12.0)
    )
    original = BALANCE_PY.read_text(encoding="utf-8")
    nuevo = py_path.read_text(encoding="utf-8")
    assert original.replace("speed=240.0", "speed=300.0") == nuevo


def test_importar_rechaza_un_campo_desconocido(tmp_path: Path) -> None:
    json_path = tmp_path / "balance.json"
    json_path.write_text(
        json_con_jugador(
            {
                "speed": 240.0,
                "radius": 12.0,
                "charge": -14.0,
                "color": "rojo",
            }
        ),
        encoding="utf-8",
    )
    py_path = copia_de_balance_py(tmp_path)
    with pytest.raises(DataFileError) as error:
        import_json(json_path, py_path)
    assert error.value.field == "player.color"
    assert py_path.read_text(encoding="utf-8") == BALANCE_PY.read_text(encoding="utf-8")


def test_importar_exige_las_marcas_del_bloque(tmp_path: Path) -> None:
    json_path = tmp_path / "balance.json"
    export_json(json_path)
    py_path = tmp_path / "balance.py"
    py_path.write_text("BALANCE = None\n", encoding="utf-8")
    with pytest.raises(ValueError, match="marcas"):
        import_json(json_path, py_path)
    assert py_path.read_text(encoding="utf-8") == "BALANCE = None\n"


# --- Cargas y patrones (ADR 0021) ---


def test_hexagono_declara_seek_y_coulomb() -> None:
    patterns = BALANCE.enemies["hexagon"].patterns
    assert [type(p) for p in patterns] == [SeekSpec, CoulombSpec]


@pytest.mark.parametrize("nombre", sorted(BALANCE.enemies))
def test_rapidez_terminal_de_seek_no_pasa_speed(nombre: str) -> None:
    # Coherencia: con roce, la rapidez terminal de seek es strength / friction. Si pasa
    # `speed`, el tope sería lo único que lo frena.
    enemy = BALANCE.enemies[nombre]
    for pattern in enemy.patterns:
        if isinstance(pattern, SeekSpec):
            assert pattern.strength / enemy.friction <= enemy.speed


@pytest.mark.parametrize("nombre", sorted(BALANCE.enemies))
def test_el_giro_cabe_en_la_cota_del_golpe(nombre: str) -> None:
    # Coherencia (ADR 0027): `hit_by` coincide con los subpasos para `|ω·dt| ≤ 0,1`
    # (`test_rigid.py`). Un giro más rápido queda fuera de lo verificado.
    assert abs(BALANCE.enemies[nombre].spin * STEP) <= 0.1


@pytest.mark.parametrize(
    # Un fantasma no entra al enjambre, así que no tiene núcleo para los demás.
    "nombre",
    sorted(n for n, spec in BALANCE.enemies.items() if not spec.phantom),
)
def test_el_nucleo_alcanza_antes_del_corte(nombre: str) -> None:
    # La grilla busca vecinos hasta `cutoff`: si el núcleo alcanzara más lejos, no lo vería.
    radius = BALANCE.enemies[nombre].radius
    assert BALANCE.charges.core_reach * 2 * radius < BALANCE.charges.cutoff
