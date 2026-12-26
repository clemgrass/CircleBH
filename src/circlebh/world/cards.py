"""La mano: las tarjetas que se ofrecen al subir de nivel (spec de la 0.3.0, "La mano",
y ADR 0029 y 0034).

Todo aquí es puro: recibe lo que tiene el jugador (`Loadout`) y devuelve lo que
tendría. Así el mundo, la vista previa de la tarjeta y los tests usan lo mismo.

Cada arma se rearma desde la base con las tarjetas que tomó, en un orden fijo, así que
las mismas tarjetas dan la misma arma en cualquier orden (spec del catálogo de mejoras,
decisión 6).
"""

import dataclasses
import random
import types
import typing
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from circlebh.balance import (
    AddChange,
    AdvanceTerm,
    AimSpec,
    AnchorSpec,
    Balance,
    CadenceSpec,
    CardSpec,
    CopySpec,
    EndSpec,
    EnemyAnchor,
    HarmonicTerm,
    HitSpec,
    KnobChange,
    LevelUpSpec,
    MirrorCopy,
    NewWeaponChange,
    OperatorChange,
    OriginSpec,
    PathTerm,
    PlayerChange,
    PlayerSpec,
    SetChange,
    SpreadSpec,
    StepAim,
    WeaponSpec,
)
from circlebh.world.terms import derive, has_normal_part, integrate

type WeaponChange = KnobChange | AddChange | SetChange | OperatorChange
"""Lo que cambia un arma que ya tienes."""

PATH_ORDER = ("advance", "harmonic", "spin", "drag", "pursuit", "charge")
"""El orden canónico de `path`, por `kind`."""

COPY_ORDER = ("parallel", "mirror")
"""El orden canónico de `birth.copies`: las paralelas antes que los reflejos."""

HIT_ORDER = ("push", "pierce", "bounce", "refract", "chain", "orbit", "split")
"""El orden fijo de `hit` (ADR 0034)."""

SLOTS: dict[str, object] = {
    "birth.aim": AimSpec,
    "birth.cadence": CadenceSpec,
    "birth.origin": OriginSpec,
    "birth.spread": SpreadSpec,
    "anchor": AnchorSpec,
    "end": EndSpec,
}
"""Dónde va cada valor único, por el tipo de su `kind`."""

LISTS: dict[str, object] = {"path": PathTerm, "birth.copies": CopySpec, "hit": HitSpec}
"""A qué lista va cada elemento, por el tipo de su `kind`."""


@dataclass(frozen=True)
class Offer:
    """Una tarjeta de la mano: cuál, para qué arma y con qué valor."""

    card: str
    """La clave de la tarjeta en `Balance.cards`."""

    weapon: str
    """El arma que cambia, como `"f2"`, o la que suma una tarjeta de arma nueva. `""` en
    las tarjetas del jugador."""

    value: float
    """El valor sorteado de la lista de la tarjeta. 0 en una sin valores."""


@dataclass(frozen=True)
class Loadout:
    """Lo que tiene el jugador, sin el mundo: lo que una tarjeta puede cambiar."""

    weapons: dict[str, WeaponSpec]
    """Sus armas ya armadas, de `"f1"` en adelante, en el orden en que llegaron."""

    taken: dict[str, tuple[Offer, ...]]
    """Las tarjetas que tomó cada arma, en el orden en que llegaron."""

    base: WeaponSpec
    """La función base: de ella se arma cada arma, y con ella parte una nueva."""

    player: PlayerSpec
    """Cómo es el jugador ahora."""

    rerolls: int
    """Cuántas veces puede cambiar la mano entera."""

    banishes: int
    """Cuántas tarjetas puede sacar todavía."""

    rings: int = 0
    """Los anillos que lleva puestos."""

    burst: int = 0
    """Cuántas veces tomó la tarjeta del reventón."""


def weapon_name(rank: int) -> str:
    """El nombre del arma de rango `rank`: `"f1"` para el 0, `"f2"` para el 1."""
    return f"f{rank + 1}"


