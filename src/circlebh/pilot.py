"""Los pilotos: mueven al jugador sin teclado.

- **El de la demo (P0)** da vueltas, para `--demo`, las capturas y la simulación sin
  ventana (ADR 0007).
- **El que esquiva (P1)** huye con un campo de fuerzas y un error σ, para medir el
  balance (ADR 0030).
"""

import math
import random
from collections.abc import Callable

from pygame.math import Vector2

from circlebh.balance import Balance
from circlebh.seeds import next_seed
from circlebh.world.aim import ranked_target
from circlebh.world.clock import STEP
from circlebh.world.collisions import closest_point_on_segment
from circlebh.world.enemy import Enemy
from circlebh.world.game import World

LAP_SECONDS = 4.0
"""Cuánto tarda el piloto de la demo en dar una vuelta completa."""

# P1. Son del piloto, no del juego: no van al balance ni a la configuración.
REACH = 170.0
"""Más lejos que esto, un enemigo o una bala no empuja a P1. Es la mitad de lo que se ve
hacia arriba: con 250 jugaba con todos en el borde de la pantalla, donde las armas curvas
no le pegan a nadie, y los drops no terminaban (ADR 0041)."""
AIR = REACH / 2
"""Con el peligro más lejos que esto, P1 tiene aire: huye y rodea a la vez."""
SIGHT = 600.0
"""Más lejos que esto, P1 no ve a un enemigo. Es casi lo que se ve hacia los lados."""
NEAREST = 4.0
"""La distancia mínima en `1/d²`, para que la fuerza no se vaya al infinito."""
BULLET_WEIGHT = 4.0
"""Cuánto más empuja una bala que un enemigo."""
ORB_WEIGHT = 1.0
"""Cuánto tira la experiencia, contra lo que empuja un enemigo a la misma distancia."""
AROUND_WEIGHT = 2.0
"""Cuánto pesa rodear, contra lo que empuja un enemigo justo en `REACH`."""
LOOKAHEAD = 0.3
"""Cuántos segundos del camino de un enemigo mira P1. Poco: cambian de rumbo."""
BULLET_LOOKAHEAD = 1.0
"""Cuántos segundos del camino de una bala mira P1. Más: van derecho."""
NOISE_STEPS = 6
"""Cada cuántos pasos se sortea de nuevo el error de P1: 0,1 s."""


def pilot_intent(step: int) -> Vector2:
    """La intención en el paso `step`: un círculo antihorario que parte hacia +x.

    La dirección gira a velocidad constante, así que el jugador recorre un círculo.
    """
    angle = math.tau * step * STEP / LAP_SECONDS
    return Vector2(math.cos(angle), math.sin(angle))


def simulate(balance: Balance, seconds: float, seed: int) -> list[float]:
    """Juega `seconds` de partida con el piloto, sin ventana, y devuelve cuánto duró cada
    partida, en orden. La última queda cortada al llegar a `seconds`."""
    return [world.elapsed for world in simulate_worlds(balance, seconds, seed)]


def simulate_worlds(balance: Balance, seconds: float, seed: int) -> list[World]:
    """Como `simulate`, pero devuelve las partidas mismas, para revisar su estado final.

    Al morir, empieza otra al tiro, con la semilla que usaría la demo (`seed + n` en la
    partida `n`). La demo además muestra la muerte unos segundos; aquí no hace falta.
    Cada mano se elige al azar con una `Random` propia, sembrada con la semilla de la
    partida, como en la demo.
    """
    return _play(
        balance, seconds, seed, lambda _: lambda world: pilot_intent(world.steps)
    )


type Pilot = Callable[[World], Vector2]
"""Un piloto: la intención del jugador en el paso en que está el mundo."""


def _play(
    balance: Balance,
    seconds: float,
    seed: int,
    make_pilot: Callable[[random.Random], Pilot],
) -> list[World]:
    """Juega `seconds` con el piloto que arma `make_pilot` y reinicia al morir.

    Cada partida trae su `Random` propia, sembrada con su semilla: elige las tarjetas, y
    el piloto la recibe por si sortea algo.
    """
    worlds = [World(balance, random.Random(seed))]
    chooser = random.Random(seed)
    pilot = make_pilot(chooser)
    for _ in range(round(seconds / STEP)):
        if worlds[-1].game_over:
            next_game = next_seed(seed, len(worlds), demo=True, fixed=True)
            worlds.append(World(balance, random.Random(next_game)))
            chooser = random.Random(next_game)
            pilot = make_pilot(chooser)
        world = worlds[-1]
        choose_at_random(world, chooser)
        world.update(pilot(world))
    return worlds


