"""Nace: cuántos puntos suelta un disparo, cuándo y hacia dónde (ADR 0034).

Las funciones son puras sobre el `spec` del arma, como las del camino en
`world/terms.py`, para que el arma, la voz y los tests usen lo mismo.
"""

from circlebh.balance import WeaponSpec


def points_per_shot(spec: WeaponSpec) -> int:
    """Cuántos puntos suelta cada disparo. El punto de hoy suelta uno."""
    del spec
    return 1