# --- El rearmado ---


def build(
    base: WeaponSpec, taken: Sequence[Offer], cards: Mapping[str, CardSpec]
) -> WeaponSpec:
    """El arma que sale de `base` con las tarjetas `taken`, en un orden fijo que no
    depende de cuándo se tomó cada una:

    1. los `set`, que ponen valores únicos;
    2. los `add`, que suman elementos a las listas;
    3. los operadores, netos: `i` integrales y `d` derivadas integran `i − d` veces, o
       derivan `d − i`;
    4. las perillas, primero las que ponen, después las que suman y al final las que
       multiplican.

    La duración que piden las tarjetas, la mayor, se pone si la base no tiene. Las
    listas quedan en orden canónico.
    """
    changes = [(cards[offer.card].change, offer.value) for offer in taken]
    spec = base
    for change, value in changes:
        if isinstance(change, SetChange):
            spec = _put(spec, change, value)
    for change, value in changes:
        if isinstance(change, AddChange):
            spec = _add(spec, change, value)
    # Los avances se suman por eje antes de las perillas, para que una perilla que
    # suma no dependa de cuántos avances había.
    spec = canonical(spec)
    operators = [c for c, _ in changes if isinstance(c, OperatorChange)]
    net = sum(1 if c.operator == "integrate" else -1 for c in operators)
    for _ in range(abs(net)):
        spec = integrate(spec) if net > 0 else derive(spec)
    knobs = [(c, v) for c, v in changes if isinstance(c, KnobChange)]
    for op in ("set", "add", "mul"):
        for change, value in knobs:
            if change.op == op:
                spec = _change_path(spec, change.field.split("."), op, value)
    # La duración de un operador cuenta solo si queda una derivada neta: si `d/dt` e
    # `∫dt` se cancelan, no hay mina que necesite durar.
    lifetimes = [
        c.lifetime
        for c, _ in changes
        if isinstance(c, AddChange | SetChange)
        or (isinstance(c, OperatorChange) and net < 0)
    ]
    if spec.lifetime == 0 and lifetimes and max(lifetimes) > 0:
        spec = replace(spec, lifetime=max(lifetimes))
    return canonical(spec)


def canonical(spec: WeaponSpec) -> WeaponSpec:
    """`spec` con sus listas en orden canónico: `path` por `PATH_ORDER`, las copias por
    `COPY_ORDER` y `hit` por `HIT_ORDER`. Dentro de un mismo `kind`, por su `repr`,
    para que dos órdenes de las mismas tarjetas den el mismo `spec`.

    Los avances del mismo eje se suman en uno, y uno que queda en cero sale: dos curvas
    son una curva del doble, y dos que se anulan no dejan nada."""
    merged = _merge_advances(spec.path)
    path = tuple(sorted(merged, key=lambda e: (PATH_ORDER.index(e.kind), repr(e))))
    copies = tuple(
        sorted(spec.birth.copies, key=lambda e: (COPY_ORDER.index(e.kind), repr(e)))
    )
    hit = tuple(sorted(spec.hit, key=lambda e: (HIT_ORDER.index(e.kind), repr(e))))
    return replace(spec, path=path, hit=hit, birth=replace(spec.birth, copies=copies))


def _merge_advances(path: tuple[PathTerm, ...]) -> list[PathTerm]:
    """`path` con un solo avance por eje, la suma de los que había, coeficiente a
    coeficiente. Uno que suma cero en todo sale."""
    sums: dict[str, list[float]] = {}
    others: list[PathTerm] = []
    for term in path:
        if isinstance(term, AdvanceTerm):
            total = sums.setdefault(term.axis, [])
            total.extend([0.0] * (len(term.coefficients) - len(total)))
            for i, c in enumerate(term.coefficients):
                total[i] += c
        else:
            others.append(term)
    advances: list[PathTerm] = [
        AdvanceTerm(kind="advance", axis=axis, coefficients=_trimmed(total))  # type: ignore[arg-type]
        for axis, total in sums.items()
        if any(total)
    ]
    return advances + others


