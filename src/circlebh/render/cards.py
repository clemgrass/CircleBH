"""La mano en pantalla: las tarjetas, con su frente y su reverso (spec de la 0.3.0,
decisiones 8, 9 y 11).

- **El frente** lleva el tipo, el símbolo grande, el verbo y el arma en movimiento, como
  quedaría con la tarjeta puesta. Sin precio ni texto explicativo.
- **El reverso** lleva la fórmula, lo viejo tachado y lo nuevo subrayado, y el precio.
- **La elegida** se marca con el color intermedio de la luz (ADR 0031).
- **El juego detrás** queda oscuro, con `dt = 0` en una esquina.

Los tamaños van en unidades del plano, así que escalan con la cámara.
"""

import math
import re
from dataclasses import dataclass

import pygame
from pygame.math import Vector2

from circlebh.balance import (
    AdvanceTerm,
    BounceHit,
    BurstEnd,
    CardSpec,
    CentroidAim,
    ChainHit,
    ChargeTerm,
    DragTerm,
    FanSpread,
    FollowAnchor,
    HarmonicTerm,
    LastHitOrigin,
    MirrorCopy,
    MotionCadence,
    NewWeaponChange,
    OrbitHit,
    ParallelCopy,
    PierceHit,
    PlayerChange,
    PlayerSpec,
    PursuitTerm,
    PushHit,
    RankedAim,
    RefractHit,
    ReturnEnd,
    RhythmCadence,
    RotatedSpread,
    SectorsSpread,
    SpinTerm,
    SplitHit,
    StepAim,
    WeaponSpec,
    WrapEnd,
)
from circlebh.datafile import Json, dump
from circlebh.render.palette import Palette
from circlebh.render.text import font, number
from circlebh.viewport import Viewport
from circlebh.world.birth import copy_variants, shot_interval, spread_directions
from circlebh.world.cards import Loadout, apply
from circlebh.world.game import World
from circlebh.world.prices import price_text
from circlebh.world.terms import offset_at

CARD_SIZE = (300.0, 420.0)
"""El ancho y el alto de una tarjeta, en unidades del plano."""
CARD_GAP = 40.0
"""El espacio entre dos tarjetas, en unidades del plano."""
CARD_LINE = 2.0
"""El grosor del borde de una tarjeta, en unidades del plano."""
SELECTED_LINE = 4.0
"""El grosor del borde de la tarjeta elegida, en unidades del plano."""
SHADE_ALPHA = 190
"""Cuánto se oscurece el juego detrás de la mano, de 0 a 255."""
LIFT = 0.15
"""Cuánto se corre la tarjeta hacia su lado al darse vuelta, como fracción de su alto:
así se ve si gira hacia arriba o hacia abajo."""
TEXT_FIT = 0.86
"""Lo más ancho que puede ser un texto, como fracción del ancho de la tarjeta."""
PREVIEW_SECONDS = 8.0
"""Lo más que vive un proyectil en la vista previa: una mina quieta no se acumula."""

FAMILY_NAMES = {
    "knob": "PERILLA",
    "term": "SUMA",
    "rule": "REGLA",
    "operator": "OPERADOR",
    "weapon": "ARMA NUEVA",
    "player": "JUGADOR",
}
"""El tipo que muestra la tarjeta arriba, por su `family`."""

SYMBOLS = {
    "path.advance.coefficients[0]": "c₀",
    "path.advance.coefficients[1]": "v",
    "path.advance.coefficients[2]": "c₂",
    "path.harmonic.amplitude": "A",
    "path.spin.omega": "Ω",
    "path.pursuit.turn": "ωmáx",
    "path.charge.charge": "q",
    "birth.aim.radius": "ρ",
    "birth.cadence.hits": "k",
    "birth.cadence.seconds": "cooldown",
    "birth.copies.parallel.distance": "d",
    "birth.spread.count": "n",
    "birth.spread.width": "α",
    "hit.bounce.count": "rebotes",
    "hit.chain.count": "saltos",
    "hit.chain.radius": "ρ",
    "hit.orbit.seconds": "T",
    "hit.pierce.count": "atraviesa",
    "hit.push.strength": "μ",
    "hit.refract.count": "refracciones",
    "hit.split.count": "m",
    "hit.split.depth": "divisiones",
    "end.count": "al final",
    "reach": "alcance",
    "lifetime": "duración",
    "tau": "τ",
    "payload.growth": "crece",
    "payload.lines": "líneas",
    "trail.gap": "Δ",
    "trail.lifetime": "L",
    "speed": "speed",
    "radius": "r",
    "charge": "q",
    "rerolls": "rerolls",
    "banishes": "banishes",
    "rings": "anillos",
    "burst": "reventón",
}
"""Cómo se escribe cada campo en el reverso. Uno que no está aquí va con su ruta."""

