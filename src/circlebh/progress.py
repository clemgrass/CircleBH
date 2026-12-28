"""El progreso entre partidas: récords, lo que viste y los hitos (ADR 0039).

- **`RunLog`** anota una partida leyendo los eventos del mundo, como la medición
  (ADR 0030). No lo cambia ni saca números de su `Random`.
- **`Progress`** es lo que queda de todas, y `record` le suma una partida.
- **`ProgressStore`** lo guarda en un JSON. Un archivo roto no impide jugar.

Nada de esto hace más fuerte al jugador: la misma semilla da la misma partida.
"""

import json
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Literal

import pygame.system
from pygame.math import Vector2

from circlebh.balance import NestedShape, NoPrice
from circlebh.datafile import DataFileError, dump, load
from circlebh.world.clock import STEP
from circlebh.world.enemy import Enemy
from circlebh.world.events import CardChosen, Death, RingBroken, Spawn
from circlebh.world.game import World

VERSION = 1
"""La versión del archivo. Uno de otra versión se aparta, como uno roto."""

# Los umbrales de los hitos. Son metas para el jugador, no reglas del mundo: no van al
# balance.
FAR = 10_000.0
"""Qué tan lejos del origen hay que llegar para "Lejos del origen". Son 42 s en línea
recta: huir no alcanza, hay que querer ir."""
HOME_REACH = 2000.0
"""Qué tan lejos hay que haber estado para que volver al origen cuente."""
HOME_RADIUS = 20.0
"""A qué distancia del origen ya volviste: lo que mide el jugador, más o menos."""
LAST_RING_SECONDS = 60.0
"""Cuánto hay que durar sin anillos después de perder el último."""
LONG_RUN_SECONDS = 300.0
"""Lo que dura el tema: cinco minutos."""
ENDLESS_SECONDS = 60.0
"""Cuánto hay que durar en el infinito."""
PRICED_CARDS = 3
"""Cuántas tarjetas con precio hay que tomar en una partida."""
FULL_ARSENAL = 4
"""Las armas que caben (ADR 0033)."""
COMPOSED_CARDS = 5
"""Cuántas tarjetas hay que ponerle a una sola arma."""
TOTAL_KILLS = 1000
"""Cuántos eliminados hay que sumar entre todas las partidas."""

ENEMY_NOTES: dict[str, tuple[str, str]] = {
    "hexagon": (
        "Hexágono",
        "Viene directo hacia ti. Entre ellos se repelen como cargas iguales.",
    ),
    "square": (
        "Cuadrado",
        "Gira. Con una línea menos, gira en torno a su nuevo centro de masa.",
    ),
    "triangle": (
        "Triángulo",
        "Retrocede como un resorte y embiste hacia donde estás.",
    ),
    "pentagon": (
        "Pentágono",
        "Dispara mientras gira: cada punta dibuja una espiral de Arquímedes.",
    ),
    "octagon": (
        "Octágono",
        "Gira a tu alrededor a un radio fijo. Varios juntos son un cerco.",
    ),
    "magnet": (
        "Imán inverso",
        "Su carga atrae a los demás, y viaja con ellos como escudo.",
    ),
    "regenerator": (
        "Regenerador",
        "Recupera sus líneas y se las dona a los heridos.",
    ),
    "star": (
        "Estrella",
        "Un pentágono con sus diagonales. Si se juntan cinco, viene la roja.",
    ),
    "red_star": (
        "Gran estrella roja",
        "El pentagrama {5/2}, de un solo trazo. Te encierra: rompe una línea.",
    ),
    "circle": (
        "Círculo",
        "Cae hacia ti en una espiral logarítmica y reparte al enjambre.",
    ),
    "divider": (
        "Divisor",
        "Al perder su última línea, se parte en fragmentos.",
    ),
    "shard": (
        "Fragmento",
        "Lo que queda de un divisor. Avisa y embiste, como el triángulo.",
    ),
    "boss": (
        "El jefe",
        "Polígonos uno dentro de otro. Cada capa que se quiebra cambia su ataque.",
    ),
}
"""La ficha de cada enemigo en el cuaderno: su nombre y su idea. Las líneas sueltas no
tienen: son un pedazo de otro."""


