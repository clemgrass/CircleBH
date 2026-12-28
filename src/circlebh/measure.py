"""Medir el balance: qué pasa en cada sección cuando juega P1 (ADR 0030).

- **`Meter`** escucha una partida, paso a paso, y suma en un `Tally`. Sale de los eventos
  del mundo y del reloj, así que sirve igual si un tema cambia las reglas. Lo único que
  mira del plano es quién está cerca y cuántos hay.
- **`measure`** juega una partida por semilla y por σ, repartidas en procesos, y arma un
  `Report` que se escribe en Markdown y se compara con otro.
- **`save_world` y `load_world`** guardan una partida al llegar a una sección, para medir
  desde ahí sin jugar lo anterior.

Ningún nombre de sección está escrito aquí: salen del balance.
"""

import io
import json
import os
import pickle
import random
import statistics
from collections import deque
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field, fields, replace
from pathlib import Path

from pygame.math import Vector2

from circlebh.balance import Balance, NoPrice
from circlebh.datafile import dump, load
from circlebh.fingerprint import balance_hash, code_hash
from circlebh.pilot import DodgingPilot, choose_at_random
from circlebh.world.clock import STEP
from circlebh.world.events import (
    CardChosen,
    Death,
    Hit,
    LevelUp,
    PlayerDeath,
    Regrow,
    RingBroken,
    SectionStart,
    Shot,
    Spawn,
)
from circlebh.world.game import World

NEAR = 60.0
"""A menos de esto del borde del jugador, una amenaza está cerca."""
MINUTE = round(60 / STEP)
"""Los pasos de un minuto."""
REACH_GOAL = 0.5
"""Qué parte de las partidas debería llegar al último drop, que es el del jefe: la mayoría
(ADR 0030). El número exacto queda abierto: lo fija el autor jugando."""
CALM = 0.1
"""Las muertes por minuto que todavía son "casi 0", para la primera sección."""
SIGMA_LABEL = "P1, σ = "
"""Cómo se nombra en el informe lo que jugó el piloto, antes de su σ."""


# --- Lo que se cuenta ---


@dataclass
class SectionTally:
    """Lo que pasó en una sección, sumado entre partidas."""

    kind: str = "build"
    games: int = 0
    """Cuántas partidas llegaron."""
    deaths: int = 0
    rings: int = 0
    """Los anillos rotos."""
    steps: int = 0
    threat_in: float = 0.0
    lines_in: int = 0
    lines_out: int = 0
    """Las líneas que quitó el jugador."""
    regrown: int = 0
    shots: int = 0
    levels: int = 0
    close: int = 0
    """Cuántas veces una amenaza se acercó a menos de `NEAR`."""
    samples: int = 0
    alive: int = 0
    """Los vivos al empezar cada compás, sumados. Son `samples` compases."""
    clears: tuple[float, ...] = ()
    """En un drop, cuántos compases tardó en limpiarse cada vez."""
    stuck: tuple[float, ...] = ()
    """Los compases que llevaba un drop sin limpiarse cuando se acabó el tiempo."""

    @property
    def minutes(self) -> float:
        return self.steps / MINUTE

    @property
    def risk(self) -> float:
        """`h`: las muertes por minuto pasado aquí (Isaksen y Nealen, 2015)."""
        return self.per_minute(self.deaths)

    def per_minute(self, count: float) -> float:
        return count / self.minutes if self.steps else 0.0

    @property
    def longest_clear(self) -> float:
        return max((*self.clears, *self.stuck), default=0.0)


@dataclass
class EnemyTally:
    """Lo que pasó con un tipo de enemigo."""

    spawned: int = 0
    killed: int = 0
    lives: tuple[float, ...] = ()
    """Cuántos segundos vivió cada uno que mató el jugador."""


@dataclass
class CardTally:
    """Lo que pasó con una tarjeta, y en el tramo entre tomarla y la siguiente."""

    offered: int = 0
    chosen: int = 0
    steps: int = 0
    lines_out: int = 0
    threat_in: float = 0.0