UNITS = {
    "birth.cadence.seconds": " s",
    "hit.orbit.seconds": " s",
    "lifetime": " s",
    "payload.growth": "/s",
    "tau": " s",
    "trail.gap": " s",
    "trail.lifetime": " s",
}
"""Las unidades que se escriben después del valor."""

PLAYER_FORMULAS = {
    "speed": "|ṗ| ≤ speed",
    "radius": "choca a r del centro",
    "charge": "F = k·q·Q / d²",
    "rerolls": "cambiar la mano entera",
    "banishes": "sacar una tarjeta",
    "rings": "r(i) = r₀ + i·Δ",
    "burst": "r(t) = r₀ + v·t",
}
"""La fórmula del reverso de una tarjeta del jugador, por el campo que cambia."""


@dataclass(frozen=True)
class Change:
    """Un número que cambia la tarjeta: cómo se llama, cuánto vale y cuánto valdría."""

    name: str
    old: str
    new: str


@dataclass(frozen=True)
class CardView:
    """Lo que muestra una tarjeta de la mano."""

    spec: CardSpec
    weapon: WeaponSpec | None
    """El arma como quedaría con la tarjeta puesta, o `None` en las del jugador."""
    before: WeaponSpec | None
    """El arma como está ahora, o `None` si no la tienes."""
    label: str
    """A qué arma va, como `f₂` (ADR 0033). `""` en las del jugador."""
    player: PlayerSpec
    """El jugador como quedaría."""
    rings: tuple[float, ...]
    """El radio de cada anillo que tendría."""
    changes: tuple[Change, ...]
    """Lo que cambia, para el reverso."""
    bar_seconds: float
    """Cuánto dura un compás: la miniatura del arma al ritmo dispara con él."""


@dataclass(frozen=True)
class CardPose:
    """Cómo está una tarjeta en este cuadro."""

    face: int
    """La cara a la que va o en la que está: 0 es el frente y 1, el reverso."""
    flip: float
    """Cuánto lleva del giro hacia `face`, de 0 a 1. Con 1, ya llegó."""
    direction: int
    """Hacia dónde gira: −1 hacia arriba y 1 hacia abajo."""


@dataclass(frozen=True)
class HandPose:
    """Cómo se ve la mano en este cuadro: lo que la escena decide y anima."""

    cards: tuple[CardPose, ...]
    selected: int
    rise: float
    """Cuánto subieron las tarjetas, de 0 (fuera de la pantalla) a 1 (en el medio)."""
    shade: float
    """Cuánto se oscurece el juego, de 0 a 1."""
    time: float
    """Los segundos de la vista previa del arma: corre aunque el mundo esté quieto."""
    hint: str
    """Las teclas, al pie. Vacío en la demo, que no lee la entrada."""


def card_views(world: World) -> list[CardView]:
    """Lo que muestra cada tarjeta de la mano de `world`, con la tarjeta puesta."""
    before = world.loadout
    spacing = world.balance.rings.spacing
    bar = 4 * 60 / world.balance.director.bpm
    views = []
    for offer in world.hand:
        spec = world.balance.cards[offer.card]
        after = apply(offer, before, world.balance.cards)
        rings = tuple(
            after.player.radius + i * spacing for i in range(1, after.rings + 1)
        )
        if isinstance(spec.change, PlayerChange):
            changes = _diff(_player_numbers(before), _player_numbers(after))
            views.append(
                CardView(spec, None, None, "", after.player, rings, changes, bar)
            )
            continue
        weapon = after.weapons[offer.weapon]
        old = before.weapons.get(offer.weapon)
        changes = () if old is None else _diff(dump(old), dump(weapon))
        # "f2" se lee `f₂`.
        label = offer.weapon.translate(SUBSCRIPTS)
        views.append(
            CardView(spec, weapon, old, label, after.player, rings, changes, bar)
        )
    return views


