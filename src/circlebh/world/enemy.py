"""Los enemigos: figuras hechas de líneas (`world/figures.py`), que se mueven por sus
patrones, con inercia y roce (ADR 0021), y algunos giran (ADR 0027). Algunos tienen
acciones, como la embestida, que pueden apagar sus patrones (`world/actions.py`).

Cada línea es una parte del enemigo: la bala quita la que golpea, y sin líneas el enemigo
muere. Chocan por sus líneas, y el círculo envolvente es el primer descarte (ADR 0020).
"""

import bisect
from collections.abc import Collection, Mapping

from pygame.math import Vector2

from circlebh.balance import CircleShape, EnemySpec, NestedShape, SegmentShape
from circlebh.world.actions import make_action
from circlebh.world.clock import STEP
from circlebh.world.collisions import (
    circles_touch,
    closest_point_on_segment,
    segment_circle_entry,
    segment_distance,
    segment_touches_circle,
)
from circlebh.world.danger import NEUTRAL, Danger
from circlebh.world.figures import is_regular, layer_edges, local_lines
from circlebh.world.patterns import Context, make_pattern
from circlebh.world.polygon import ENVELOPE_SLACK, edge_sectors, first_crossing
from circlebh.world.rigid import center_of_mass, lines_to_world, rotate, to_local


def check_masses(enemies: Mapping[str, EnemySpec]) -> None:
    """Rechaza al crear el mundo una masa por línea que no sea positiva, nombrando a su
    enemigo: con masa 0, `Coulomb` dividiría por cero."""
    for name, spec in enemies.items():
        if spec.mass_per_line <= 0:
            raise ValueError(
                f"enemies.{name}.mass_per_line: tiene que ser mayor que 0, no"
                f" {spec.mass_per_line}"
            )