def _trimmed(coefficients: list[float]) -> tuple[float, ...]:
    """Sin los ceros del final."""
    end = len(coefficients)
    while end and coefficients[end - 1] == 0:
        end -= 1
    return tuple(coefficients[:end])


def _put(spec: WeaponSpec, change: SetChange, value: float) -> WeaponSpec:
    """`spec` con el valor único de `change` en su campo."""
    chosen = _with_field(change.value, change.field, value)
    return _set_path(spec, _slot_of(chosen), chosen)


def _add(spec: WeaponSpec, change: AddChange, value: float) -> WeaponSpec:
    """`spec` con los elementos de `change` al final de sus listas.

    El valor por semilla reemplaza `field` solo en los elementos que lo tienen igual
    que el primero de la plantilla: en el rizo, la `k` de sus dos armónicos que giran,
    y no el 0 de su constante."""
    shared = _field_value(change.elements, change.field)
    for element in change.elements:
        same = _field_value((element,), change.field) == shared
        added = _with_field(element, change.field, value) if same else element
        where = _list_of(added)
        spec = _set_path(spec, where, (*_get_path(spec, where), added))
    return spec


def _field_value(elements: Sequence[object], field: str) -> object:
    """El número `field` del primero de `elements` que lo tiene, o `None`."""
    name, index = _split_index(field)
    for element in elements:
        if name and hasattr(element, name):
            current = getattr(element, name)
            if index is None:
                return current
            return current[index] if index < len(current) else None
    return None


def _with_field[T](element: T, field: str, value: float) -> T:
    """`element` con su número `field` puesto en `value`, si lo tiene. Un entero queda
    entero, redondeado. `field` puede nombrar un número de una lista, como
    `coefficients[2]`: el bumerán y la curva sortean solo su `c₂`."""
    name, index = _split_index(field)
    if not name or not hasattr(element, name):
        return element
    current = getattr(element, name)
    if index is None:
        new = _operate(current, "set", value)
    elif index < len(current):
        new = (*current[:index], float(value), *current[index + 1 :])
    else:
        return element
    return replace(element, **{name: new})  # type: ignore[type-var]


def _split_index(field: str) -> tuple[str, int | None]:
    """`"coefficients[2]"` → `("coefficients", 2)`; `"k"` → `("k", None)`."""
    name, bracket, rest = field.partition("[")
    if not bracket:
        return field, None
    return name, int(rest.rstrip("]"))


def _field_fits(element: object, field: str) -> bool:
    """Si `field` nombra un número de `element`, o uno de sus listas de números."""
    name, index = _split_index(field)
    if index is None:
        return _is_number_path(type(element), [name])
    values = getattr(element, name, None)
    return isinstance(values, tuple) and index < len(values)


def _slot_of(value: object) -> str:
    """En qué campo va un valor único, por su tipo."""
    return next(s for s, alias in SLOTS.items() if isinstance(value, _members(alias)))


def _list_of(element: object) -> str:
    """A qué lista va un elemento, por su tipo."""
    return next(s for s, alias in LISTS.items() if isinstance(element, _members(alias)))


def _members(alias: object) -> tuple[type, ...]:
    """Las clases de un alias `type X = A | B`, o de `type X = A`."""
    value = alias.__value__ if isinstance(alias, typing.TypeAliasType) else alias
    if typing.get_origin(value) is types.UnionType:
        return typing.get_args(value)
    assert isinstance(value, type)
    return (value,)


def _get_path(obj: object, path: str) -> typing.Any:
    for name in path.split("."):
        obj = getattr(obj, name)
    return obj


def _set_path[T](obj: T, path: str, value: object) -> T:
    name, _, rest = path.partition(".")
    new = _set_path(getattr(obj, name), rest, value) if rest else value
    return replace(obj, **{name: new})  # type: ignore[type-var]


# --- La clase de forma (#106) ---