@dataclass
class Tally:
    """Todo lo medido, de una partida o de varias sumadas."""

    games: int = 0
    sections: dict[str, SectionTally] = field(default_factory=dict)
    enemies: dict[str, EnemyTally] = field(default_factory=dict)
    cards: dict[str, CardTally] = field(default_factory=dict)
    lifetimes: tuple[float, ...] = ()
    """Los segundos que duró cada partida."""

    def add(self, other: Tally) -> None:
        """Suma las partidas de `other`."""
        self.games += other.games
        self.lifetimes += other.lifetimes
        _merge(self.sections, other.sections)
        _merge(self.enemies, other.enemies)
        _merge(self.cards, other.cards)

    def reach(self, section: str) -> float:
        """`S`: qué parte de las partidas llegó a `section`."""
        found = self.sections.get(section)
        return found.games / self.games if found and self.games else 0.0


def _merge[T: SectionTally | EnemyTally | CardTally](
    mine: dict[str, T], theirs: dict[str, T]
) -> None:
    """Suma campo a campo lo que tiene el mismo nombre. Un texto no se suma."""
    for name, tally in theirs.items():
        total = mine.setdefault(name, type(tally)())
        for f in fields(tally):
            value = getattr(tally, f.name)
            if not isinstance(value, str):
                value = getattr(total, f.name) + value
            setattr(total, f.name, value)


# --- Escuchar una partida ---


