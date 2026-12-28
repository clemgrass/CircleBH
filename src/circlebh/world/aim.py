"""Apuntar: a qué enemigo, y hacia dónde disparar para que el punto le llegue.

`ranked_target` elige al enemigo de cada `fₖ` (ADR 0033). `aim_direction` elige el `û`
para cualquier camino en modo fórmula (spec del catálogo de mejoras, "Apuntar"), y con
un camino recto da lo mismo que `intercept` (decisión 55).
"""

import math
from collections.abc import Callable
from typing import Literal

from pygame.math import Vector2

from circlebh.balance import WeaponSpec
from circlebh.world.clock import STEP
from circlebh.world.enemy import Enemy
from circlebh.world.terms import offset_at

AIM_HORIZON = 10.0
"""Hasta cuántos segundos busca `aim_direction` el cruce, si el arma no tiene duración.
Como `intercept`, busca también más allá del alcance."""

BISECTIONS = 40
"""Cuántas veces parte en dos el paso en que se cruzan: `STEP / 2⁴⁰` es del orden de
`1e-14` s."""


def aim_direction(
    spec: WeaponSpec, origin: Vector2, target: Vector2, velocity: Vector2
) -> Vector2:
    """El `û`, de largo 1, para que el punto de `spec`, disparado desde `origin`, se
    cruce con un objetivo en `target` que sigue derecho a `velocity`.

    El camino entero gira con `û`: si `o(t)` es el desplazamiento sin girar y `d =
    target − origin`, el cruce es el primer `t > 0` con `|o(t)| = |d + v·t|`, y `û` es
    `x̂` girado en `ángulo(d + v·t) − ángulo(o(t))`. El cruce se busca de paso en paso, y
    se afina con bisección. Sin cruce, como una mina que no llega o un objetivo que se
    escapa, apunta a donde está el objetivo.

    Si el cruce queda más allá del alcance, el punto se apaga antes de llegar. Ahí el
    ángulo de `o(t)` no cuenta y `û` va derecho al cruce: si no, un bumerán le dispararía
    al revés a un enemigo lejano, buscando un cruce a la vuelta que no va a ocurrir.
    """
    d = target - origin

    def gap(t: float) -> float:
        return offset_at(spec, t).length() - (d + velocity * t).length()

    horizon = spec.lifetime if spec.lifetime > 0 else AIM_HORIZON
    before = 0.0
    for step in range(1, math.ceil(horizon / STEP) + 1):
        after = step * STEP
        if gap(after) >= 0:
            t = _bisect(gap, before, after)
            meeting = d + velocity * t
            offset = offset_at(spec, t)
            if offset.length_squared() == 0 or meeting.length_squared() == 0:
                break
            angle = math.atan2(meeting.y, meeting.x)
            if offset.length() <= spec.reach:
                angle -= math.atan2(offset.y, offset.x)
            return Vector2(math.cos(angle), math.sin(angle))
        before = after
    return d.normalize()


def _bisect(gap: Callable[[float], float], low: float, high: float) -> float:
    """El `t` en `[low, high]` donde `gap` pasa de negativo a no negativo."""
    for _ in range(BISECTIONS):
        middle = (low + high) / 2
        if gap(middle) >= 0:
            high = middle
        else:
            low = middle
    return high


def intercept(
    origin: Vector2, target: Vector2, velocity: Vector2, speed: float
) -> Vector2:
    """Hacia dónde disparar desde `origin` una bala de rapidez `speed` para que se cruce
    con un objetivo en `target` que sigue derecho a `velocity` (decisión 55).

    El cruce, en el tiempo `t`, cumple `|d + v·t| = s·t`, con `d = target − origin`. Al
    cuadrado queda `(v·v − s²)·t² + 2(d·v)·t + d·d = 0`, y se toma la menor raíz
    positiva. Si no hay ninguna, porque el objetivo se aleja más rápido que la bala,
    apunta a donde está, como un arma sin anticipación.
    """
    d = target - origin
    a = velocity.dot(velocity) - speed * speed
    b = d.dot(velocity)
    c = d.dot(d)
    if a == 0:
        # Igual de rápidos: la ecuación es lineal, `2b·t + c = 0`.
        times = [-c / (2 * b)] if b < 0 else []
    else:
        discriminant = b * b - a * c
        if discriminant < 0:
            return Vector2(target)
        root = math.sqrt(discriminant)
        times = [t for t in ((-b - root) / a, (-b + root) / a) if t > 0]
    if not times:
        return Vector2(target)
    return target + velocity * min(times)


type Order = Literal["nearest", "farthest", "most_lines", "threat"]
"""La clave con que se ordenan los enemigos para `fₖ` (N8)."""


def ranked_target(
    origin: Vector2, enemies: list[Enemy], rank: int, order: Order = "nearest"
) -> Enemy | None:
    """El enemigo al que apunta el arma de rango `rank` (`fₖ`, con `rank = k − 1`): el
    de índice `rank mod n` entre los `n` que se pueden apuntar, ordenados por `order`
    (ADR 0033 y N8). Sin ninguno, `None`.

    - `nearest`: del centro más cercano a `origin` al más lejano;
    - `farthest`: al revés;
    - `most_lines`: del que tiene más líneas al que tiene menos;
    - `threat`: del de mayor `threat` al de menor.

    Con `most_lines` y `threat`, los empates van por distancia. Si todavía empatan, va
    primero el primero de la lista.

    La cuenta da la vuelta: con 2 enemigos y 4 armas, `f₃` vuelve al más cercano y `f₄`
    al segundo. Se cuenta con los que se pueden apuntar en este paso, así que un enemigo
    que muere corre a los demás un lugar.

    Descarta a los muertos (los que perdieron su última línea en este paso y `World`
    todavía no quita) y a los que tienen el centro en `origin`: hacia ellos no hay
    dirección. Un enemigo abierto puede quedar estacionado sobre el jugador quieto; así
    no calla el arma contra los demás, y para pegarle hay que moverse (decisión 18).

    Tampoco apunta a los fantasmas, como la gran estrella roja: el arma sigue apuntando
    al enjambre, y sus balas rompen las líneas rojas que hay en el camino (decisión 44).

    Se compara la distancia al cuadrado con 0 y no `position != origin`, porque la
    igualdad de `Vector2` tiene una tolerancia de 1e-6. La distancia al cuadrado es el
    largo al cuadrado de la dirección del disparo: si no es 0, se puede normalizar.
    """
    targets = targetable(origin, enemies)
    if not targets:
        return None
    # El orden de Python es estable: deja a los empatados en el orden de la lista.
    targets.sort(key=lambda enemy: _order_key(enemy, origin, order))
    return targets[rank % len(targets)]


def targetable(origin: Vector2, enemies: list[Enemy]) -> list[Enemy]:
    """Los enemigos que un arma puede apuntar desde `origin`, en el orden de la lista:
    vivos, que no sean fantasmas y con el centro fuera de `origin` (ver
    `ranked_target`)."""
    return [
        e
        for e in enemies
        if e.alive and not e.spec.phantom and e.position.distance_squared_to(origin) > 0
    ]


def _order_key(enemy: Enemy, origin: Vector2, order: Order) -> tuple[float, ...]:
    """La clave de `enemy` en el orden `order`: menor es primero."""
    distance = enemy.position.distance_squared_to(origin)
    match order:
        case "nearest":
            return (distance,)
        case "farthest":
            return (-distance,)
        case "most_lines":
            return (-len(enemy.edges), distance)
        case "threat":
            return (-enemy.spec.threat, distance)