def shape_class(spec: WeaponSpec) -> tuple[object, ...]:
    """La clase de forma de un arma: lo que cambia cómo se ve y no solo cuánto.

    Entran el `kind` de cada valor único, el `count` del reparto, los `kind` de las
    copias, cada término del camino con su eje, el grado de cada avance y la `k` de cada
    armónico, el `kind` del ancla, de cada reacción y del final, y si deja rastro.
    Quedan fuera los números que solo escalan: rapidez, amplitud, `Ω`, cooldown, tamaño,
    alcance, duración y los `count` de las reacciones (spec del catálogo de mejoras).
    """
    birth = spec.birth
    spread = birth.spread
    path = tuple(sorted(_term_shape(term) for term in spec.path))
    return (
        birth.aim.kind,
        birth.cadence.kind,
        birth.origin.kind,
        (spread.kind, getattr(spread, "count", 1)),
        tuple(sorted(copy.kind for copy in birth.copies)),
        path,
        spec.anchor.kind,
        tuple(reaction.kind for reaction in spec.hit),
        spec.end.kind,
        spec.trail.gap > 0,
    )


def _term_shape(term: PathTerm) -> tuple[str, str, float]:
    """Lo que un término aporta a la forma: su `kind`, su eje y su grado o su `k`."""
    match term:
        case AdvanceTerm(axis=axis, coefficients=coefficients):
            degree = max((i for i, c in enumerate(coefficients) if c), default=-1)
            return ("advance", axis, float(degree))
        case HarmonicTerm(axis=axis, k=k):
            return ("harmonic", axis, k)
    return (term.kind, "", 0.0)


def loadout_shape(state: Loadout) -> tuple[tuple[object, ...], ...]:
    """La clase de forma de lo que tienes: la de cada arma, en orden. Sumar un arma
    también la cambia."""
    return tuple(shape_class(spec) for spec in state.weapons.values())


def _changes_shape(
    outcomes: list[tuple[float, Loadout]], before: tuple[tuple[object, ...], ...]
) -> bool:
    """Si alguno de los resultados con efecto de un par cambia la clase de forma, que
    era `before`."""
    return any(loadout_shape(after) != before for _, after in outcomes)


# --- Lo que se ofrece ---


def available(
    state: Loadout,
    cards: Mapping[str, CardSpec],
    spec: LevelUpSpec,
    banished: set[str],
) -> list[tuple[str, str]]:
    """Los pares (tarjeta, arma) que tienen efecto sobre `state`, en el orden de `cards`
    y de las armas. Una tarjeta del jugador va con el arma `""`, y una de arma nueva,
    con la `fₖ` que suma. No entran las sacadas con banish."""
    return list(_choices(state, cards, spec, banished))


def _choices(
    state: Loadout,
    cards: Mapping[str, CardSpec],
    spec: LevelUpSpec,
    banished: set[str],
) -> dict[tuple[str, str], list[tuple[float, Loadout]]]:
    """Cada par (tarjeta, arma) con efecto, con sus valores con efecto y lo que el
    jugador tendría con cada uno. Se calcula una vez por reparto, y cada valor rearma
    su arma una sola vez: con cuatro armas son cientos de rearmados."""
    current = {
        name: build(state.base, state.taken[name], cards) for name in state.weapons
    }
    choices: dict[tuple[str, str], list[tuple[float, Loadout]]] = {}
    for name, card in cards.items():
        if name in banished:
            continue
        for target in _targets(card, state, spec):
            outcomes = _outcomes(name, target, state, cards, current)
            if outcomes:
                choices[(name, target)] = outcomes
    return choices