class Meter:
    """Escucha a `world`: hay que llamar a `listen` después de cada `update`."""

    def __init__(self, world: World) -> None:
        self.world = world
        self.tally = Tally(games=1)
        self.steps = 0
        director = world.director
        self._bar_steps = world.bar_seconds / STEP
        self._doubling = director.spec.endless.doubling
        self._section = director.section
        self._index = director.section_index
        self._entered = 0
        """El paso en que empezó la sección en curso."""
        self._last_kill = 0
        """El paso de la última muerte de la oleada en curso."""
        self._born: dict[int, int] = {}
        """El paso en que apareció cada enemigo, por su `id`. Se borra al morir."""
        self._near: dict[int, object] = {}
        """Las amenazas que ya están cerca. Guarda el objeto para que Python no le dé
        su `id` a otro."""
        self._card: CardTally | None = None
        self._offered: tuple[object, ...] = ()
        # Todas las secciones salen en el informe, en orden, aunque nadie las alcance.
        for section in director.spec.sections:
            if section.kind != "endless":
                self.tally.sections[section.name] = SectionTally(kind=section.kind)
        self._current = self._enter() if world.steps else SectionTally()

    def _enter(self) -> SectionTally:
        """La cuenta de la sección en curso. El infinito se parte en duplicaciones de
        su presupuesto, para ver si crece."""
        name = self._section.name
        if self._section.kind == "endless":
            bars = (self.steps - self._entered) / self._bar_steps
            name += f" +{int(bars // self._doubling * self._doubling)}"
        current = self.tally.sections.setdefault(
            name, SectionTally(kind=self._section.kind)
        )
        current.games = 1
        return current

    def listen(self) -> None:
        """Suma lo que pasó en el último paso."""
        world = self.world
        self.steps += 1
        for event in world.events:
            if isinstance(event, SectionStart):
                self._close_wave()
                self._section, self._index = event.section, event.index
                self._entered = self._last_kill = self.steps
                self._current = self._enter()
        if self._section.kind == "endless":
            self._current = self._enter()
        now = self._current
        now.steps += 1
        if self._card is not None:
            self._card.steps += 1
        for event in world.events:
            match event:
                case Spawn(enemy=enemy):
                    self._born[id(enemy)] = self.steps
                    threat, lines = enemy.spec.threat, len(enemy.edges)
                    now.threat_in += threat
                    now.lines_in += lines
                    if self._card is not None:
                        self._card.threat_in += threat
                    if name := world.name_of(enemy):
                        self._enemy(name).spawned += 1
                case Hit():
                    now.lines_out += 1
                    if self._card is not None:
                        self._card.lines_out += 1
                case Death(enemy=enemy):
                    born = self._born.pop(id(enemy), self.steps)
                    if enemy.wave == self._index:
                        self._last_kill = self.steps
                    if name := world.name_of(enemy):
                        kind = self._enemy(name)
                        kind.killed += 1
                        kind.lives += ((self.steps - born) * STEP,)
                case Regrow():
                    now.regrown += 1
                case Shot():
                    now.shots += 1
                case LevelUp():
                    now.levels += 1
                case RingBroken():
                    now.rings += 1
                case PlayerDeath():
                    now.deaths += 1
                case CardChosen(offer=offer):
                    self._card = self._card_of(offer.card)
                    self._card.chosen += 1
                case _:
                    pass
        if world.hand and world.hand != self._offered:
            for offer in world.hand:
                self._card_of(offer.card).offered += 1
        self._offered = world.hand
        self._count_near()
        if self.steps % round(self._bar_steps) == 1:
            now.samples += 1
            now.alive += len(world.enemies)

    def close(self) -> None:
        """Termina de medir. Un drop que seguía sin limpiarse queda anotado, salvo que
        el jugador haya muerto en él."""
        current = self._current
        if self._section.kind == "wave" and not current.deaths and self.steps:
            current.stuck += (self._bars(self.steps),)
        self.tally.lifetimes = (self.steps * STEP,)

    def _close_wave(self) -> None:
        """Al empezar otra sección, anota cuánto tardó en limpiarse el drop anterior."""
        if self._section.kind == "wave" and self._last_kill > self._entered:
            self._current.clears += (self._bars(self._last_kill),)

    def _bars(self, step: int) -> float:
        """Los compases desde que empezó la sección hasta `step`."""
        return (step - self._entered) / self._bar_steps

    def _enemy(self, name: str) -> EnemyTally:
        return self.tally.enemies.setdefault(name, EnemyTally())

    def _card_of(self, name: str) -> CardTally:
        return self.tally.cards.setdefault(name, CardTally())

    def _count_near(self) -> None:
        """Cuenta las amenazas que se acercaron en este paso y no estaban cerca."""
        world, here = self.world, self.world.player.position
        reach = world.player.radius + NEAR
        near: dict[int, object] = {}
        for enemy in world.enemies:
            limit = reach + enemy.radius
            if here.distance_squared_to(enemy.position) < limit * limit:
                near[id(enemy)] = enemy
        for bullet in world.enemy_bullets:
            if here.distance_squared_to(bullet.position) < reach * reach:
                near[id(bullet)] = bullet
        self._current.close += sum(key not in self._near for key in near)
        self._near = near


type Stop = Callable[[World], bool]


def _run(
    world: World, seed: int, sigma: float, seconds: float, stop: Stop | None = None
) -> Tally:
    """P1 juega `world` hasta morir, hasta `seconds` o hasta que `stop` lo diga."""
    chooser = random.Random(seed)
    pilot = DodgingPilot(sigma, chooser)
    meter = Meter(world)
    for _ in range(round(seconds / STEP)):
        if world.game_over or (stop is not None and stop(world)):
            break
        choose_at_random(world, chooser)
        world.update(pilot(world))
        meter.listen()
    meter.close()
    return meter.tally


# --- Muchas partidas ---


@dataclass(frozen=True)
class Report:
    """Lo medido, con lo que hace falta para saber si se puede comparar."""

    code: str
    balance: str
    seeds: tuple[int, ...]
    seconds: float
    """Cuánto dura cada partida como máximo."""
    tallies: dict[str, Tally]
    """Lo medido, por quién jugó: `P1, σ = 0.2` o tus partidas."""

    def to_markdown(self) -> str:
        """El informe entero, por σ y por sección, con la meta al lado."""
        made = f"Balance `{self.balance}`, código `{self.code}`."
        size = f"{len(self.seeds)} semillas por σ, hasta {self.seconds:.0f} s cada una."
        parts = ["# Medición del balance", f"{made} {size}"]
        for who, tally in self.tallies.items():
            parts += [f"## {who}", _summary(tally)]
            parts += [_sections_table(tally), _enemies_table(tally)]
            parts += [_cards_table(tally)]
        return "\n\n".join(part for part in parts if part) + "\n"