def draw_hand(
    screen: pygame.Surface,
    viewport: Viewport,
    views: list[CardView],
    pose: HandPose,
    palette: Palette,
) -> None:
    """La sombra sobre el juego, `dt = 0`, las tarjetas y las teclas al pie."""
    left, top, width, height = viewport.rect
    shade = pygame.Surface((width, height), pygame.SRCALPHA)
    shade.fill((*palette.background.rgb, round(SHADE_ALPHA * pose.shade)))
    screen.blit(shade, (left, top))
    if pose.rise > 0:
        # Con las tarjetas: en el frenado, el juego todavía no está quieto.
        label = font(viewport.width(22)).render("dt = 0", True, palette.foreground)
        label.set_alpha(round(255 * pose.rise))
        margin = viewport.width(24)
        screen.blit(label, (left + margin, top + margin))

    card_w, card_h = (viewport.width(size) for size in CARD_SIZE)
    gap = viewport.width(CARD_GAP)
    row = len(views) * card_w + (len(views) - 1) * gap
    x = left + (width - row) / 2
    rest_y = top + (height - card_h) / 2
    # Sale desde abajo y frena al llegar: `1 − (1 − u)³`.
    eased = 1 - (1 - pose.rise) ** 3
    y = rest_y + (1 - eased) * (top + height - rest_y)
    for index, (view, card) in enumerate(zip(views, pose.cards, strict=True)):
        surface = _card_surface(
            view,
            card,
            index == pose.selected,
            (card_w, card_h),
            viewport,
            pose,
            palette,
        )
        squash = abs(math.cos(math.pi * card.flip))
        shown = pygame.transform.scale(
            surface, (card_w, max(1, round(card_h * squash)))
        )
        lift = card.direction * math.sin(math.pi * card.flip) * LIFT * card_h
        screen.blit(shown, (x, y + (card_h - shown.get_height()) / 2 + lift))
        x += card_w + gap

    if pose.hint:
        hint = font(viewport.width(18)).render(pose.hint, True, palette.foreground)
        hint.set_alpha(round(200 * eased))
        hint_y = y + card_h + viewport.width(28)
        screen.blit(hint, (left + (width - hint.get_width()) / 2, hint_y))


def _card_surface(
    view: CardView,
    card: CardPose,
    selected: bool,
    size: tuple[int, int],
    viewport: Viewport,
    pose: HandPose,
    palette: Palette,
) -> pygame.Surface:
    """La tarjeta entera, del tamaño final: la cara que se ve en este momento del giro,
    y el borde. En la primera mitad del giro todavía se ve la cara de antes."""
    surface = pygame.Surface(size, pygame.SRCALPHA)
    rect = surface.get_rect()
    pygame.draw.rect(surface, palette.background, rect)
    face = card.face if card.flip >= 0.5 else 1 - card.face
    if face == 0:
        _draw_front(surface, view, viewport, pose.time, palette)
    else:
        _draw_back(surface, view, viewport, palette)
    if selected:
        color, line = palette.light.selection, SELECTED_LINE
    else:
        color, line = palette.foreground, CARD_LINE
    pygame.draw.rect(surface, color, rect, viewport.width(line))
    return surface


