"""Reloj de pasos fijos (ADR 0005).

La lógica del juego siempre avanza en pasos de `STEP` segundos, sin importar los FPS.
El tiempo real se acumula y se convierte en pasos; lo que sobra queda para el frame siguiente.
"""

from collections.abc import Iterable

STEP = 1 / 60
"""Duración de un paso de la lógica, en segundos."""

MAX_FRAME = 0.25
"""Tope del tiempo real de un frame: una pausa larga no hace correr cientos de pasos de golpe."""


class FixedStepClock:
    """Convierte el tiempo real de cada frame en una cantidad entera de pasos de `STEP`."""

    def __init__(self) -> None:
        self._accumulator = 0.0

    def advance(self, real_dt: float, speed: float = 1.0) -> int:
        """Suma `real_dt` segundos reales y devuelve cuántos pasos de `STEP` hay que dar ahora.

        Contrato:
        - `real_dt` se topa en `MAX_FRAME` y recién después se multiplica por `speed`:
          el tope es del tiempo real (ADR 0005), así que `--speed` no queda limitado por él.
        - Devuelve la cantidad de pasos completos que caben en el acumulador.
        - El resto (menos de un paso) queda guardado para la próxima llamada.
        """
        self._accumulator += min(real_dt, MAX_FRAME) * speed
        steps = 0
        while self._accumulator >= STEP:
            self._accumulator -= STEP
            steps += 1
        return steps

    @property
    def alpha(self) -> float:
        """Qué parte del paso siguiente ya transcurrió, en `[0, 1)`. El dibujo la usa
        para mostrar un punto entre los dos últimos pasos (ADR 0038)."""
        return self._accumulator / STEP


def step_fraction(distance: float, given: int) -> float:
    """Dónde dibujar entre el paso `given − 1` y el `given`, de 0 a 1, cuando el mundo
    lleva recorrido `distance`, en pasos: es lo que `distance` pasa de `given`.

    Jugando a velocidad normal es `FixedStepClock.alpha`. Con el mundo frenando o
    arrancando, `distance` sale de su rampa, y la cámara lenta se ve continua."""
    return min(1.0, max(0.0, distance - given))


def slowdown_distance(scene_time: float, freeze_steps: int) -> float:
    """Lo que recorrió el mundo en el frenado, en pasos y con decimales: la integral que
    `slowdown_steps` cuenta entera. `scene_time` va en pasos de escena."""
    if freeze_steps <= 0:
        return 0.0
    j = min(scene_time, 2 * freeze_steps)
    return j - j * j / (4 * freeze_steps)


def slowdown_steps(scene_steps: int, freeze_steps: int) -> int:
    """Cuántos pasos del frenado lleva dados el mundo tras `scene_steps` pasos de la
    escena (spec de la 0.3.0, decisión 11).

    La velocidad del mundo baja en línea recta de 1 a 0 en `T = 2N` pasos de escena,
    con `N = freeze_steps`. Lo recorrido es la integral, `d(j) = j − j²/(2T)`, que llega
    a `N` justo en `T`: cada paso del mundo queda más separado que el anterior. Se
    cuenta con enteros, `⌊(4N·j − j²) / 4N⌋`, sin error de redondeo.
    """
    if freeze_steps <= 0:
        return 0
    span = 4 * freeze_steps
    j = min(scene_steps, 2 * freeze_steps)
    return (span * j - j * j) // span


def slowdown_rate(scene_steps: int, freeze_steps: int) -> float:
    """La velocidad del mundo en el frenado, tras `scene_steps` pasos de escena: baja en
    línea recta de 1 a 0 en `2N` pasos, con `N = freeze_steps`. Es la derivada de lo
    que recorre `slowdown_steps`. Con `N = 0` no hay frenado: el mundo ya está quieto.

    La usa la música, que suena a la velocidad del mundo (decisión 16 de la spec)."""
    if freeze_steps <= 0:
        return 0.0
    return max(0.0, 1 - scene_steps / (2 * freeze_steps))


def resume_rate(scene_steps: int, total: int) -> float:
    """La velocidad del mundo en el arranque después de la mano, tras `scene_steps` pasos
    de escena: sube en línea recta de 0 a 1 en `total` pasos (#124). Con `total = 0` no
    hay arranque: el mundo vuelve a su velocidad de golpe."""
    if total <= 0:
        return 1.0
    return min(1.0, scene_steps / total)


def resume_distance(scene_time: float, total: int) -> float:
    """Lo que recorre el mundo en el arranque, en pasos: la integral de `resume_rate`,
    `j²/(2T)` hasta `T`, y desde ahí a velocidad 1."""
    if total <= 0:
        return scene_time
    j = min(scene_time, total)
    return j * j / (2 * total) + max(0.0, scene_time - total)


def resume_steps(scene_steps: int, total: int) -> int:
    """Cuántos pasos dio el mundo tras `scene_steps` pasos de escena del arranque. Se
    cuenta con enteros, `⌊j² / 2T⌋`, como el frenado."""
    if total <= 0:
        return scene_steps
    j = min(scene_steps, total)
    return j * j // (2 * total) + max(0, scene_steps - total)


def capture_steps(times: Iterable[float]) -> list[int]:
    """Convierte tiempos en segundos al número del paso más cercano, en el mismo orden.

    Redondea en vez de truncar: 2,05 s son 123 pasos, pero `2.05 / STEP` da 122.99999999999999.
    """
    return [round(t / STEP) for t in times]