def measure(
    balance: Balance,
    seeds: Sequence[int],
    sigmas: Sequence[float],
    seconds: float = 600.0,
    workers: int | None = None,
    worlds: Sequence[Path] = (),
) -> Report:
    """Juega una partida por semilla y σ, y suma lo medido. Con `worlds`, cada semilla
    sigue una de esas partidas guardadas, en orden y dando la vuelta.

    El resultado no depende de cuántos procesos (`workers`) se usen."""
    if not seeds or not sigmas:
        raise ValueError("hace falta al menos una semilla y un σ")
    jobs = [
        (balance, seed, sigma, seconds, worlds[i % len(worlds)] if worlds else None)
        for sigma in sigmas
        for i, seed in enumerate(seeds)
    ]
    if workers == 1:
        tallies = [_play(job) for job in jobs]
    else:
        # Deja un núcleo libre: la máquina es de quien la usa.
        count = workers or max(1, (os.cpu_count() or 2) - 1)
        with ProcessPoolExecutor(count) as pool:
            tallies = list(pool.map(_play, jobs))
    totals = {f"{SIGMA_LABEL}{sigma}": Tally() for sigma in sigmas}
    for (_, _, sigma, _, _), tally in zip(jobs, tallies, strict=True):
        totals[f"{SIGMA_LABEL}{sigma}"].add(tally)
    return Report(code_hash(), balance_hash(balance), tuple(seeds), seconds, totals)


def _play(job: tuple[Balance, int, float, float, Path | None]) -> Tally:
    balance, seed, sigma, seconds, path = job
    if path is None:
        world = World(balance, random.Random(seed))
    else:
        world = load_world(path, balance)
    return _run(world, seed, sigma, seconds)


def arrive(
    balance: Balance, seed: int, sigma: float, section: str, seconds: float = 600.0
) -> World | None:
    """La partida de P1 justo al empezar `section`, o `None` si no llegó."""

    def there(world: World) -> bool:
        return world.steps > 0 and world.director.section.name == section

    world = World(balance, random.Random(seed))
    _run(world, seed, sigma, seconds, there)
    return world if there(world) and not world.game_over else None


# --- El informe ---


def _table(head: Sequence[str], rows: Iterable[Sequence[str]]) -> str:
    lines = [head, ["---"] * len(head), *rows]
    return "\n".join(f"| {' | '.join(line)} |" for line in lines)


def _summary(tally: Tally) -> str:
    lives = sorted(tally.lifetimes)
    text = f"{tally.games} partidas."
    if lives:
        text += (
            f" Duran {statistics.median(lives):.0f} s en la mediana, entre"
            f" {lives[0]:.0f} y {lives[-1]:.0f}."
        )
    return text


def goals(tally: Tally) -> dict[str, tuple[str, bool]]:
    """La meta de cada sección y si se cumple: la forma del riesgo del ADR 0030, leída
    del tipo y del orden de las secciones."""
    found: dict[str, tuple[str, bool]] = {}
    names = list(tally.sections)
    waves = [name for name in names if tally.sections[name].kind == "wave"]
    for i, name in enumerate(names):
        now = tally.sections[name]
        before = tally.sections[names[i - 1]] if i else None
        if before is None:
            found[name] = ("casi 0", now.risk <= CALM)
        elif now.kind == "wave" and name != waves[0]:
            last = tally.sections[waves[waves.index(name) - 1]]
            found[name] = ("más que el drop anterior", now.risk >= last.risk)
        elif now.kind == "wave":
            found[name] = ("más que la subida", now.risk >= before.risk)
        elif before.kind == "wave" and now.kind == "build":
            found[name] = ("baja", now.risk <= before.risk)
        else:
            found[name] = ("sube", now.risk >= before.risk)
    if waves:
        text, fine = found[waves[-1]]
        share = f"llega el {REACH_GOAL:.0%} o más"
        reached = tally.reach(waves[-1]) >= REACH_GOAL
        found[waves[-1]] = (f"{text}; {share}", fine and reached)
    return found


