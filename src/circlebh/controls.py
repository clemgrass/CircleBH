"""La intención de movimiento: teclas y ejes del control convertidos en un `Vector2`.

La intención mide de 0 a 1 y usa las coordenadas de `world`, con Y hacia arriba.
`world` no sabe de dónde viene: aquí se juntan el teclado, el stick y la cruceta.
Leer los dispositivos es trabajo de `scenes/`; este módulo solo hace las cuentas.
"""

import re
from typing import Literal

import pygame
from pygame.math import Vector2

AXIS_MAX = 32767
"""El valor máximo de un eje del control en SDL. El mínimo es −32768."""


def keyboard_intent(*, left: bool, right: bool, up: bool, down: bool) -> Vector2:
    """Cuatro direcciones apretadas o no, en una intención de largo 0 o 1.

    La diagonal se normaliza: si no, avanzaría √2 veces más rápido.
    Sirve igual para la cruceta del control.
    """
    intent = Vector2(int(right) - int(left), int(up) - int(down))
    if intent.length_squared() > 0:
        intent.normalize_ip()
    return intent


def axis_to_unit(raw: int) -> float:
    """Un eje del control, de −32768 a 32767, en −1..1."""
    return max(raw / AXIS_MAX, -1.0)


def stick_intent(x: float, y: float, deadzone: float) -> Vector2:
    """La posición del stick, con cada eje en −1..1, en una intención de largo 0 a 1.

    - La Y se invierte: el stick da Y positiva hacia abajo, y `world` la usa hacia arriba.
    - Dentro de la zona muerta (un círculo de radio `deadzone`), da cero.
    - Fuera, reescala el largo para que el borde de la zona muerta valga 0 y el tope, 1.
    - La dirección no cambia.
    """
    intent = Vector2(x, -y)
    length = intent.length()
    if length <= deadzone:
        return Vector2()
    scaled = min((length - deadzone) / (1 - deadzone), 1.0)
    return intent * (scaled / length)


RESTART_BUTTONS = (pygame.CONTROLLER_BUTTON_A, pygame.CONTROLLER_BUTTON_X)
"""Los botones que reinician, con el layout con nombre de SDL (ADR 0019).

A es el de abajo y X, el de la izquierda. Así "X" sirve en los dos controles comunes:
en PlayStation es la ✕ (A en SDL), y en Xbox, la X. De paso, el □ y la A también.
"""


def is_restart(event: pygame.event.Event) -> bool:
    """Si el evento pide reiniciar: apretar R, o un botón de `RESTART_BUTTONS`."""
    return (event.type == pygame.KEYDOWN and event.key == pygame.K_r) or (
        event.type == pygame.CONTROLLERBUTTONDOWN and event.button in RESTART_BUTTONS
    )


type HandCommand = Literal[
    "left", "right", "flip_up", "flip_down", "choose", "reroll", "banish"
]


"""Lo que se puede hacer con la mano abierta: moverse entre tarjetas, darlas vuelta
hacia arriba o hacia abajo, elegir, cambiar la mano entera o sacar una tarjeta."""

HAND_KEYS: dict[int, HandCommand] = {
    pygame.K_LEFT: "left",
    pygame.K_a: "left",
    pygame.K_RIGHT: "right",
    pygame.K_d: "right",
    pygame.K_UP: "flip_up",
    pygame.K_w: "flip_up",
    pygame.K_DOWN: "flip_down",
    pygame.K_s: "flip_down",
    pygame.K_RETURN: "choose",
    pygame.K_KP_ENTER: "choose",
    pygame.K_r: "reroll",
    pygame.K_b: "banish",
}
"""Las teclas de la mano (decisión 8). R y B no chocan con nada: R reinicia solo
después de morir, y con la mano abierta no se puede estar muerto."""

HAND_BUTTONS: dict[int, HandCommand] = {
    pygame.CONTROLLER_BUTTON_DPAD_LEFT: "left",
    pygame.CONTROLLER_BUTTON_DPAD_RIGHT: "right",
    pygame.CONTROLLER_BUTTON_DPAD_UP: "flip_up",
    pygame.CONTROLLER_BUTTON_DPAD_DOWN: "flip_down",
    pygame.CONTROLLER_BUTTON_A: "choose",
    pygame.CONTROLLER_BUTTON_Y: "reroll",
    pygame.CONTROLLER_BUTTON_X: "banish",
}
"""Los botones de la mano, con el layout con nombre de SDL (ADR 0019): se elige con el
de abajo, se cambia la mano con el de arriba y se saca una tarjeta con el de la
izquierda."""


def hand_command(event: pygame.event.Event) -> HandCommand | None:
    """La orden de la mano que da una tecla o un botón apretado, o `None`."""
    if event.type == pygame.KEYDOWN:
        return HAND_KEYS.get(event.key)
    if event.type == pygame.CONTROLLERBUTTONDOWN:
        return HAND_BUTTONS.get(event.button)
    return None


STICK_STEP = 0.5
"""Cuánto hay que inclinar el stick, de 0 a 1, para que cuente como una flecha."""