class DodgingPilot:
    """P1: huye de lo que lo puede matar, con un error angular de desviación `sigma`
    (ADR 0030).

    Cada enemigo lo empuja con `1/d²`, donde `d` es la distancia entre el borde del
    jugador y el círculo envolvente del enemigo, como las cargas del ADR 0021, medida
    donde su camino pasa más cerca (`_sidestep`, ADR 0041). Cada bala enemiga empuja
    igual, `BULLET_WEIGHT` veces más, salvo la que no alcanza a llegar en
    `BULLET_LOOKAHEAD` segundos. El punto de experiencia más cercano tira de él con la
    misma ley, a cualquier distancia: va a buscarlo cuando está más cerca que el
    peligro. Sin nada de eso, rodea al enemigo más cercano (`_circle`), y con el peligro
    a más de `AIR` hace las dos cosas: huye en curva.

    La habilidad es el error: la dirección se gira un ángulo normal de desviación
    `sigma`, en radianes, sorteado cada `NOISE_STEPS` pasos con `chooser`, una `Random`
    propia, nunca la del mundo (ADR 0005). La misma `Random` elige las tarjetas.
    """

    def __init__(self, sigma: float, chooser: random.Random) -> None:
        if sigma < 0:
            raise ValueError(f"sigma no puede ser negativo: {sigma}")
        self.sigma = sigma
        self.chooser = chooser
        self.error = 0.0
        """El ángulo que gira la dirección hasta el próximo sorteo."""

    def __call__(self, world: World) -> Vector2:
        """La intención en este paso: hacia donde empujan los peligros, girada por el
        error."""
        if world.steps % NOISE_STEPS == 0:
            self.error = self.chooser.gauss(0.0, self.sigma)
        here = world.player.position
        reach = world.player.radius
        push = Vector2()
        for enemy in world.enemies:
            push += _dodge(here, reach, enemy)
        for bullet in world.enemy_bullets:
            path = bullet.velocity * BULLET_LOOKAHEAD
            if (here - bullet.position).dot(path) > path.length_squared() > 0:
                continue  # No alcanza a llegar: huirle sería correr delante sin fin.
            push += _sidestep(here, bullet.position, path, reach, BULLET_WEIGHT)
        around = _circle(world)
        if push and push.length() < 1 / AIR**2:
            # Antes de sumar la experiencia: si está detrás del que lo sigue, huir y
            # volver por la misma línea lo dejaría ahí para siempre.
            push += around * AROUND_WEIGHT / REACH**2
        if world.orbs:
            nearest = min(
                (orb.position for orb in world.orbs), key=here.distance_squared_to
            )
            # Tirar es empujar con peso negativo.
            push += _repel(here, nearest, reach, -ORB_WEIGHT, math.inf)
        if push.length_squared() == 0:
            return around
        return push.normalize().rotate_rad(self.error)


def _circle(world: World) -> Vector2:
    """La vuelta antihoraria en torno al enemigo más cercano que se puede apuntar, para
    buscarle el ángulo a un herido (decisión 18 de la 0.1.0). En su sitio, como el piloto
    de la demo, los que lo siguen quedarían siempre del mismo lado, y las balas pasarían
    siempre por el mismo hueco. Sin nadie a menos de `SIGHT`, es la vuelta de la demo."""
    here = world.player.position
    target = ranked_target(here, world.enemies, 0)
    if target is None or here.distance_to(target.position) > SIGHT:
        return pilot_intent(world.steps)
    return (here - target.position).rotate(90).normalize()


def _dodge(here: Vector2, radius: float, enemy: Enemy) -> Vector2:
    """El empuje de `enemy` sobre un jugador de radio `radius` en `here`: desde su
    camino (`_sidestep`) o, si el jugador cabe dentro de la figura, como en la gran
    estrella, desde cada una de sus líneas."""
    if here.distance_to(enemy.position) < enemy.radius:
        points = [closest_point_on_segment(here, a, b) for a, b in enemy.lines()]
        if points and min(map(here.distance_to, points)) > radius:
            return sum((_repel(here, p, radius, 1.0) for p in points), Vector2())
    path = enemy.velocity * LOOKAHEAD
    return _sidestep(here, enemy.position, path, radius + enemy.radius, 1.0)


def _sidestep(
    here: Vector2, start: Vector2, path: Vector2, contact: float, weight: float
) -> Vector2:
    """El empuje de algo que va a recorrer `path` desde `start`: el de `_repel`, desde
    el punto de ese camino que pasa más cerca. Así se sale de la línea y no corre
    delante de lo que lo sigue. Si pasa justo por el centro, se corre a la izquierda."""
    nearest = closest_point_on_segment(here, start, start + path)
    if nearest == here and path:
        return path.rotate(90).normalize() * weight / NEAREST**2
    return _repel(here, nearest, contact, weight)


def _repel(
    here: Vector2,
    source: Vector2,
    contact: float,
    weight: float,
    reach: float = REACH,
) -> Vector2:
    """El empuje de `source` sobre `here`: `weight/d²` desde `source`, donde `d` es la
    distancia que falta para que se toquen (`contact` es la suma de los radios).

    `d` no baja de `NEAREST`, para que la fuerza no se vaya al infinito al tocarse. Más
    allá de `reach`, o justo encima, sin dirección, no empuja.
    """
    offset = here - source
    if offset.length_squared() == 0:
        return Vector2()
    gap = offset.length() - contact
    if gap > reach:
        return Vector2()
    return offset.normalize() * weight / max(gap, NEAREST) ** 2


def simulate_dodging(
    balance: Balance, seconds: float, seed: int, sigma: float
) -> list[World]:
    """Como `simulate_worlds`, pero juega P1 con error `sigma`. Su `Random` se siembra
    con la semilla de cada partida, y con ella sortea el error y elige las tarjetas."""
    return _play(balance, seconds, seed, lambda chooser: DodgingPilot(sigma, chooser))


def choose_at_random(world: World, rng: random.Random) -> None:
    """Si hay mano, elige una tarjeta al azar con `rng`, no con la `Random` del mundo
    (spec de la 0.3.0, decisión 13): así, elegir no cambia lo que el mundo sortea
    después. Sin mano, no hace nada ni saca números."""
    if world.hand:
        world.choose(pick_at_random(world, rng))


def pick_at_random(world: World, rng: random.Random) -> int:
    """El índice que elegiría `choose_at_random`, sin elegirlo: la demo lo marca y lo
    anima antes de elegir. Saca de `rng` lo mismo, así que la demo juega la misma
    partida que la simulación."""
    return rng.randrange(len(world.hand))