def deal(
    state: Loadout,
    cards: Mapping[str, CardSpec],
    spec: LevelUpSpec,
    banished: set[str],
    rng: random.Random,
) -> tuple[Offer, ...]:
    """Reparte una mano de `spec.hand_size` pares distintos con efecto, con `rng`.

    Si alguno cambia la clase de forma, al menos uno de la mano también: ese se sortea
    primero, entre los de forma. Con menos pares que `hand_size`, trae los que haya, y
    sin ninguno, la mano queda vacía. El valor de cada tarjeta se sortea entre los de su
    lista que tienen efecto.
    """
    choices = _choices(state, cards, spec, banished)
    pairs = list(choices)
    before = loadout_shape(state)
    shaped = [
        pair for pair, outcomes in choices.items() if _changes_shape(outcomes, before)
    ]
    hand: list[tuple[str, str]] = []
    if shaped:
        hand.append(rng.choice(shaped))
    rest = [pair for pair in pairs if pair not in hand]
    hand += rng.sample(rest, min(spec.hand_size - len(hand), len(rest)))
    rng.shuffle(hand)
    return tuple(
        Offer(name, target, rng.choice([value for value, _ in choices[(name, target)]]))
        for name, target in hand
    )


def apply(offer: Offer, state: Loadout, cards: Mapping[str, CardSpec]) -> Loadout:
    """Lo que tendría el jugador después de elegir `offer`. Un arma nueva parte igual a
    la base, aunque `f₁` ya esté mejorada (ADR 0033)."""
    change = cards[offer.card].change
    match change:
        case NewWeaponChange():
            return replace(
                state,
                weapons=state.weapons | {offer.weapon: state.base},
                taken=state.taken | {offer.weapon: ()},
            )
        case PlayerChange():
            return _improve_player(offer, state, change)
        case _:
            taken = (*state.taken[offer.weapon], offer)
            weapon = build(state.base, taken, cards)
            return replace(
                state,
                weapons=state.weapons | {offer.weapon: weapon},
                taken=state.taken | {offer.weapon: taken},
            )


def _improve_player(offer: Offer, state: Loadout, change: PlayerChange) -> Loadout:
    """Lo que tendría el jugador después de una tarjeta suya."""
    match change.field:
        case "rerolls" | "banishes" | "rings" | "burst" as field:
            count = _operate(getattr(state, field), change.op, offer.value)
            return replace(state, **{field: round(count)})
        case field:
            player = _change_path(state.player, [field], change.op, offer.value)
            return replace(state, player=player)


def check_cards(balance: Balance) -> None:
    """Rechaza al crear el mundo una tarjeta que no se puede aplicar, nombrando el
    campo: una perilla de una ruta que no lleva a un número del arma, un `field` que
    ningún elemento tiene, un arma que no puede haber (de `"f1"` a la de
    `level_up.max_weapons`) o una tarjeta sin valores."""
    names = {weapon_name(rank) for rank in range(balance.level_up.max_weapons)}
    for name, card in balance.cards.items():
        where = f"cards.{name}"
        for weapon in card.weapons:
            if weapon not in names:
                raise ValueError(f"{where}.weapons: no puede haber un arma {weapon}")
        change = card.change
        match change:
            case NewWeaponChange() | OperatorChange():
                continue
            case KnobChange() if not _is_number_path(
                WeaponSpec, change.field.split(".")
            ):
                raise ValueError(
                    f"{where}.change.field: {change.field} no es un número del arma"
                )
            case SetChange(value=EnemyAnchor()):
                raise ValueError(
                    f"{where}.change.value: el ancla en el enemigo la pone orbit"
                )
            case AddChange() | SetChange():
                elements = (
                    change.elements
                    if isinstance(change, AddChange)
                    else (change.value,)
                )
                if not elements:
                    raise ValueError(f"{where}.change.elements: tiene que traer uno")
                if change.field and not any(
                    _field_fits(e, change.field) for e in elements
                ):
                    raise ValueError(
                        f"{where}.change.field: {change.field} no es un número de"
                        " lo que pone"
                    )
                for element in elements:
                    if _empty(element):
                        raise ValueError(
                            f"{where}.change: {element.kind} necesita al menos uno"
                        )
        if not change.values:
            raise ValueError(f"{where}.change.values: tiene que traer al menos uno")


COUNTED = ("rotated", "sectors", "fan", "split", "burst")
"""Los `kind` cuyo `count` reparte puntos: con 0 no hay qué repartir."""