def _draw_front(
    surface: pygame.Surface,
    view: CardView,
    viewport: Viewport,
    time: float,
    palette: Palette,
) -> None:
    """El tipo arriba, el símbolo grande, el verbo y, abajo, el arma en movimiento, con
    su etiqueta, como `f₂`, en la esquina."""
    w, h = surface.get_size()
    fg = palette.foreground
    _centered(surface, FAMILY_NAMES[view.spec.family], 16, 0.08, viewport, fg)
    _centered(surface, view.spec.symbol, 40, 0.24, viewport, fg)
    _centered(surface, view.spec.title, 20, 0.39, viewport, fg)
    pad = viewport.width(20)
    box = pygame.Rect(pad, round(h * 0.5), w - 2 * pad, round(h * 0.44))
    if view.weapon is not None:
        _draw_weapon_preview(
            surface, box, view.weapon, viewport, time, palette, view.bar_seconds
        )
        label = font(viewport.width(22)).render(view.label, True, fg)
        surface.blit(label, box.topleft)
    else:
        _draw_player_preview(surface, box, view, viewport, time, palette)


def _draw_back(
    surface: pygame.Surface, view: CardView, viewport: Viewport, palette: Palette
) -> None:
    """La fórmula y lo que hace el arma en cada momento, los números que cambian (el viejo
    tachado) y el precio. Lo nuevo va subrayado."""
    fg = palette.foreground
    _centered(surface, FAMILY_NAMES[view.spec.family], 16, 0.08, viewport, fg)
    old: set[str] = set()
    match view.spec.change:
        case PlayerChange(field=field):
            texts = [(PLAYER_FORMULAS[field], 20)]
            old = {_core(piece) for piece in _pieces(PLAYER_FORMULAS[field])}
        case _:
            assert view.weapon is not None
            texts = _weapon_texts(view.weapon, view.label)
            # Un arma nueva es nueva entera: subrayarla no diría nada.
            for text, _ in _weapon_texts(view.before or view.weapon, view.label):
                old |= {_core(piece) for piece in _pieces(text)}
    fit = surface.get_width() * TEXT_FIT
    rows = [
        (row, size)
        for text, size in texts
        for row in _wrapped(_pieces(text), font(viewport.width(size)), fit)
    ]
    # Con un arma muy compuesta, las líneas se achican para no pisar el precio.
    squeeze = min(1.0, 0.64 / (0.06 * (len(rows) + 2 * len(view.changes))))
    step = 0.06 * squeeze
    y = 0.18
    for row, size in rows:
        _draw_row(surface, row, size * squeeze, old, y, viewport, palette)
        y += step
    y += step / 2
    if squeeze == 1.0:
        # Con espacio de sobra, los números quedan siempre a la misma altura.
        y = max(0.42, y)
    for change in view.changes:
        _draw_change(surface, change, y, viewport, palette)
        y += min(0.11, 2 * step)
    if isinstance(view.spec.change, NewWeaponChange):
        _centered(surface, "un arma más", 18, y, viewport, fg)
    _centered(surface, price_text(view.spec.price), 16, 0.88, viewport, fg)


def _weapon_texts(spec: WeaponSpec, name: str) -> list[tuple[str, int]]:
    """La fórmula de `spec` y una línea por cada momento que no es el del punto, cada
    una con el tamaño de su letra."""
    notes = (birth_formula(spec), path_notes(spec), hit_notes(spec), end_notes(spec))
    return [(weapon_formula(spec, name), 20)] + [(note, 15) for note in notes if note]


def _pieces(text: str) -> list[str]:
    """`text` partido antes de cada `+` y de cada `·` entre espacios, que es donde se
    puede cortar una línea. La fase de un `sin(k₁t + φ₁)` no se separa."""
    return re.split(r" (?=\+ (?!φ)|· )", text)


def _core(piece: str) -> str:
    """Lo que dice una pieza sin sus signos: el mismo término es el mismo aunque se sume
    otro a su lado y cambien los paréntesis."""
    bare = re.sub(r"^[+·] |^\w+: |·û|·n̂|[()\[\]]", "", piece)
    return bare.strip()


def _wrapped(
    pieces: list[str], letters: pygame.font.Font, fit: float
) -> list[list[str]]:
    """Las piezas en líneas que caben en `fit` píxeles, llenando cada una. Una línea puede
    partir con `+`, pero no con el `·` que separa dos notas."""
    rows: list[list[str]] = [[]]
    for piece in pieces:
        if rows[-1] and letters.size(" ".join([*rows[-1], piece]))[0] > fit:
            rows.append([piece.removeprefix("· ")])
        else:
            rows[-1].append(piece)
    return rows