class StickSteps:
    """El stick izquierdo como flechas: una orden cada vez que un eje cruza
    `STICK_STEP` hacia afuera. Mantenerlo inclinado no repite; hay que volver.

    Hay uno solo para todo el juego, y lee todos los eventos, también durante la partida.
    Con uno por menú, el que se abre con el stick inclinado lo supondría centrado, y su
    primer temblor movería la elección."""

    def __init__(self) -> None:
        self._sides: dict[tuple[int, int], int] = {}
        """Hacia qué lado está cada eje de cada control: −1, 0 o 1."""

    def command(self, event: pygame.event.Event) -> HandCommand | None:
        """La orden que da `event`, si es un eje del stick izquierdo que cruzó."""
        if event.type != pygame.CONTROLLERAXISMOTION:
            return None
        if event.axis == pygame.CONTROLLER_AXIS_LEFTX:
            commands: tuple[HandCommand, HandCommand] = ("left", "right")
        elif event.axis == pygame.CONTROLLER_AXIS_LEFTY:
            # SDL da la Y positiva hacia abajo.
            commands = ("flip_up", "flip_down")
        else:
            return None
        value = axis_to_unit(event.value)
        side = (value >= STICK_STEP) - (value <= -STICK_STEP)
        key = (event.instance_id, event.axis)
        before = self._sides.get(key, 0)
        self._sides[key] = side
        if side == 0 or side == before:
            return None
        return commands[0] if side < 0 else commands[1]


type MenuCommand = Literal["up", "down", "left", "right", "choose", "back"]
"""Lo que se puede hacer en un menú."""

MENU_KEYS: dict[int, MenuCommand] = {
    pygame.K_UP: "up",
    pygame.K_w: "up",
    pygame.K_DOWN: "down",
    pygame.K_s: "down",
    pygame.K_LEFT: "left",
    pygame.K_a: "left",
    pygame.K_RIGHT: "right",
    pygame.K_d: "right",
    pygame.K_RETURN: "choose",
    pygame.K_KP_ENTER: "choose",
    pygame.K_SPACE: "choose",
    pygame.K_ESCAPE: "back",
}
MENU_BUTTONS: dict[int, MenuCommand] = {
    pygame.CONTROLLER_BUTTON_DPAD_UP: "up",
    pygame.CONTROLLER_BUTTON_DPAD_DOWN: "down",
    pygame.CONTROLLER_BUTTON_DPAD_LEFT: "left",
    pygame.CONTROLLER_BUTTON_DPAD_RIGHT: "right",
    pygame.CONTROLLER_BUTTON_A: "choose",
    pygame.CONTROLLER_BUTTON_B: "back",
}
MENU_STICK: dict[HandCommand, MenuCommand] = {
    "flip_up": "up",
    "flip_down": "down",
    "left": "left",
    "right": "right",
}
"""El stick en un menú: `StickSteps` da las órdenes de la mano."""


def menu_command(
    event: pygame.event.Event, moved: HandCommand | None
) -> MenuCommand | None:
    """La orden de menú que da una tecla, un botón o el stick, o `None`. `moved` es la
    que dio el stick con este mismo evento (`StickSteps`)."""
    if event.type == pygame.KEYDOWN:
        return MENU_KEYS.get(event.key)
    if event.type == pygame.CONTROLLERBUTTONDOWN:
        return MENU_BUTTONS.get(event.button)
    return MENU_STICK.get(moved) if moved is not None else None


def is_pause(event: pygame.event.Event) -> bool:
    """Si el evento pide pausar: Escape, P o Start, o si la ventana perdió el foco."""
    if event.type == pygame.KEYDOWN:
        return event.key in (pygame.K_ESCAPE, pygame.K_p)
    if event.type == pygame.CONTROLLERBUTTONDOWN:
        return bool(event.button == pygame.CONTROLLER_BUTTON_START)
    return bool(event.type == pygame.WINDOWFOCUSLOST)


SEED_DIGITS = 10
"""Las cifras que caben en una semilla escrita: las de 2³² − 1."""


def edit_seed(text: str, event: pygame.event.Event) -> str:
    """La semilla que se está escribiendo, después de una tecla: una cifra se suma y
    Backspace borra la última. Cualquier otra no la cambia."""
    if event.type != pygame.KEYDOWN:
        return text
    if event.key == pygame.K_BACKSPACE:
        return text[:-1]
    # `isdecimal` y no `isdigit`: "²" es un dígito para Python, pero `int` no lo lee.
    typed = str(event.unicode)
    if typed.isdecimal() and len(text) < SEED_DIGITS:
        return text + typed
    return text


def seed_in(text: str) -> str:
    """La primera semilla que haya en un texto pegado, como el que copia la pantalla
    final, o vacío si no hay."""
    found = re.search(r"[0-9]+", text)
    return found.group()[:SEED_DIGITS] if found else ""


def combine(*intents: Vector2) -> Vector2:
    """Suma las intenciones de todas las fuentes y recorta el resultado a largo 1."""
    total = sum(intents, Vector2())
    return total.clamp_magnitude(1)