@dataclass
class RunLog:
    """Lo que pasó en una partida, leído de los eventos del mundo."""

    seen: set[str] = field(default_factory=set)
    """Los enemigos que aparecieron, con su clave en el balance."""
    defeated: set[str] = field(default_factory=set)
    """Los que murieron al menos una vez."""
    kills: int = 0
    """Cuántos murieron, sin contar las líneas sueltas."""
    cards: set[str] = field(default_factory=set)
    """Las tarjetas que se tomaron."""
    priced: int = 0
    """Cuántas de las tomadas cobraron algo."""
    farthest: float = 0.0
    """Lo más lejos que estuvo el jugador del origen."""
    came_home: bool = False
    """Si volvió al origen después de alejarse `HOME_REACH`."""
    boss_defeated: bool = False
    boss_clean: bool = False
    """Si venció al jefe sin perder un anillo desde que apareció."""
    outlived: bool = False
    """Si duró `LAST_RING_SECONDS` después de perder el último anillo."""
    _rings_before_boss: int = 0
    _rings_broken: int = 0
    _bare_since: int | None = None
    """El paso en que perdió el último anillo, o `None` si le quedan o ganó otro."""

    def listen(self, world: World) -> None:
        """Lee el último paso de `world`. Se llama después de cada `update`."""
        for event in world.events:
            match event:
                case Spawn(enemy=enemy) if name := world.name_of(enemy):
                    self.seen.add(name)
                    if _is_boss(enemy):
                        self._rings_before_boss = self._rings_broken
                case Death(enemy=enemy) if name := world.name_of(enemy):
                    self.kills += 1
                    self.defeated.add(name)
                    if _is_boss(enemy):
                        self.boss_defeated = True
                        self.boss_clean |= self._rings_broken == self._rings_before_boss
                case CardChosen(offer=offer):
                    self.cards.add(offer.card)
                    price = world.balance.cards[offer.card].price
                    self.priced += not isinstance(price, NoPrice)
                case RingBroken(rings_left=left):
                    self._rings_broken += 1
                    self._bare_since = world.steps if left == 0 else None
        if world.player.rings > 0:
            self._bare_since = None
        if self._bare_since is not None:
            bare = (world.steps - self._bare_since) * STEP
            self.outlived |= bare >= LAST_RING_SECONDS
        distance = world.player.position.distance_to(Vector2())
        self.farthest = max(self.farthest, distance)
        if self.farthest >= HOME_REACH and distance <= HOME_RADIUS:
            self.came_home = True


def _is_boss(enemy: Enemy) -> bool:
    return isinstance(enemy.spec.shape, NestedShape)


@dataclass(frozen=True)
class Progress:
    """Lo que queda de todas las partidas. Es lo que se guarda."""

    version: int = VERSION
    games: int = 0
    kills: int = 0
    best_seconds: float = 0.0
    best_seed: int = -1
    """La semilla de la partida más larga, para retar a alguien. `-1`: no hay."""
    best_endless: float = 0.0
    best_level: int = 0
    last_seed: int = -1
    """La semilla de la última partida. `-1`: no hay."""
    seen: tuple[str, ...] = ()
    defeated: tuple[str, ...] = ()
    cards: tuple[str, ...] = ()
    milestones: tuple[str, ...] = ()
    """Los hitos cumplidos, en el orden en que se cumplieron."""


@dataclass(frozen=True)
class Finish:
    """Lo que mira un hito: la partida, y el progreso antes y después de sumarla."""

    log: RunLog
    world: World
    seed: int
    before: Progress
    after: Progress