def _draw_row(
    surface: pygame.Surface,
    pieces: list[str],
    size: float,
    old: set[str],
    height: float,
    viewport: Viewport,
    palette: Palette,
) -> None:
    """Una línea del reverso, centrada, con las piezas que no están en `old`
    subrayadas. Si una sola pieza no cabe, la línea se achica."""
    letters = font(viewport.width(size))
    fg = palette.foreground
    row = letters.render(" ".join(pieces), True, fg)
    under = row.get_height() * 0.92
    for index, piece in enumerate(pieces):
        if _core(piece) in old:
            continue
        left = letters.size("".join(p + " " for p in pieces[:index]))[0]
        right = left + letters.size(piece)[0]
        pygame.draw.line(row, fg, (left, under), (right, under), viewport.width(1.5))
    fit = surface.get_width() * TEXT_FIT
    if row.get_width() > fit:
        row = pygame.transform.smoothscale_by(row, fit / row.get_width())
    x = (surface.get_width() - row.get_width()) / 2
    surface.blit(row, (x, surface.get_height() * height - row.get_height() / 2))


def _draw_change(
    surface: pygame.Surface,
    change: Change,
    height: float,
    viewport: Viewport,
    palette: Palette,
) -> None:
    """`nombre = viejo nuevo`, con lo viejo tachado y lo nuevo subrayado."""
    letters = font(viewport.width(20))
    fg = palette.foreground
    parts = [
        letters.render(f"{change.name} = ", True, fg),
        letters.render(change.old, True, fg),
        letters.render("  ", True, fg),
        letters.render(change.new, True, fg),
    ]
    parts[1].set_alpha(150)
    total = sum(part.get_width() for part in parts)
    x = (surface.get_width() - total) / 2
    y = surface.get_height() * height - parts[0].get_height() / 2
    line = viewport.width(1.5)
    for index, part in enumerate(parts):
        surface.blit(part, (x, y))
        if index == 1:
            middle = y + part.get_height() * 0.55
            pygame.draw.line(
                surface, fg, (x, middle), (x + part.get_width(), middle), line
            )
        if index == 3:
            under = y + part.get_height() * 0.92
            pygame.draw.line(
                surface, fg, (x, under), (x + part.get_width(), under), line
            )
        x += part.get_width()


def _draw_weapon_preview(
    surface: pygame.Surface,
    box: pygame.Rect,
    spec: WeaponSpec,
    viewport: Viewport,
    time: float,
    palette: Palette,
    bar_seconds: float,
) -> None:
    """El arma disparando sola, sin enemigos, con el mismo camino, reparto y copias que
    en el plano (`world/birth.py` y `world/terms.py`). Si dispara solo hacia adelante,
    nace a la izquierda y el alcance llena la caja; si dispara a la vuelta, nace al
    centro. Los sectores se dibujan como si cada uno tuviera su enemigo."""
    directions = _preview_directions(spec)
    surround = isinstance(spec.birth.aim, StepAim) or any(u.x < 0 for u in directions)
    if surround:
        origin = Vector2(box.center)
        scale = (min(box.width, box.height) / 2 - viewport.width(8)) / spec.reach
    else:
        origin = Vector2(box.left + viewport.width(8), box.centery)
        scale = (box.width - viewport.width(16)) / spec.reach
    dot = max(2, viewport.width(3))
    pygame.draw.circle(surface, palette.foreground, origin, max(3, viewport.width(6)))
    interval = shot_interval(spec.birth.cadence, bar_seconds)
    step = spec.birth.aim.angle if isinstance(spec.birth.aim, StepAim) else 0.0
    variants = copy_variants(spec.birth.copies)
    shot = math.floor(time / interval)
    for k in range(shot, -1, -1):
        age = time - k * interval
        lifetime_over = spec.lifetime > 0 and age >= spec.lifetime
        if age > PREVIEW_SECONDS or lifetime_over:
            break
        offset = offset_at(spec, age)
        if offset.length() >= spec.reach:
            continue
        for u in directions:
            turned = u.rotate_rad(step * k)
            normal = Vector2(-turned.y, turned.x)
            for shift, mirrored in variants:
                y = -offset.y if mirrored else offset.y
                local = turned * offset.x + normal * (y + shift)
                # La Y del plano va hacia arriba; la de la pantalla, hacia abajo.
                point = origin + Vector2(local.x, -local.y) * scale
                if box.collidepoint(point):
                    pygame.draw.circle(surface, palette.foreground, point, dot)