class Enemy:
    """Un enemigo, en coordenadas del plano."""

    def __init__(
        self, spec: EnemySpec, position: Vector2, danger: Danger = NEUTRAL
    ) -> None:
        self.spec = spec
        self.danger = danger
        """El peligro de este paso: el mundo lo pone igual en todos (ADR 0037). Vive aquí
        y no en una copia de `spec`, porque la fusión compara specs."""
        self.position = Vector2(position)
        self.previous = Vector2(position)
        """Dónde estaba antes del último `step`. Lo usa el tramo relativo de `hit_by`."""
        self.figure = local_lines(spec.shape, spec.radius)
        """Las líneas de su figura entera, en el marco de la figura: desde su centro y
        sin girar (`world/figures.py`). No cambian."""
        self.edges = list(range(spec.shape.line_count))
        """Los índices de las líneas que le quedan en `figure`, de menor a mayor."""
        self.restored_at: dict[int, int] = {}
        """En qué paso del mundo volvió cada línea recuperada. El render la funde desde
        ahí (decisión 66 de la spec de la 0.2.0)."""
        self.velocity = Vector2()
        """Unidades del plano por segundo. Parte quieto."""
        self.angle = 0.0
        """Su orientación `θ`, en radianes y antihoraria. Todos parten en 0."""
        self.previous_angle = 0.0
        """Su orientación antes del último `step`. La usa `hit_by`, como `previous`."""
        self.omega = spec.spin
        """Su velocidad angular `ω`, en rad/s. Parte en `spec.spin`. Un empujón de lado
        la cambia (P7), y el roce la devuelve a `spec.spin` (`step`)."""
        self.offset = Vector2()
        """Dónde queda el centro de la figura visto desde `position`, en el marco del
        enemigo. Parte en 0. Si gira y pierde una línea, `position` pasa a su nuevo
        centro de masa, y esto guarda cuánto se corrió (ADR 0027)."""
        self._radius = spec.radius
        self.patterns = [make_pattern(pattern) for pattern in spec.patterns]
        """Su conducta: instancias propias de los patrones de su tipo (ADR 0021)."""
        self.actions = [make_action(action) for action in spec.actions]
        """Sus acciones, con su propio estado: lo que hace y no es una fuerza."""
        layers = spec.shape.layers if isinstance(spec.shape, NestedShape) else ()
        self.standing = set(range(len(layers)))
        """Las capas del jefe que siguen en pie. Vacío en los demás (`world/boss.py`)."""
        self.wave: int | None = None
        """La oleada a la que pertenece: el índice de su sección `wave`, o `None`. La
        oleada no se limpia mientras quede uno vivo con su etiqueta."""

    @property
    def mass(self) -> float:
        """`mass_per_line` por las líneas que le quedan (ADR 0021 y 0027)."""
        return self.spec.mass_per_line * len(self.edges)

    @property
    def charge(self) -> float:
        """`charge_per_line` por las líneas que le quedan. Como la masa también depende
        de sus líneas, un herido empuja menos, y a él lo empujan igual.

        Una acción puede escalarla, como el círculo, que atrae mientras se lleva a la
        masa crítica (decisión 57)."""
        if not self.actions:
            # El caso de casi todo el enjambre: sin el generador de abajo, que `Coulomb`
            # pide por cada vecino.
            return self.spec.charge_per_line * len(self.edges)
        scale = next(
            (a.charge_scale for a in self.actions if a.charge_scale is not None), 1.0
        )
        return scale * self.spec.charge_per_line * len(self.edges)

    @property
    def radius(self) -> float:
        """Radio del círculo envolvente, en torno a `position`. No es un hitbox.

        Sin giro, es el de la figura completa y no se achica: las líneas que quedan no
        se mueven. Con giro, al perder una línea, es la distancia del centro de masa
        nuevo al extremo más lejano de las que quedan."""
        return self._radius

    @property
    def alive(self) -> bool:
        """Vive mientras le quede alguna línea."""
        return bool(self.edges)

    @property
    def broken(self) -> int:
        """Cuántas capas del jefe se quebraron. 0 en los demás."""
        shape = self.spec.shape
        if not isinstance(shape, NestedShape):
            return 0
        return len(shape.layers) - len(self.standing)

    @property
    def stray(self) -> bool:
        """Si es una línea suelta, la que dona el regenerador: el único segmento del
        balance. No es enjambre: no cuenta para la masa crítica, y no se cura."""
        return isinstance(self.spec.shape, SegmentShape)

    @property
    def wounded(self) -> bool:
        """Vivo y con alguna línea menos que su figura entera. El jefe, que alguna de
        sus capas en pie: una quebrada no vuelve (ADR 0036)."""
        shape = self.spec.shape
        whole = (
            sum(shape.layers[i].sides for i in self.standing)
            if isinstance(shape, NestedShape)
            else shape.line_count
        )
        return 0 < len(self.edges) < whole

    @property
    def missing(self) -> set[int]:
        """Las líneas que le faltan y pueden volver."""
        shape = self.spec.shape
        if isinstance(shape, NestedShape):
            layers = layer_edges(shape)
            whole = {k for i in self.standing for k in layers[i]}
        else:
            whole = set(range(shape.line_count))
        return whole - set(self.edges)

    def remove_edge(self, k: int) -> None:
        """Quita la línea `k`: una bala la golpeó.

        Sin giro, nada más cambia (spec de la 0.1.0, decisión 15). Con giro, el resto
        sigue con el mismo `ω`, como un cuerpo que se rompe, y gira en torno a su nuevo
        centro de masa `c'` (L2 del ADR 0027):

        - `position` pasa a `c'`, y `previous` se corre igual, con la pose de antes.
          Así las líneas no se mueven en el plano, ni en la pose de antes del paso.
        - `velocity` pasa a la que tenía ese punto: `v + ω × (c' − c)`.
        """
        self.edges.remove(k)
        if self.edges:
            self._recenter()

    def drop_edges(self, edges: Collection[int]) -> None:
        """Quita todas las líneas `edges` de una vez, como `remove_edge` con cada una:
        la capa del jefe que se quiebra."""
        self.edges = [k for k in self.edges if k not in edges]
        if self.edges:
            self._recenter()

    def remove_edges(self, k: int, count: int) -> list[int]:
        """Quita la línea `k` y `count − 1` más, alternando entre la siguiente y la
        anterior en el anillo de las que le quedan (P2). Si le quedan menos, quita las
        que haya. Devuelve las quitadas, en orden."""
        ring = list(self.edges)
        start = ring.index(k)
        order = [k]
        for step in range(1, len(ring)):
            for neighbor in (
                ring[(start + step) % len(ring)],
                ring[(start - step) % len(ring)],
            ):
                if neighbor not in order:
                    order.append(neighbor)
        removed = order[: max(1, count)]
        for edge in removed:
            self.remove_edge(edge)
        return removed

    def restore_edge(self, k: int, step: int) -> None:
        """Devuelve la línea `k`, que volvió en el paso `step` del mundo.

        Es lo inverso de `remove_edge`, con la misma cuenta: con giro, `position` pasa al
        centro de masa de las líneas que tiene ahora. La línea que vuelve corre ese
        centro hacia ella, así que `c' − c` sale con el signo contrario al de perderla, y
        ninguna línea se mueve en el plano."""
        if k not in self.missing:
            raise ValueError(f"restore_edge: la línea {k} no le falta a este enemigo")
        bisect.insort(self.edges, k)
        self.restored_at[k] = step
        self._recenter()

    def _recenter(self) -> None:
        """Con giro, pasa `position` al centro de masa de las líneas que le quedan."""
        # Un anclado no gira (ver `step`), así que tampoco se recentra. Uno que no gira,
        # porque nunca giró o porque nadie lo empujó de lado (P7), tampoco.
        if self.omega == 0 or self.spec.anchored:
            return
        # `shift` es `c' − c` en el marco del enemigo, y `moved`, en el plano.
        shift = center_of_mass(self._local_lines())
        moved = rotate(shift, self.angle)
        self.offset -= shift
        self.position += moved
        self.previous += rotate(shift, self.previous_angle)
        self.velocity += self.omega * Vector2(-moved.y, moved.x)
        self._radius = max(p.length() for line in self._local_lines() for p in line)

    def _local_lines(self) -> list[tuple[Vector2, Vector2]]:
        """Las líneas que le quedan, en el marco del enemigo: desde `position`, sin
        girar. El círculo no tiene segmentos: su única línea es curva."""
        if isinstance(self.spec.shape, CircleShape):
            return []
        return [
            (a + self.offset, b + self.offset)
            for a, b in (self.figure[k] for k in self.edges)
        ]

    def lines(self) -> list[tuple[Vector2, Vector2]]:
        """Las líneas que le quedan, en coordenadas del plano, giradas en `angle`."""
        return self.lines_at(self.position, self.angle)

    def lines_at(
        self, position: Vector2, angle: float
    ) -> list[tuple[Vector2, Vector2]]:
        """Las líneas que le quedan, si estuviera en otra pose. La usa el dibujo, que
        muestra un punto entre los dos últimos pasos (ADR 0038)."""
        return lines_to_world(self._local_lines(), position, angle)

    def touches(self, center: Vector2, radius: float) -> bool:
        """Si alguna de sus líneas toca al círculo de `center` y `radius`.

        Primero descarta con el círculo envolvente; solo si lo toca, prueba cada línea.
        Un círculo dentro del enemigo que no toca ninguna línea no lo toca. El enemigo
        círculo choca como círculo: su línea es el envolvente.
        """
        if isinstance(self.spec.shape, CircleShape):
            return circles_touch(center, radius, self.position, self.radius)
        if not circles_touch(
            center, radius, self.position, self.radius + ENVELOPE_SLACK
        ):
            return False
        return any(
            segment_touches_circle(a, b, center, radius) for a, b in self.lines()
        )

    def hit_by(self, start: Vector2, end: Vector2) -> tuple[float, int] | None:
        """La primera línea que cruza el tramo de una bala en el último paso, como `(t, k)`.

        `start` y `end` son dónde estaba la bala antes y después del paso. El tramo se
        mide en el marco del enemigo, que también se movió: `start` con la pose de antes
        y `end` con la de ahora, `R(−θ)·(p − c)`. Así un enemigo que avanza hacia la
        bala no la deja pasar entre dos pasos.

        Sin giro, ese tramo es exacto. Con giro, el camino de la bala en el marco del
        enemigo es una curva, y el tramo recto entre sus extremos se aparta de ella a lo
        más `(2·|ω·dt|·|Δr| + (ω·dt)²·|r|) / 8` (ADR 0027).
        """
        # Del marco del enemigo, centrado en `position`, al de la figura, donde están
        # sus líneas.
        relative_start = (
            to_local(start, self.previous, self.previous_angle) - self.offset
        )
        relative_end = to_local(end, self.position, self.angle) - self.offset
        shape = self.spec.shape
        if isinstance(shape, CircleShape):
            # Su única línea es el borde: el golpe es donde el tramo entra al círculo.
            # Sin ella, ya murió en este paso: una segunda bala no lo golpea.
            if not self.edges:
                return None
            t = segment_circle_entry(
                relative_start, relative_end, Vector2(), self.spec.radius
            )
            return None if t is None else (t, 0)
        if not segment_touches_circle(
            relative_start, relative_end, Vector2(), self.spec.radius + ENVELOPE_SLACK
        ):
            return None
        # Los sectores ordenan solo las aristas de un polígono regular (ADR 0020). En
        # otra figura, una línea cruza varios sectores: se revisan todas (F1, ADR 0027).
        if is_regular(shape):
            sectors = edge_sectors(relative_start, relative_end, shape.vertices)
            candidates = [k for k in sectors if k in self.edges]
        else:
            candidates = self.edges
        return first_crossing(
            relative_start, relative_end, {k: self.figure[k] for k in candidates}
        )

    @property
    def inertia(self) -> float:
        """El momento de inercia de sus líneas en torno a `position`: cada línea, de
        masa `mass_per_line` y largo `L`, aporta `m·(L²/12 + d²)`, con `d` la distancia
        de su punto medio. El círculo es un anillo: `M·R²`."""
        m = self.spec.mass_per_line
        if isinstance(self.spec.shape, CircleShape):
            return self.mass * self.spec.radius**2
        return sum(
            m * ((b - a).length_squared() / 12 + ((a + b) / 2).length_squared())
            for a, b in self._local_lines()
        )

    def apply_impulse(self, impulse: Vector2, point: Vector2) -> None:
        """Un golpe que empuja (P7): `Δv = J/M` y `Δω = (r × J)/I`, con `r` desde
        `position` hasta `point`. Un anclado no se mueve. El tope de rapidez de `step`
        sigue valiendo."""
        if self.spec.anchored or not self.edges:
            return
        self.velocity += impulse / self.mass
        inertia = self.inertia
        if inertia > 0:
            self.omega += (point - self.position).cross(impulse) / inertia

    def line_normal(self, k: int, point: Vector2 | None = None) -> Vector2:
        """La normal de la línea `k` en el plano, de largo 1 y hacia afuera: desde el
        centro de la figura hacia la línea. La usan el rebote y la refracción (P4 y
        P6). En el círculo, la línea es su borde y no tiene una sola normal: es la que
        sale del centro hacia `point`, el golpe. Sin golpe, o con el golpe en el centro,
        la que mira hacia `+x` del enemigo."""
        if isinstance(self.spec.shape, CircleShape):
            if point is not None and point.distance_squared_to(self.position) > 0:
                return (point - self.position).normalize()
            return rotate(Vector2(1, 0), self.angle)
        a, b = self.figure[k]
        a, b = a + self.offset, b + self.offset
        normal = Vector2(-(b - a).y, (b - a).x).normalize()
        center = self.offset
        if normal.dot((a + b) / 2 - center) < 0:
            normal = -normal
        return rotate(normal, self.angle)

    def touched_by(
        self, start: Vector2, end: Vector2, radius: float
    ) -> tuple[float, int] | None:
        """Como `hit_by`, para una bala de radio `radius` (V12): la línea que su tramo
        toca a menos de `radius`, como `(t, k)`. Con radio 0 es `hit_by`.

        El tramo se mide en el marco del enemigo, como en `hit_by`. Si toca varias
        líneas, gana la de menor `t`, la fracción del tramo donde está más cerca.
        """
        if radius <= 0:
            return self.hit_by(start, end)
        relative_start = (
            to_local(start, self.previous, self.previous_angle) - self.offset
        )
        relative_end = to_local(end, self.position, self.angle) - self.offset
        if isinstance(self.spec.shape, CircleShape):
            if not self.edges:
                return None
            reach = self.spec.radius + radius
            t = segment_circle_entry(relative_start, relative_end, Vector2(), reach)
            return None if t is None else (t, 0)
        envelope = self.spec.radius + ENVELOPE_SLACK + radius
        if not segment_touches_circle(
            relative_start, relative_end, Vector2(), envelope
        ):
            return None
        # Una línea más lejos del inicio que todo el tramo más el radio no se puede tocar.
        # `ENVELOPE_SLACK` deja del lado seguro el redondeo.
        reach = radius + relative_start.distance_to(relative_end) + ENVELOPE_SLACK
        best: tuple[float, int] | None = None
        for k in self.edges:
            a, b = self.figure[k]
            nearest = closest_point_on_segment(relative_start, a, b)
            if relative_start.distance_to(nearest) > reach:
                continue
            distance, t = segment_distance(relative_start, relative_end, a, b)
            if distance <= radius and (best is None or t < best[0]):
                best = (t, k)
        return best

    def acceleration(self, context: Context) -> Vector2:
        """La suma de lo que aporta cada patrón, menos el roce: `a = Σ patrón − γ·v`.

        Si una acción apaga los patrones, queda solo el roce."""
        total = -self.velocity * self.spec.friction
        if any(action.controls_motion for action in self.actions):
            return total
        for pattern in self.patterns:
            total += pattern.acceleration(self, context)
        return total

    def step(self, acceleration: Vector2) -> None:
        """Avanza un paso con Euler semi-implícito: primero la velocidad, después la
        posición con la velocidad nueva.

        `v ← v + a·dt`, acotada a `speed` (por el peligro, en el infinito), y
        `p ← p + v·dt`. Es estable con roce, y el tope hace que nadie avance más de
        `speed·dt` por paso, aunque una fuerza sea enorme.
        El giro avanza igual: `θ ← θ + ω·dt`. El giro de más que dio un empujón (P7) se
        frena con el mismo roce: `ω ← ω + (spin − ω)·γ·dt`. Sin empujones, `ω = spin` y
        no cambia (ADR 0027).

        Si una acción fija la velocidad, como la embestida, `v` es esa, sin tope. Si fija
        el giro, como el triángulo que te mira, `ω` es ese en este paso.

        Un anclado no se mueve: su pose de antes pasa a ser la de ahora, y `v` queda en 0.
        """
        self.previous = Vector2(self.position)
        self.previous_angle = self.angle
        if self.spec.anchored:
            self.velocity = Vector2()
            return
        turn = next((a.omega for a in self.actions if a.omega is not None), self.omega)
        self.angle += turn * STEP
        self.omega += (self.spec.spin - self.omega) * min(
            1.0, self.spec.friction * STEP
        )
        imposed = next(
            (a.velocity for a in self.actions if a.velocity is not None), None
        )
        if imposed is not None:
            self.velocity = Vector2(imposed)
        else:
            self.velocity = (self.velocity + acceleration * STEP).clamp_magnitude(
                self.spec.speed * self.danger.speed
            )
        self.position = self.position + self.velocity * STEP