type PlayerType = Literal[
    "seeker",
    "survivor",
    "daredevil",
    "mastermind",
    "conqueror",
    "socialiser",
    "achiever",
]
"""Los siete tipos de BrainHex (ADR 0035)."""


@dataclass(frozen=True)
class Milestone:
    """Una meta que se cumple una sola vez."""

    key: str
    title: str
    how: str
    """Qué hay que hacer, para el cuaderno."""
    player_type: PlayerType
    """Para quién se pensó. No se muestra."""
    reached: Callable[[Finish], bool]
    hidden: bool = False
    """Si el cuaderno calla cómo se cumple hasta que se cumple: lo que se descubre."""


MILESTONES: tuple[Milestone, ...] = (
    Milestone(
        "long_run",
        "El tema completo",
        "Dura cinco minutos en una partida.",
        "survivor",
        lambda f: f.world.elapsed >= LONG_RUN_SECONDS,
    ),
    Milestone(
        "last_ring",
        "Por un pelo",
        "Dura un minuto después de perder tu último anillo.",
        "survivor",
        lambda f: f.log.outlived,
    ),
    Milestone(
        "boss",
        "Hasta el centro",
        "Vence al jefe.",
        "conqueror",
        lambda f: f.log.boss_defeated,
    ),
    Milestone(
        "boss_clean",
        "Sin un rasguño",
        "Vence al jefe sin perder un anillo.",
        "conqueror",
        lambda f: f.log.boss_clean,
    ),
    Milestone(
        "endless",
        "t → ∞",
        "Dura un minuto en el infinito.",
        "conqueror",
        lambda f: f.world.endless_steps * STEP >= ENDLESS_SECONDS,
    ),
    Milestone(
        "stakes",
        "La apuesta",
        "Toma tres tarjetas con precio en una partida.",
        "daredevil",
        lambda f: f.log.priced >= PRICED_CARDS,
    ),
    Milestone(
        "stakes_boss",
        "Doble o nada",
        "Vence al jefe con tres tarjetas con precio.",
        "daredevil",
        lambda f: f.log.boss_defeated and f.log.priced >= PRICED_CARDS,
    ),
    Milestone(
        "arsenal",
        "Cuatro funciones",
        "Ten las cuatro armas a la vez.",
        "mastermind",
        lambda f: len(f.world.arsenal) >= FULL_ARSENAL,
    ),
    Milestone(
        "composed",
        "Función compuesta",
        "Ponle cinco tarjetas a una sola arma.",
        "mastermind",
        lambda f: max(map(len, f.world.taken.values()), default=0) >= COMPOSED_CARDS,
    ),
    Milestone(
        "far",
        "Lejos del origen",
        "Llega a 10 000 unidades del origen.",
        "seeker",
        lambda f: f.log.farthest >= FAR,
        hidden=True,
    ),
    Milestone(
        "home",
        "De vuelta en (0, 0)",
        "Aléjate 2000 unidades y vuelve al origen.",
        "seeker",
        lambda f: f.log.came_home,
        hidden=True,
    ),
    Milestone(
        "bestiary",
        "Todas las figuras",
        "Encuentra a cada enemigo.",
        "seeker",
        lambda f: set(ENEMY_NOTES) <= set(f.after.seen),
    ),
    Milestone(
        "all_defeated",
        "Sin líneas",
        "Elimina al menos uno de cada enemigo.",
        "achiever",
        lambda f: set(ENEMY_NOTES) <= set(f.after.defeated),
    ),
    Milestone(
        "all_cards",
        "Todas las ideas",
        "Toma cada tarjeta al menos una vez.",
        "achiever",
        lambda f: set(f.world.balance.cards) <= set(f.after.cards),
    ),
    Milestone(
        "thousand",
        "Mil figuras",
        "Elimina mil enemigos entre todas tus partidas.",
        "achiever",
        lambda f: f.after.kills >= TOTAL_KILLS,
    ),
    Milestone(
        "rematch",
        "La misma partida",
        "Juega dos veces seguidas la misma semilla.",
        "socialiser",
        lambda f: f.seed == f.before.last_seed,
    ),
)
"""Los hitos, en el orden del cuaderno."""