def _sections_table(tally: Tally) -> str:
    head = ["Sección", "Llegan (S)", "h, muertes/min", "Meta", "anillos/min"]
    head += ["amenaza/s", "líneas que entran/s", "líneas que quita/s", "puntería"]
    head += ["curadas/s", "vivos", "cerca/min", "niveles/min", "limpiar, compases"]
    rows = []
    meta = goals(tally)
    for name, s in tally.sections.items():
        per_second = s.per_minute(1) / 60
        text, fine = meta[name]
        row = [name, f"{tally.reach(name):.0%}", f"{s.risk:.2f}"]
        row += [f"{'✓' if fine else '✗'} {text}", f"{s.per_minute(s.rings):.2f}"]
        row += [f"{s.threat_in * per_second:.2f}", f"{s.lines_in * per_second:.2f}"]
        row += [f"{s.lines_out * per_second:.2f}"]
        row += [f"{s.lines_out / s.shots:.0%}" if s.shots else "—"]
        row += [f"{s.regrown * per_second:.2f}"]
        row += [f"{s.alive / s.samples:.0f}" if s.samples else "—"]
        row += [f"{s.per_minute(s.close):.0f}", f"{s.per_minute(s.levels):.2f}"]
        rows.append([*row, _clear_text(s)])
    return _table(head, rows)


def _clear_text(s: SectionTally) -> str:
    """Cuánto tarda un drop en limpiarse: la mediana, el peor y los que no terminaron."""
    if s.kind != "wave" or not (s.clears or s.stuck):
        return "—"
    text = f"peor {s.longest_clear:.0f}"
    if s.clears:
        text = f"mediana {statistics.median(s.clears):.0f}, {text}"
    return text + (f", {len(s.stuck)} sin limpiar" if s.stuck else "")


def _enemies_table(tally: Tally) -> str:
    if not tally.enemies:
        return ""
    rows = []
    for name, e in sorted(tally.enemies.items(), key=lambda item: -item[1].spawned):
        share = f"{e.killed / e.spawned:.0%}" if e.spawned else "—"
        life = f"{statistics.median(e.lives):.1f}" if e.lives else "—"
        rows.append([name, str(e.spawned), share, life])
    return _table(["Enemigo", "Aparecen", "Mueren", "Viven, mediana en s"], rows)


def _cards_table(tally: Tally) -> str:
    """Por tarjeta, las líneas que quita el jugador contra la amenaza que entra, en el
    tramo que va desde que se toma hasta la siguiente (ADR 0029)."""
    if not tally.cards:
        return ""
    rows = []
    for name, c in sorted(tally.cards.items(), key=lambda item: -item[1].chosen):
        seconds = c.steps * STEP
        out = f"{c.lines_out / seconds:.2f}" if seconds else "—"
        threat = f"{c.threat_in / seconds:.2f}" if seconds else "—"
        rows.append([name, str(c.offered), str(c.chosen), out, threat])
    head = ["Tarjeta", "Sale", "Se toma", "Líneas que quita/s", "Amenaza que entra/s"]
    return _table(head, rows)