def _empty(element: object) -> bool:
    """Si una plantilla no se puede armar: un reparto, una división o un estallido de 0
    puntos, o un ritmo de 0 golpes."""
    kind = getattr(element, "kind", "")
    if kind in COUNTED:
        return getattr(element, "count", 1) < 1
    if kind == "rhythm":
        return getattr(element, "hits", 1) < 1
    return False


def _targets(card: CardSpec, state: Loadout, spec: LevelUpSpec) -> list[str]:
    """A qué puede ir `card`: las armas que tienes y le sirven, el jugador (`""`) o la
    `fₖ` que sigue, si te cabe."""
    match card.change:
        case PlayerChange():
            return [""]
        case NewWeaponChange():
            count = len(state.weapons)
            return [weapon_name(count)] if count < spec.max_weapons else []
        case _:
            return [w for w in state.weapons if not card.weapons or w in card.weapons]


def _outcomes(
    name: str,
    target: str,
    state: Loadout,
    cards: Mapping[str, CardSpec],
    current: Mapping[str, WeaponSpec],
) -> list[tuple[float, Loadout]]:
    """Los valores de la tarjeta que cambian algo en `state`, cada uno con lo que el
    jugador tendría. Una de arma nueva siempre tiene efecto, con el valor 0: llega aquí
    solo si el arma cabe. `current` es cada arma de hoy, ya rearmada en su forma
    canónica, para comparar con ella."""
    change = cards[name].change
    match change:
        case NewWeaponChange():
            return [(0.0, apply(Offer(name, target, 0.0), state, cards))]
        case PlayerChange(field="burst") if state.rings == 0:
            # Sin anillos no hay nada que reviente.
            return []
        case PlayerChange():
            players = [
                (value, _improve_player(Offer(name, target, value), state, change))
                for value in change.values
            ]
            return [(value, after) for value, after in players if after != state]
    taken = state.taken[target]
    now = current[target]
    if not _allowed(change, taken, cards, now):
        return []
    mirrors = isinstance(change, AddChange) and any(
        isinstance(e, MirrorCopy) for e in change.elements
    )
    if mirrors and not has_normal_part(now):
        # N5: sin nada que se aparte de `û`, la copia reflejada coincide.
        return []
    blind = isinstance(change, SetChange) and isinstance(change.value, StepAim)
    if blind and not any(
        not isinstance(weapon.birth.aim, StepAim)
        for other, weapon in current.items()
        if other != target
    ):
        # Siempre queda un arma que apunta: sin ninguna, un drop no termina (ADR 0041).
        return []
    values = change.values if not isinstance(change, OperatorChange) else (0.0,)
    outcomes = []
    for value in values:
        offer = Offer(name, target, value)
        weapon = build(state.base, (*taken, offer), cards)
        # Un `add` que acorta una lista anula lo que había, como dos curvas opuestas:
        # no agrega nada que se vea.
        if weapon == now or (isinstance(change, AddChange) and _shrinks(now, weapon)):
            continue
        after = replace(
            state,
            weapons=state.weapons | {target: weapon},
            taken=state.taken | {target: (*taken, offer)},
        )
        outcomes.append((value, after))
    return outcomes


def _shrinks(before: WeaponSpec, after: WeaponSpec) -> bool:
    """Si alguna lista del arma tiene menos elementos en `after` que en `before`."""
    return any(
        len(_get_path(after, where)) < len(_get_path(before, where)) for where in LISTS
    )


STACKABLE = ("advance", "harmonic")
"""Los `kind` que se suman al agregarse otra vez. Los demás crecen con su perilla."""