def _preview_directions(spec: WeaponSpec) -> list[Vector2]:
    """Las direcciones de un disparo hacia `+x`, sin enemigos. Los sectores, como si
    cada uno tuviera un enemigo en su centro."""
    spread = spec.birth.spread
    if isinstance(spread, SectorsSpread):
        n = max(1, spread.count)
        return [Vector2(1, 0).rotate_rad(math.tau * j / n) for j in range(n)]
    return spread_directions(spec, Vector2(1, 0), 0, Vector2(), [])


def _draw_player_preview(
    surface: pygame.Surface,
    box: pygame.Rect,
    view: CardView,
    viewport: Viewport,
    time: float,
    palette: Palette,
) -> None:
    """El jugador como quedaría: va y vuelve a su rapidez, con su radio y sus anillos, y
    tres puntos de experiencia caen hacia él tanto más rápido cuanto más carga tiene."""
    player = view.player
    units = box.width / 400
    """Píxeles por unidad del plano dentro de la caja: la caja mide 400 de ancho."""
    span = 150.0
    period = 4 * span / player.speed
    phase = (time % period) / period
    # Una onda triangular: de −span a span y de vuelta, a rapidez constante.
    x = span * (4 * abs(phase - 0.5) - 1)
    center = Vector2(box.centerx + x * units, box.centery)
    pygame.draw.circle(surface, palette.foreground, center, player.radius * units)
    for radius in view.rings:
        width = viewport.width(1.5)
        pygame.draw.circle(surface, palette.foreground, center, radius * units, width)
    pull = abs(player.charge) / 14 * 0.5
    fall = (time * pull) % 1
    for corner in (box.topleft, box.topright, box.bottomleft):
        start = Vector2(corner)
        point = start + (center - start) * fall
        pygame.draw.circle(surface, palette.light.selection, point, max(2, units * 3))


def weapon_formula(spec: WeaponSpec, name: str) -> str:
    """La fórmula del arma `name`, como `f₂(t) = p₀ + v·t·û`, escrita desde los
    términos de su camino (ADR 0034): los de `û` y los de `n̂`, cada grupo sumado, y
    girados con `R(Ωt)` si hay giro. Con el ancla en ti, el origen es `@(t)`."""
    axes = {"along": "û", "normal": "n̂"}
    waves = iter(range(1, len(spec.path) + 1))
    labels = {
        id(term): next(waves) for term in spec.path if isinstance(term, HarmonicTerm)
    }
    terms = []
    for axis, unit in axes.items():
        parts: list[str] = []
        for term in spec.path:
            match term:
                case AdvanceTerm(axis=a, coefficients=coefficients) if a == axis:
                    parts += [_monomial(i) for i, c in enumerate(coefficients) if c]
                case HarmonicTerm(axis=a) if a == axis:
                    i = _sub(labels[id(term)])
                    parts.append(f"A{i}·sin(k{i}t + φ{i})")
        if len(parts) == 1:
            terms.append(f"{parts[0]}·{unit}")
        elif parts:
            terms.append(f"({' + '.join(parts)})·{unit}")
    start = "@(t)" if isinstance(spec.anchor, FollowAnchor) else "p₀"
    if not terms:
        return f"{name}(t) = {start}"
    body = " + ".join(terms)
    if any(isinstance(term, SpinTerm) for term in spec.path):
        body = f"R(Ωt)·[{body}]"
    return f"{name}(t) = {start} + {body}"


