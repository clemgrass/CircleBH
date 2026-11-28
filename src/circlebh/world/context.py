"""Lo que un arma necesita saber del mundo en un paso (spec del catálogo de mejoras)."""

from dataclasses import dataclass

from pygame.math import Vector2

from circlebh.balance import ChargesSpec
from circlebh.world.enemy import Enemy


@dataclass(frozen=True)
class WeaponContext:
    """Lo que un arma necesita saber del mundo en un paso. `World` lo arma una vez por
    paso y se lo pasa a todas."""

    player_position: Vector2
    """Dónde está el jugador en este paso."""

    player_velocity: Vector2
    """Su velocidad, en unidades del plano por segundo."""

    player_radius: float
    """El radio de su círculo."""

    player_speed: float
    """Su rapidez máxima, `player.speed`."""

    enemies: list[Enemy]
    """Los enemigos de este paso. Pueden traer muertos, que `World` quita después."""

    steps: int
    """Cuántos pasos lleva el mundo."""

    bar_seconds: float
    """Cuánto dura un compás, con el tempo del director."""

    charges: ChargesSpec
    """La ley de cargas."""
