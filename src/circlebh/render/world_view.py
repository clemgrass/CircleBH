"""Dibuja lo que hay en `world` sobre el plano, a través de la cámara."""

import pygame
from pygame.math import Vector2

from circlebh.balance import CircleShape, NestedShape, VanishEnd
from circlebh.render.glow import draw_glow
from circlebh.render.palette import Palette
from circlebh.viewport import Viewport, between
from circlebh.world.actions import Barrage
from circlebh.world.bullets import Bullet
from circlebh.world.clock import STEP
from circlebh.world.enemy import Enemy
from circlebh.world.figures import local_lines
from circlebh.world.game import World

BULLET_DRAW_RADIUS = 3.0
"""Radio con que se dibuja la bala, en unidades del plano. Solo es visual: para chocar,
la bala es un punto."""
ENEMY_LINE_WIDTH = 2.0
"""Grosor de las líneas del enemigo, en unidades del plano: escala con la cámara."""
ORB_RADIUS = 2.5
"""Radio del punto de experiencia, relleno con el trazo, en unidades del plano: más chico
que la bala del jugador."""
ORB_GLOW = (10.0, 22.0)
"""Radio del halo del punto, en unidades del plano: del que menos vale al que más vale."""
RING_WIDTH = 2.0
"""Grosor de los anillos de protección y del que revienta, en unidades del plano."""
BLINK_STEPS = 6
"""Cada cuántos pasos cambia el parpadeo de la invulnerabilidad: 0,1 s."""
HITBOX_COLOR = pygame.Color("magenta")
HITBOX_WIDTH = 1.0
"""Grosor del círculo de choque, en unidades del plano: escala con la cámara."""


def _bullet_color(bullet: Bullet, fade: float, palette: Palette) -> pygame.Color:
    """El trazo, o, en el último tramo de una bala que termina con `vanish`, una mezcla
    hacia el fondo según lo que le queda (#123). El mundo solo dice `remaining`: cuándo
    y cómo se apaga es del dibujo, y la bala pega igual mientras se apaga."""
    remaining = bullet.remaining
    if fade <= 0 or remaining >= fade or not isinstance(bullet.spec.end, VanishEnd):
        return palette.foreground
    return palette.background.lerp(palette.foreground, remaining / fade)


def draw_world(
    screen: pygame.Surface,
    world: World,
    viewport: Viewport,
    palette: Palette,
    show_hitboxes: bool,
    fade: float = 0.0,
    fraction: float = 1.0,
) -> None:
    """Dibuja al jugador como un círculo relleno, a cada enemigo con las líneas que le
    quedan, sin relleno, las balas del jugador debajo, como puntos, y las balas enemigas
    encima, con el acento. La gran estrella roja va con el acento: su aviso titila
    encima del jugador, y al irse se apaga hacia el fondo.

    Con `show_hitboxes`, encima va el círculo de cada cuerpo.

    Los puntos de experiencia van abajo de todo: un punto relleno con el trazo y, detrás,
    su luz, que va de verde azulado a azul y crece con lo que vale (ADR 0031).

    Todo lo que se mueve va entre sus dos últimos pasos, en `fraction` (ADR 0038).
    """
    draw_orbs(screen, world, viewport, palette, fraction)
    for weapon in world.weapons:
        for bullet in weapon.bullets:
            pygame.draw.circle(
                screen,
                _bullet_color(bullet, fade, palette),
                viewport.to_screen(between(bullet.previous, bullet.position, fraction)),
                max(BULLET_DRAW_RADIUS, bullet.size) * viewport.scale,
            )

    player = world.player
    player_at = between(player.previous, player.position, fraction)
    draw_player(screen, world, viewport, palette, player_at)
    line_width = viewport.width(ENEMY_LINE_WIDTH)
    for enemy in world.enemies:
        position = between(enemy.previous, enemy.position, fraction)
        angle = enemy.previous_angle + (enemy.angle - enemy.previous_angle) * fraction
        # Lo rojo no choca con los enemigos: los fantasmas van con el acento.
        color = palette.accent if enemy.spec.phantom else palette.foreground
        if isinstance(enemy.spec.shape, CircleShape):
            # Su única línea es curva: un círculo sin relleno, con el mismo trazo.
            pygame.draw.circle(
                screen,
                color,
                viewport.to_screen(position),
                enemy.radius * viewport.scale,
                line_width,
            )
        elif enemy.restored_at:
            # Una línea que vuelve no aparece de golpe: se funde desde el fondo
            # (decisión 66). `lines_at()` sigue el orden de `edges`.
            fade = world.balance.regrow.fade
            lines = enemy.lines_at(position, angle)
            for k, line in zip(enemy.edges, lines, strict=True):
                at = enemy.restored_at.get(k)
                shade = color
                if at is not None:
                    age = (world.steps - at) * STEP
                    shade = palette.background.lerp(color, min(1.0, age / fade))
                draw_lines(screen, viewport, [line], shade, line_width)
        else:
            lines = enemy.lines_at(position, angle)
            draw_lines(screen, viewport, lines, color, line_width)

        draw_warning(screen, world, enemy, position - enemy.position, viewport, palette)

    merge = world.merge
    if merge.blink(world.steps):
        # El aviso: la silueta de la gran estrella, encima del jugador.
        shape, radius = merge.into.shape, merge.into.radius
        silhouette = [
            (player_at + a, player_at + b) for a, b in local_lines(shape, radius)
        ]
        draw_lines(screen, viewport, silhouette, palette.accent, line_width)
    if merge.fading is not None:
        # Se apaga: el acento se mezcla con el fondo hasta desaparecer.
        color = palette.background.lerp(palette.accent, merge.fade(world.steps))
        draw_lines(screen, viewport, merge.fading.lines(), color, line_width)

    # La línea suelta absorbida se apaga hacia el fondo mientras el hueco del herido se
    # enciende: un cross dissolve (decisión 66).
    fade = world.balance.regrow.fade
    for line, at in world.ghosts:
        left = 1.0 - (world.steps - at) * STEP / fade
        shade = palette.background.lerp(palette.foreground, max(0.0, left))
        draw_lines(screen, viewport, [line], shade, line_width)

    # Las balas enemigas van encima de todo, con el acento: lo que mata se ve siempre.
    radius = world.balance.enemy_bullet.radius * viewport.scale
    for enemy_bullet in world.enemy_bullets:
        pygame.draw.circle(
            screen,
            palette.accent,
            viewport.to_screen(
                between(enemy_bullet.previous, enemy_bullet.position, fraction)
            ),
            radius,
        )

    if show_hitboxes:
        # El jugador choca como círculo. Del enemigo se dibuja la envolvente, el primer
        # descarte: lo que choca son sus líneas (ADR 0020).
        bodies = [(player.position, player.radius)]
        bodies += [(enemy.position, enemy.radius) for enemy in world.enemies]
        for position, radius in bodies:
            draw_hitbox(screen, viewport, position, radius)