def end_notes(spec: WeaponSpec) -> str:
    """Qué hace el arma al terminar, en una línea: `Termina: estalla en 5`. Vacío si
    desaparece (con su fundido) y no tiene duración."""
    parts: list[str] = []
    match spec.end:
        case BurstEnd(count=m):
            parts.append(f"estalla en {m}")
        case ReturnEnd():
            parts.append("vuelve a ti")
        case WrapEnd(count=w):
            parts.append(f"reaparece {w} " + ("vez" if w == 1 else "veces"))
    if spec.lifetime > 0:
        parts.append(f"dura {number(spec.lifetime)} s")
    return "Termina: " + " · ".join(parts) if parts else ""


def hit_notes(spec: WeaponSpec) -> str:
    """Qué hace el arma al pegar, en una línea y en el orden fijo del ADR 0034:
    `Pega: empuja · atraviesa 1 · divide en 3`. Vacío si muere al pegar y quita una."""
    parts: list[str] = []
    for reaction in spec.hit:
        match reaction:
            case PushHit():
                parts.append("empuja")
            case PierceHit(count=n):
                parts.append(f"atraviesa {n}")
            case BounceHit(count=n):
                parts.append(f"rebota {n}")
            case RefractHit(count=n, eta=eta):
                parts.append(f"refracta {n}, η = {number(eta)}")
            case ChainHit(count=n):
                parts.append(f"salta {n}")
            case OrbitHit(seconds=seconds):
                parts.append(f"orbita {number(seconds)} s")
            case SplitHit(count=m, depth=d):
                parts.append(f"divide en {m}" + (f", {d} veces" if d > 1 else ""))
    if spec.payload.lines > 1:
        parts.append(f"quita {spec.payload.lines} líneas")
    return "Pega: " + " · ".join(parts) if parts else ""


def path_notes(spec: WeaponSpec) -> str:
    """Lo que el camino hace además de su fórmula, en una línea: el roce, la
    persecución y la carga. Vacío si no hace nada de eso."""
    notes = {
        DragTerm: "con roce",
        PursuitTerm: "persigue",
        ChargeTerm: "siente cargas",
    }
    found = [
        text
        for cls, text in notes.items()
        if any(isinstance(t, cls) for t in spec.path)
    ]
    if spec.trail.gap > 0:
        found.append(f"rastro cada {number(spec.trail.gap)} s")
    if spec.payload.growth > 0:
        found.append(f"crece {number(spec.payload.growth)}/s")
    return "Viaja: " + " · ".join(found) if found else ""


def birth_formula(spec: WeaponSpec) -> str:
    """Cómo nace el arma, en una línea, con solo lo que no es el punto de la base:
    `Nace: C₃ · ψ = 137,5° · ± 12·n̂`. Vacío si nace como el punto. Tektur no trae
    `ₙ` ni `‖`: los números van como subíndices de cifras."""
    birth = spec.birth
    parts: list[str] = []
    match birth.aim:
        case RankedAim(order=order) if order != "nearest":
            parts.append(ORDER_NAMES[order])
        case StepAim(angle=angle):
            parts.append(f"ψ = {number(math.degrees(angle))}°")
        case CentroidAim(radius=radius):
            parts.append(f"centro de masa, ρ = {number(radius)}")
    match birth.cadence:
        case RhythmCadence(hits=hits):
            parts.append(f"E({hits}, 16)")
        case MotionCadence(rate=rate):
            sign = "+" if rate >= 0 else "−"
            parts.append(f"cooldown·(1 {sign} {number(abs(rate))}·s)")
    if isinstance(birth.origin, LastHitOrigin):
        parts.append("nace en el último golpe")
    match birth.spread:
        case RotatedSpread(count=n):
            parts.append(f"C{_sub(n)}")
        case SectorsSpread(count=n):
            parts.append(f"C{_sub(n)} por sectores")
        case FanSpread(count=n):
            parts.append(f"abanico de {n}")
    for copy in birth.copies:
        match copy:
            case ParallelCopy(distance=d):
                parts.append(f"± {number(d)}·n̂")
            case MirrorCopy():
                parts.append("reflejo")
    return "Nace: " + " · ".join(parts) if parts else ""


