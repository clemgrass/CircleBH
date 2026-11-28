"""El ritmo: los patrones euclidianos y la grilla de semicorcheas (ADR 0022).

La música avanza por semicorcheas. Cada una es un bloque de audio, y un compás tiene 16.
"""

from dataclasses import dataclass

# Los patrones euclidianos (`euclid`) viven en el mundo: también los usa el arma al
# ritmo (N12). `SIXTEENTHS` se sigue leyendo desde aquí, con lo demás de la grilla.
from circlebh.world.euclid import SIXTEENTHS

__all__ = ["RATE", "SIXTEENTHS", "SWING", "Grid"]

RATE = 44100
"""Muestras por segundo."""
SWING = 0.56
"""Qué parte del par de semicorcheas ocupa la primera: con 0,5 no hay swing."""


@dataclass(frozen=True)
class Grid:
    """Dónde empieza cada semicorchea, en muestras, con el tempo del tema (ADR 0025)."""

    bpm: float

    @property
    def samples(self) -> float:
        """Muestras por semicorchea. No es entero: cada inicio se redondea por separado,
        así que el error no se acumula."""
        return RATE * 60 / self.bpm / 4

    @property
    def bar_seconds(self) -> float:
        """Cuánto dura un compás, en segundos."""
        return SIXTEENTHS * self.samples / RATE

    def start(self, g: int) -> int:
        """La muestra donde empieza la semicorchea `g`."""
        return round(g * self.samples)

    def swing(self, g: int) -> int:
        """Cuántas muestras se atrasa lo que suena en la semicorchea `g`: solo las
        impares, y lo que les falta para ocupar `SWING` del par."""
        return round((SWING - 0.5) * 2 * self.samples) if g % 2 else 0