def draw_player(
    screen: pygame.Surface,
    world: World,
    viewport: Viewport,
    palette: Palette,
    position: Vector2,
) -> None:
    """El núcleo relleno, en `position`, y sus anillos, sin relleno, que son sus vidas.
    Invulnerable, parpadea. El anillo que revienta es luz, porque es del jugador
    (ADR 0031)."""
    player = world.player
    center = viewport.to_screen(position)
    width = viewport.width(RING_WIDTH)
    for burst in world.bursts:
        pygame.draw.circle(
            screen,
            palette.light.selection,
            viewport.to_screen(burst.center),
            burst.radius * viewport.scale,
            2 * width,
        )
    hidden = player.invulnerable and (player.invulnerable_steps // BLINK_STEPS) % 2
    color = palette.background.lerp(palette.foreground, 0.35 if hidden else 1.0)
    pygame.draw.circle(screen, color, center, player.spec.radius * viewport.scale)
    for radius in player.ring_radii:
        pygame.draw.circle(screen, color, center, radius * viewport.scale, width)


def draw_warning(
    screen: pygame.Surface,
    world: World,
    enemy: Enemy,
    shift: Vector2,
    viewport: Viewport,
    palette: Palette,
) -> None:
    """El aviso del jefe: en cada boca, un punto con el acento crece hasta el tamaño de
    la bala que va a salir de ahí. `shift` es cuánto se corre el dibujo del jefe por
    estar entre dos pasos."""
    for action in enemy.actions:
        if isinstance(action, Barrage) and action.warned > 0:
            radius = world.balance.enemy_bullet.radius * action.warned * viewport.scale
            for muzzle in action.muzzles(enemy):
                center = viewport.to_screen(muzzle + shift)
                pygame.draw.circle(screen, palette.accent, center, max(1.0, radius))


def draw_orbs(
    screen: pygame.Surface,
    world: World,
    viewport: Viewport,
    palette: Palette,
    fraction: float = 1.0,
) -> None:
    """Cada punto con su halo. El valor se lee dos veces, por el color y por el tamaño
    (decisión 4), entre el menor y el mayor `threat` del balance."""
    if not world.orbs:
        return
    # Sin el jefe: vale tanto, que todos los demás se verían iguales. El suyo queda en el
    # tope de la escala.
    threats = [
        e.threat
        for e in world.balance.enemies.values()
        if e.threat > 0 and not isinstance(e.shape, NestedShape)
    ]
    lowest, highest = min(threats), max(threats)
    span = highest - lowest
    small, big = ORB_GLOW
    for orb in world.orbs:
        t = (orb.value - lowest) / span if span > 0 else 1.0
        t = min(1.0, max(0.0, t))
        center = viewport.to_screen(between(orb.previous, orb.position, fraction))
        glow = (small + (big - small) * t) * viewport.scale
        draw_glow(screen, center, glow, palette.light.at(t))
        pygame.draw.circle(
            screen, palette.foreground, center, ORB_RADIUS * viewport.scale
        )


def draw_lines(
    screen: pygame.Surface,
    viewport: Viewport,
    lines: list[tuple[Vector2, Vector2]],
    color: pygame.Color,
    width: int,
) -> None:
    """Las líneas `lines` del plano, con `color`."""
    for a, b in lines:
        pygame.draw.line(
            screen, color, viewport.to_screen(a), viewport.to_screen(b), width
        )


def draw_hitbox(
    screen: pygame.Surface, viewport: Viewport, position: Vector2, radius: float
) -> None:
    """El círculo de choque, solo el borde."""
    pygame.draw.circle(
        screen,
        HITBOX_COLOR,
        viewport.to_screen(position),
        radius * viewport.scale,
        viewport.width(HITBOX_WIDTH),
    )
