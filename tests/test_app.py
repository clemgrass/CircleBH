"""Tests de cómo llega el stick a los menús. Las escenas no se testean (ADR 0007): esto
reproduce un bug que estaba en el cableado, y no en `StickSteps`."""

from dataclasses import replace

import pygame
import pytest

from circlebh.cli import parse_args
from circlebh.scenes.app import App
from circlebh.scenes.game import GameScene
from circlebh.scenes.menu import MenuScene
from circlebh.settings import load_settings

X, Y = pygame.CONTROLLER_AXIS_LEFTX, pygame.CONTROLLER_AXIS_LEFTY


def eje(axis: int, value: int) -> pygame.event.Event:
    return pygame.event.Event(
        pygame.CONTROLLERAXISMOTION, instance_id=0, axis=axis, value=value
    )


def tecla(key: int) -> pygame.event.Event:
    return pygame.event.Event(pygame.KEYDOWN, key=key, unicode="", mod=0)


@pytest.fixture
def app() -> App:
    settings = load_settings()
    settings = replace(settings, audio=replace(settings.audio, music=False))
    return App(parse_args(["--seed", "1"]), settings, None)


def en_pausa(app: App) -> GameScene:
    app.handle_event(tecla(pygame.K_ESCAPE))
    assert isinstance(app.scene, GameScene)
    assert app.scene.pause_menu is not None
    return app.scene


def test_pausar_con_el_stick_inclinado_no_mueve_la_eleccion(app: App) -> None:
    # Lo encontró la revisión: jugando se viene con el stick inclinado, y su primer
    # temblor después de pausar pasaba de "Seguir" a "Otra partida".
    app.play(1)
    app.handle_event(eje(Y, 30000))
    scene = en_pausa(app)
    app.handle_event(eje(Y, 30500))
    assert scene.pause_menu is not None
    assert scene.pause_menu.selected == 0


def test_soltar_el_stick_y_volver_a_inclinarlo_si_mueve(app: App) -> None:
    app.play(1)
    app.handle_event(eje(Y, 30000))
    scene = en_pausa(app)
    app.handle_event(eje(Y, 0))
    app.handle_event(eje(Y, 30000))
    assert scene.pause_menu is not None
    assert scene.pause_menu.selected == 1


def test_el_stick_que_abrio_el_cuaderno_no_cambia_de_pagina(app: App) -> None:
    # Borde: sin partida de por medio, de una lista a otra del menú.
    scene = app.scene
    assert isinstance(scene, MenuScene)
    app.handle_event(eje(X, 30000))
    scene.menu.selected = 2
    app.handle_event(tecla(pygame.K_RETURN))
    app.handle_event(eje(X, 30500))
    assert scene.notebook is not None
    assert scene.notebook.page == 0
