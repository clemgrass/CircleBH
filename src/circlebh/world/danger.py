"""El peligro: cuánto más rápidos, seguidos y complejos son los enemigos en este momento.

Sale de dos lugares que se multiplican: el modo infinito (ADR 0037) y los precios de las
tarjetas (ADR 0029). El mundo lo calcula en cada paso y todos los enemigos lo leen en
vivo, también los que ya estaban.
"""

import math
from dataclasses import dataclass

from circlebh.balance import EndlessSpec


@dataclass(frozen=True)
class Danger:
    """Multiplicadores sobre todos los enemigos. `1` es como dice su tipo."""

    speed: float = 1.0
    """Multiplica la velocidad de los que persiguen: su tope y su empuje."""

    cadence: float = 1.0
    """Multiplica la cadencia de los ataques: su recuperación corre a esta velocidad."""

    sides: float = 1.0
    """Carga el mazo hacia los de más lados: cada peso por `(n/3)^(sides − 1)`."""

    def __mul__(self, other: Danger) -> Danger:
        """Los dos peligros a la vez: cada multiplicador por el suyo."""
        return Danger(
            self.speed * other.speed,
            self.cadence * other.cadence,
            self.sides * other.sides,
        )


NEUTRAL = Danger()
"""El peligro de siempre: sin infinito y sin precios."""


def danger_at(excess: float, base: float, spec: EndlessSpec) -> Danger:
    """El peligro con un excedente `excess`, en un infinito que parte con `base`.

    El nivel es `ℓ = log₂(1 + E/B₀)`: cuántas veces se duplicó el excedente, medido en
    lo que gana el primer compás. Como `E` crece de forma exponencial, `ℓ` crece parejo
    en el tiempo.
    """
    return danger_of(math.log2(1 + excess / base), spec)


def danger_of(level: float, spec: EndlessSpec) -> Danger:
    """El peligro del nivel `ℓ`, el del infinito y el de una oleada que se alarga.

    La cadencia y los lados son `1 + step·ℓ`, sin tope. La rapidez se acerca al suyo sin
    llegar, `1 + (tope − 1)·(1 − 2^(−step·ℓ))`: así un perseguidor nunca pasa de cierta
    rapidez, y el juego igual se pone más difícil siempre.
    """
    rise = spec.step * level
    speed = 1 + (spec.speed_cap - 1) * -math.expm1(-rise * math.log(2))
    return Danger(speed, 1 + rise, 1 + rise)