ORDER_NAMES = {
    "farthest": "al más lejano",
    "most_lines": "al de más líneas",
    "threat": "al más peligroso",
}
"""Cómo se lee cada orden del objetivo (N8)."""


SUPERSCRIPTS = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
"""Las cifras como superíndices, para `str.translate`."""


def _monomial(i: int) -> str:
    """El término `i` de un avance: `c₀`, `v·t` y `cᵢ·tⁱ`."""
    if i == 0:
        return "c₀"
    if i == 1:
        return "v·t"
    return f"c{_sub(i)}·t{str(i).translate(SUPERSCRIPTS)}"


def _centered(
    surface: pygame.Surface,
    text: str,
    size: float,
    height: float,
    viewport: Viewport,
    color: pygame.Color,
) -> None:
    """Escribe `text` centrado a lo ancho, con su centro a `height` del alto. Si no cabe
    con un margen, lo achica."""
    rendered = font(viewport.width(size)).render(text, True, color)
    fit = surface.get_width() * TEXT_FIT
    if rendered.get_width() > fit:
        rendered = pygame.transform.smoothscale_by(rendered, fit / rendered.get_width())
    x = (surface.get_width() - rendered.get_width()) / 2
    y = surface.get_height() * height - rendered.get_height() / 2
    surface.blit(rendered, (x, y))


def _player_numbers(state: Loadout) -> dict[str, Json]:
    """Los números del jugador que una tarjeta puede cambiar, con sus usos."""
    numbers = dump(state.player)
    assert isinstance(numbers, dict)
    return numbers | {
        "rerolls": state.rerolls,
        "banishes": state.banishes,
        "rings": state.rings,
        "burst": state.burst,
    }


def _diff(old: Json, new: Json) -> tuple[Change, ...]:
    """Los números que difieren entre `old` y `new`, por su ruta."""
    before = _flatten(old, "")
    changes = []
    for path, value in _flatten(new, "").items():
        was = before.get(path)
        numbers = (was, value)
        if was == value or not all(
            isinstance(n, int | float) and not isinstance(n, bool) for n in numbers
        ):
            continue
        assert isinstance(was, int | float) and isinstance(value, int | float)
        # `path.harmonic#2.amplitude` es el `A₂` de la fórmula.
        plain, repeated = re.subn(r"#\d+", "", path)
        order = _sub(int(path.split("#")[1].split(".")[0])) if repeated else ""
        if plain == "path.harmonic.amplitude" and not repeated:
            order = _sub(1)
        unit = UNITS.get(plain, "")
        name = SYMBOLS.get(plain, plain) + order
        changes.append(Change(name, number(was) + unit, number(value) + unit))
    return tuple(changes)


def _flatten(data: Json, prefix: str) -> dict[str, Json]:
    """`{"birth": {"cadence": {"seconds": 0.6}}}` → `{"birth.cadence.seconds": 0.6}`.

    Un elemento de una lista va por su `kind`, y un número de una lista, por su índice:
    `path.advance.coefficients[1]`. Dos elementos del mismo `kind` llevan su número de
    orden: `path.harmonic#2.amplitude`."""
    flat: dict[str, Json] = {}
    if isinstance(data, dict):
        for key, value in data.items():
            flat |= _flatten(value, f"{prefix}.{key}" if prefix else key)
    elif isinstance(data, list):
        seen: dict[str, int] = {}
        for index, item in enumerate(data):
            if isinstance(item, dict) and isinstance(item.get("kind"), str):
                kind = str(item["kind"])
                seen[kind] = seen.get(kind, 0) + 1
                name = kind if seen[kind] == 1 else f"{kind}#{seen[kind]}"
                flat |= _flatten(item, f"{prefix}.{name}")
            else:
                flat |= _flatten(item, f"{prefix}[{index}]")
    else:
        flat[prefix] = data
    return flat


SUBSCRIPTS = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
"""Las cifras como subíndices, para `str.translate`."""


def _sub(n: int) -> str:
    """`n` con subíndices: 12 → ₁₂."""
    return str(n).translate(SUBSCRIPTS)
