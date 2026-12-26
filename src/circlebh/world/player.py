"""El jugador: un círculo con anillos, que avanza según la intención de movimiento."""

from pygame.math import Vector2

from circlebh.balance import PlayerSpec, RingsSpec
from circlebh.world.clock import STEP

NO_RINGS = RingsSpec(spacing=0.0, invulnerability=0.0)
"""Para un jugador suelto, sin las reglas de los anillos."""


class Player:
    """El círculo del jugador, en coordenadas del plano."""

    def __init__(self, spec: PlayerSpec, ring_spec: RingsSpec = NO_RINGS) -> None:
        self.spec = spec
        self.ring_spec = ring_spec
        self.rings = 0
        """Los anillos que le quedan. Cada uno es una vida más, y lo agranda."""
        self.burst = 0
        """Cuántas veces tomó la tarjeta del reventón. Con 0, el anillo no revienta."""
        self.position = Vector2(0, 0)
        self.previous = Vector2(0, 0)
        """Dónde estaba antes del último `step`. Lo usa el tramo de una bala enemiga,
        medido en el marco del jugador (`bullet_hits_player`)."""
        self.invulnerable_steps = 0
        """Los pasos que le quedan sin que nada lo toque."""

    @property
    def radius(self) -> float:
        """Radio del círculo de choque, en unidades del plano: el del anillo de afuera,
        `r₀ + n·Δ`, o el del núcleo si no lleva anillos."""
        return self.spec.radius + self.rings * self.ring_spec.spacing

    @property
    def ring_radii(self) -> list[float]:
        """El radio de cada anillo, de adentro hacia afuera: `r₀ + i·Δ`."""
        spacing = self.ring_spec.spacing
        return [self.spec.radius + i * spacing for i in range(1, self.rings + 1)]

    @property
    def invulnerable(self) -> bool:
        """Si acaba de perder un anillo, y todavía nada lo toca."""
        return self.invulnerable_steps > 0

    @property
    def velocity(self) -> Vector2:
        """La velocidad del último `step`, en unidades / s."""
        return (self.position - self.previous) / STEP

    def step(self, intent: Vector2) -> None:
        """Avanza un paso: `intent · speed · STEP`, con `intent` recortada a largo 1.

        Una intención menor que 1 (el stick a medias) avanza menos. Solo se recorta lo
        que pasa de 1, para que nada mueva al jugador más rápido que `speed`.
        """
        self.invulnerable_steps = max(0, self.invulnerable_steps - 1)
        self.previous = Vector2(self.position)
        self.position += intent.clamp_magnitude(1) * self.spec.speed * STEP

    def break_ring(self) -> None:
        """Rompe el anillo de afuera, y deja al jugador invulnerable un rato."""
        self.rings -= 1
        self.invulnerable_steps = round(self.ring_spec.invulnerability / STEP)