def compare(before: Report, after: Report) -> str:
    """El antes y el después de cada sección, para los σ que tienen en común."""
    common = [who for who in before.tallies if who in after.tallies]
    if not common:
        raise ValueError("los informes no tienen ningún σ en común")
    parts = [f"# Antes `{before.balance}` y después `{after.balance}`"]
    for who in common:
        old, new = before.tallies[who], after.tallies[who]
        rows = []
        for name in dict.fromkeys([*old.sections, *new.sections]):
            a = old.sections.get(name, SectionTally())
            b = new.sections.get(name, SectionTally())
            pairs = [
                (f"{old.reach(name):.0%}", f"{new.reach(name):.0%}"),
                (f"{a.risk:.2f}", f"{b.risk:.2f}"),
                *(
                    (f"{a.per_minute(x):.1f}", f"{b.per_minute(y):.1f}")
                    for x, y in (
                        (a.threat_in, b.threat_in),
                        (a.lines_out, b.lines_out),
                        (a.close, b.close),
                        (a.levels, b.levels),
                    )
                ),
                (f"{a.longest_clear:.0f}", f"{b.longest_clear:.0f}"),
            ]
            rows.append([name, *(f"{x} → {y}" for x, y in pairs)])
        head = ["Sección", "Llegan (S)", "h, muertes/min", "amenaza/min"]
        head += ["líneas que quita/min", "cerca/min", "niveles/min", "peor limpieza"]
        parts += [f"## {who}", _table(head, rows)]
    return "\n\n".join(parts) + "\n"


def save_report(report: Report, path: Path) -> None:
    path.write_text(json.dumps(dump(report), ensure_ascii=False), encoding="utf-8")


def load_report(path: Path) -> Report:
    return load(Report, json.loads(path.read_text(encoding="utf-8")))


def without_card(balance: Balance, card: str) -> Balance:
    """`balance` sin la tarjeta `card`, para medir cuánto cambia `S` al prohibirla."""
    if card not in balance.cards:
        raise ValueError(f"no existe la tarjeta {card!r}")
    cards = {name: spec for name, spec in balance.cards.items() if name != card}
    return replace(balance, cards=cards)


def without_prices(balance: Balance) -> Balance:
    """`balance` con todas las tarjetas gratis, para medir qué cobran los precios."""
    free = {
        name: replace(spec, price=NoPrice("none"))
        for name, spec in balance.cards.items()
    }
    return replace(balance, cards=free)


# --- Guardar un mundo ---


def save_world(world: World, path: Path) -> None:
    """Guarda la partida entera, con su azar, para seguirla después. La primera línea
    dice con qué código y qué balance se hizo."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(_signature(world.balance) + pickle.dumps(world))


def load_world(path: Path, balance: Balance) -> World:
    """La partida guardada en `path`. Lanza `ValueError` si no la guardó esta
    herramienta, o si se hizo con otro código o con un balance distinto a `balance`."""
    header, _, data = path.read_bytes().partition(b"\n")
    parts = header.split()
    if len(parts) != 3 or parts[0] != b"circlebh":
        raise ValueError(f"{path}: no tiene la firma de esta herramienta")
    if parts[1] != code_hash().encode():
        raise ValueError(f"{path}: se guardó con otro código")
    if parts[2] != balance_hash(balance).encode():
        raise ValueError(f"{path}: se guardó con otro balance")
    world = _OnlyOurs(io.BytesIO(data)).load()
    if not isinstance(world, World):
        raise TypeError(f"{path}: no es una partida")
    return world


def _signature(balance: Balance) -> bytes:
    return f"circlebh {code_hash()} {balance_hash(balance)}\n".encode()


class _OnlyOurs(pickle.Unpickler):
    """Abre solo clases del juego, `Random`, `Vector2` y `deque`.

    Un pickle puede pedir cualquier función, así que la firma no basta: es texto que
    cualquiera copia. Aquí, lo que no está en la lista no se carga ni se ejecuta."""

    def find_class(self, module: str, name: str) -> object:
        known: dict[tuple[str, str], type] = {
            ("collections", "deque"): deque,
            ("random", "Random"): random.Random,
            ("pygame.math", "Vector2"): Vector2,
        }
        if (module, name) in known:
            return known[module, name]
        # Sin puntos: `circlebh.x` con el nombre `os.system` llegaría a otro módulo.
        if module.startswith("circlebh.") and "." not in name:
            found = super().find_class(module, name)
            if isinstance(found, type) and found.__module__ == module:
                return found
        raise ValueError(f"un mundo guardado no puede traer {module}.{name}")