def _allowed(
    change: WeaponChange,
    taken: Sequence[Offer],
    cards: Mapping[str, CardSpec],
    current: WeaponSpec,
) -> bool:
    """Si `change` se puede tomar después de `taken`, con el arma `current`:

    - lo que se excluye se elige una vez por arma (decisión 6 de la spec del catálogo):
      un `set` no se ofrece si otro ya puso ese campo, y una perilla `set`, si otra ya
      puso ese número;
    - un `add` de un `kind` que el arma ya tiene no se ofrece, salvo los que se suman
      (`STACKABLE`): dos `pierce` serían un `count` mayor, y eso lo hace su perilla;
    - la duración del rastro no se ofrece sin rastro: sería una tarjeta sin efecto.
    """
    before = [cards[offer.card].change for offer in taken]
    match change:
        case AddChange(elements=elements):
            present = {e.kind for where in LISTS for e in _get_path(current, where)}
            return all(e.kind in STACKABLE or e.kind not in present for e in elements)
        case SetChange():
            slot = _slot_of(change.value)
            return all(
                not isinstance(c, SetChange) or _slot_of(c.value) != slot
                for c in before
            )
        case KnobChange(field="trail.lifetime"):
            return current.trail.gap > 0
        case KnobChange(op="set"):
            return all(
                not (
                    isinstance(c, KnobChange)
                    and c.op == "set"
                    and c.field == change.field
                )
                for c in before
            )
    return True


# --- Los números ---


def _operate(current: object, op: str, value: float) -> typing.Any:
    """`current + value`, `current · value` o `value`. Un entero queda entero,
    redondeado, y sobre una lista de números opera cada uno."""
    if isinstance(current, tuple):
        return tuple(_operate(c, op, value) for c in current)
    assert isinstance(current, int | float)
    match op:
        case "add":
            result = current + value
        case "mul":
            result = current * value
        case _:
            result = value
    return round(result) if isinstance(current, int) else float(result)


def _change_path[T](obj: T, path: list[str], op: str, value: float) -> T:
    """Una copia de `obj` con el número de la ruta `path` cambiado.

    En una lista de elementos, el segmento es un `kind`, y cambia todos los de ese
    `kind`. En un valor con `kind`, el segmento puede nombrar su `kind`: si es otro, no
    cambia nada. Así una ruta a un `kind` que el arma no tiene no tiene efecto."""
    if not path:
        return typing.cast(T, _operate(obj, op, value))
    name, *rest = path
    if isinstance(obj, tuple) and obj and dataclasses.is_dataclass(obj[0]):
        return typing.cast(
            T,
            tuple(
                _change_path(e, rest, op, value)
                if getattr(e, "kind", None) == name
                else e
                for e in obj
            ),
        )
    if not dataclasses.is_dataclass(obj) or isinstance(obj, tuple):
        return obj
    if name in {f.name for f in dataclasses.fields(obj)}:
        new = _change_path(getattr(obj, name), rest, op, value)
        return replace(obj, **{name: new})  # type: ignore[type-var]
    if getattr(obj, "kind", None) == name:
        return _change_path(obj, rest, op, value)
    return obj


def _is_number_path(kind: object, path: list[str]) -> bool:
    """Si `path` lleva, dentro del tipo `kind`, a un `float`, un `int` o una lista de
    `float`. Recorre dataclasses, uniones por `kind` y listas de ellas."""
    if isinstance(kind, typing.TypeAliasType):
        kind = kind.__value__
    if not path:
        return kind in (float, int) or kind == tuple[float, ...]
    name, *rest = path
    if typing.get_origin(kind) is tuple:
        element, ellipsis = typing.get_args(kind)
        return ellipsis is Ellipsis and any(
            _kind_name(m) == name and _is_number_path(m, rest)
            for m in _members(element)
        )
    members = _members(kind) if typing.get_origin(kind) is types.UnionType else (kind,)
    for member in members:
        if not (isinstance(member, type) and dataclasses.is_dataclass(member)):
            continue
        fields = {f.name for f in dataclasses.fields(member)}
        hints = typing.get_type_hints(member)
        if name in fields and _is_number_path(hints[name], rest):
            return True
        if _kind_name(member) == name and _is_number_path(member, rest):
            return True
    return False


def _kind_name(member: type) -> str | None:
    """El valor de `kind: Literal["…"]` de una dataclass, o `None`."""
    hint = typing.get_type_hints(member).get("kind")
    args = typing.get_args(hint) if typing.get_origin(hint) is typing.Literal else ()
    return args[0] if len(args) == 1 else None