def record(progress: Progress, log: RunLog, world: World, seed: int) -> Progress:
    """`progress` con la partida de `world` sumada, y los hitos que cumplió.

    No cambia nada: sirve también para mirar, a mitad de partida, qué hitos ya se
    cumplieron."""
    longest = world.elapsed > progress.best_seconds
    after = replace(
        progress,
        games=progress.games + 1,
        kills=progress.kills + log.kills,
        best_seconds=max(progress.best_seconds, world.elapsed),
        best_seed=seed if longest else progress.best_seed,
        best_endless=max(progress.best_endless, world.endless_steps * STEP),
        best_level=max(progress.best_level, world.level),
        last_seed=seed,
        seen=_union(progress.seen, log.seen),
        defeated=_union(progress.defeated, log.defeated),
        cards=_union(progress.cards, log.cards),
    )
    finish = Finish(log, world, seed, progress, after)
    new = tuple(
        m.key
        for m in MILESTONES
        if m.key not in progress.milestones and m.reached(finish)
    )
    return replace(after, milestones=progress.milestones + new)


def _union(before: tuple[str, ...], new: set[str]) -> tuple[str, ...]:
    """Las dos juntas, sin repetir y en orden, para que el archivo no cambie solo."""
    return tuple(sorted({*before, *new}))


def default_path() -> Path | None:
    """Dónde se guarda: la carpeta de datos del usuario que da el sistema. `None` si el
    sistema no la puede crear: se juega igual, sin guardar."""
    try:
        folder = pygame.system.get_pref_path("circlebh", "circlebh")
    except pygame.error as error:
        _warn(f"no hay dónde guardar: {error}")
        return None
    return Path(folder) / "progreso.json"


class ProgressStore:
    """El archivo del progreso."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._untouchable = False
        """Si hay un archivo que no se pudo leer ni apartar: guardar lo perdería."""

    def load(self) -> Progress:
        """Lo guardado. Sin archivo, parte de cero. Si está roto o es de otra versión,
        también, y el viejo queda al lado con `.roto` al final. Si no se puede leer ni
        apartar, se juega sin guardar, para no pisarlo."""
        try:
            progress = load(Progress, json.loads(self.path.read_text("utf-8")))
            if progress.version != VERSION:
                raise DataFileError(
                    "version", f"se esperaba {VERSION}, llegó {progress.version}"
                )
        except FileNotFoundError:
            return Progress()
        except OSError as error:
            self._untouchable = True
            _warn(f"no se pudo leer {self.path}, y no se va a guardar: {error}")
            return Progress()
        except ValueError as error:
            # `JSONDecodeError`, `UnicodeDecodeError` y `DataFileError` son `ValueError`.
            broken = self.path.with_name(self.path.name + ".roto")
            try:
                self.path.replace(broken)
            except OSError as stuck:
                self._untouchable = True
                _warn(f"{self.path} no sirve, y no se va a guardar: {stuck}")
            else:
                _warn(f"{self.path} no sirve ({error}); queda como {broken.name}")
            return Progress()
        return progress

    def save(self, progress: Progress) -> None:
        """Guarda `progress`. Escribe al lado y después lo cambia de nombre: si algo se
        corta a la mitad, queda el archivo anterior. Si no se puede, avisa y sigue."""
        if self._untouchable:
            return
        partial = self.path.with_name(self.path.name + ".parcial")
        text = json.dumps(dump(progress), ensure_ascii=False, indent=2)
        try:
            partial.write_text(text + "\n", encoding="utf-8")
            os.replace(partial, self.path)
        except OSError as error:
            _warn(f"no se pudo guardar en {self.path}: {error}")
            partial.unlink(missing_ok=True)


def _warn(text: str) -> None:
    print(f"progreso: {text}", file=sys.stderr)
