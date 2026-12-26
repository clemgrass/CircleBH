"""Las partidas grabadas (P3, ADR 0030): se guarda lo que hizo quien jugó, y el juego la
repite exacta, porque la misma semilla y la misma entrada dan la misma partida (ADR 0005).

Sirven para medir partidas de verdad con las mismas medidas que las del piloto, y para
saber a qué σ se parece quien juega. Valen solo para el código y el balance con que se
grabaron.
"""

import bisect
import itertools
import json
import random
from collections import deque
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from pygame.math import Vector2

from circlebh.balance import Balance
from circlebh.datafile import dump, load
from circlebh.fingerprint import balance_hash, code_hash
from circlebh.measure import Meter, Tally
from circlebh.world.game import World

RECORDINGS = Path(".capturas/grabaciones")
"""Dónde quedan las partidas que se juegan con `--record`."""


@dataclass(frozen=True)
class Recording:
    """Una partida: con esto se vuelve a jugar entera."""

    seed: int
    code: str
    balance: str
    intents: tuple[tuple[float, float], ...]
    """La intención de cada paso del mundo."""
    choices: tuple[tuple[int, str, int], ...]
    """Lo que se hizo en cada mano: el paso, `choose`, `reroll` o `banish`, y la
    tarjeta."""


class Recorder:
    """Anota una partida mientras se juega."""

    def __init__(self, world: World, seed: int) -> None:
        self.world = world
        self.seed = seed
        self._intents: list[tuple[float, float]] = []
        self._choices: list[tuple[int, str, int]] = []

    def move(self, intent: Vector2) -> None:
        """Anota la intención del paso que el mundo está por dar. Con una mano abierta,
        o terminada la partida, el mundo no da ninguno."""
        if not self.world.hand and not self.world.game_over:
            self._intents.append((intent.x, intent.y))

    def act(self, what: str, index: int) -> None:
        """Hace `what` con la mano, y lo anota."""
        self._choices.append((self.world.steps, what, index))
        act(self.world, what, index)

    def recording(self) -> Recording:
        """Lo grabado hasta ahora."""
        return Recording(
            seed=self.seed,
            code=code_hash(),
            balance=balance_hash(self.world.balance),
            intents=tuple(self._intents),
            choices=tuple(self._choices),
        )


def act(world: World, what: str, index: int) -> None:
    """Hace `what` con la mano de `world`: `choose`, `reroll` o `banish`."""
    match what:
        case "choose":
            world.choose(index)
        case "reroll":
            world.reroll()
        case "banish":
            world.banish(index)
        case _:
            raise ValueError(f"no se puede {what!r} con una mano")


def replay(recording: Recording, balance: Balance) -> World:
    """Vuelve a jugar `recording` y devuelve cómo termina."""
    *_, world = replay_steps(recording, balance)
    return world


def replay_steps(recording: Recording, balance: Balance) -> Iterator[World]:
    """Vuelve a jugar `recording`: entrega el mundo antes del primer paso y después de
    cada uno. Es siempre el mismo objeto.

    Lanza `ValueError` si se grabó con otro código o con otro balance: jugaría una
    partida parecida, y nadie lo notaría."""
    if recording.code != code_hash():
        raise ValueError("la partida se grabó con otro código")
    if recording.balance != balance_hash(balance):
        raise ValueError("la partida se grabó con otro balance")
    world = World(balance, random.Random(recording.seed))
    choices = deque(recording.choices)
    yield world
    for x, y in recording.intents:
        while choices and choices[0][0] == world.steps:
            _, what, index = choices.popleft()
            act(world, what, index)
        world.update(Vector2(x, y))
        yield world


def measure_recordings(recordings: Sequence[Recording], balance: Balance) -> Tally:
    """Las mismas medidas que las del piloto, sobre partidas grabadas."""
    total = Tally()
    for recording in recordings:
        steps = replay_steps(recording, balance)
        meter = Meter(next(steps))
        for _ in steps:
            meter.listen()
        meter.close()
        total.add(meter.tally)
    return total


def save_recording(recording: Recording, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dump(recording)), encoding="utf-8")


def load_recording(path: Path) -> Recording:
    """La grabación de `path`. Lanza `DataFileError` si no es una."""
    return load(Recording, json.loads(path.read_text(encoding="utf-8")))


def save_new(recording: Recording, folder: Path) -> Path:
    """Guarda `recording` en `folder` con un nombre que no pisa a otra: la semilla y el
    primer número libre."""
    path = next(
        path
        for n in itertools.count(1)
        if not (path := folder / f"{recording.seed}-{n}.json").exists()
    )
    save_recording(recording, path)
    return path


def load_folder(folder: Path) -> list[Recording]:
    """Las grabaciones de `folder`, en el orden de sus nombres. Vacía si no existe."""
    return [load_recording(path) for path in sorted(folder.glob("*.json"))]


# --- A qué σ se parece ---


def survival_distance(a: Sequence[float], b: Sequence[float]) -> float:
    """La mayor diferencia entre las dos curvas de supervivencia, de 0 a 1: el
    estadístico de Kolmogorov y Smirnov. `a` y `b` son cuánto duró cada partida."""
    one, two = sorted(a), sorted(b)
    return max(
        abs(
            bisect.bisect_right(one, t) / len(one)
            - bisect.bisect_right(two, t) / len(two)
        )
        for t in {*one, *two}
    )


def closest_sigma(
    lives: Sequence[float], by_sigma: Mapping[float, Sequence[float]]
) -> float:
    """El σ del piloto cuya supervivencia se parece más a `lives` (ADR 0030). Si dos
    empatan, el de duración media más cercana."""
    if not lives:
        raise ValueError("hace falta al menos una partida grabada")
    mean = sum(lives) / len(lives)

    def distance(sigma: float) -> tuple[float, float]:
        theirs = by_sigma[sigma]
        gap = abs(sum(theirs) / len(theirs) - mean)
        return survival_distance(lives, theirs), gap

    return min(by_sigma, key=distance)
