[English](README.en.md)

# CircleBH

Un juego del género survivors hecho en Python con [pygame-ce](https://pyga.me/). Todo se dibuja con código: no hay sprites ni imágenes. El escenario es un plano cartesiano, y cada ataque es un punto que sigue una función matemática. Mejorar un arma es cambiar su función.

**Estado:** prototipo jugable. Prueba una idea: que cada arma sea una función que editas mientras juegas. Se juega de principio a fin, pero el balance no es definitivo, y por ahora no hay más desarrollo planeado.

![Una partida: el jugador, un círculo con dos anillos, rodeado de polígonos a los que les faltan líneas y de balas rojas](docs/media/portada.png)

- **Tus armas son funciones.** Las compones con 77 tarjetas: ondular, girar, derivar, rebotar, dividirse.
- **Los enemigos son polígonos, y sus líneas son su vida.** Cada golpe quita la línea exacta que golpea.
- **La partida tiene la forma de un tema de house:** intro, subida, drop, respiro, otro drop, un jefe y un infinito que no deja de crecer.
- **La música sale de la misma geometría.** Un hexágono cercano toca seis golpes por compás, y pierde uno por cada línea que le quitas.

`CircleBH` es un nombre provisorio. También está en [itch.io](https://cgrassdev.itch.io/circle-bh).

## Jugar

Descarga el zip de tu sistema desde [Releases](https://github.com/clemgrass/CircleBH/releases): Windows x64, macOS con Apple Silicon o Linux x64. Descomprímelo y abre `circlebh` (en Windows, `circlebh.exe`) dentro de la carpeta `circlebh`.

O juega desde el código, con [uv](https://docs.astral.sh/uv/) 0.13.9:

```
git clone https://github.com/clemgrass/CircleBH.git
cd CircleBH
uv run circlebh
```

| Acción | Teclado | Control |
|---|---|---|
| Moverse | WASD o flechas | stick izquierdo o cruceta |
| Elegir en un menú | flechas y Enter | cruceta, y ✕ en PlayStation o A en Xbox |
| Dar vuelta una tarjeta | ↑ y ↓ | ↑ y ↓ |
| Cambiar la mano entera | R | △ o Y |
| Sacar una tarjeta de la partida | B | □ o X |
| Pausa | Escape o P | Start |
| Reiniciar al morir | R | ✕ o □ en PlayStation; A o X en Xbox |
| Pantalla completa | F11 | |

Disparas solo: lo tuyo es moverte. Al terminar puedes copiar la semilla y pasársela a alguien, para que los dos partan con el mismo azar.

### La primera vez

El juego no está firmado, así que el sistema avisa la primera vez que lo abres.

- **Windows:** aparece el aviso azul de SmartScreen. Elige **Más información** y después **Ejecutar de todas formas**. Si tienes activado el Control inteligente de aplicaciones de Windows 11, no deja abrirlo.
- **macOS:** el sistema dice que no puede verificar `circlebh`. Ve a **Configuración del Sistema > Privacidad y seguridad**, busca el aviso en **Seguridad** y elige **Abrir de todos modos**. El botón dura cerca de una hora después del intento. Si vuelve a avisar por otros archivos de la carpeta, quítale la cuarentena a toda la carpeta desde la Terminal: `xattr -dr com.apple.quarantine circlebh`
- **Linux:** abre `./circlebh` desde la carpeta.

Si prefieres no abrir un ejecutable sin firma, juega desde el código.

## Las armas

Todo ataque es un punto. Cada arma es una función que dice dónde está el punto `t` segundos después del disparo. Partes con `f₁`, que avanza en línea recta. Cada tarjeta suma un término o cambia un número, y las formas salen de combinarlas.

Las fotos son del juego, con muchos instantes del mismo disparo uno sobre otro. La separación entre dos puntos seguidos es la rapidez.

| | La función | Qué hace cada parte |
|---|---|---|
| ![Una fila recta de puntos](docs/media/curva-punto.png) | **El punto**<br>`f₁(t) = p₀ + v·t·û` | `p₀` es donde estabas al disparar, `v` es la rapidez y `û` la dirección. |
| ![Puntos que suben y bajan como un seno](docs/media/curva-onda.png) | **Ondular**<br>`p₀ + v·t·û + A·sin(k·t + φ)·n̂` | `n̂` es perpendicular a `û`. `A` es el ancho de la onda, y `k`, qué tan seguido va y vuelve. |
| ![Puntos que se abren en espiral](docs/media/curva-espiral.png) | **Girar**<br>`p₀ + R(Ωt)·[v·t·û]` | `R` rota el camino entero, y `Ω` es la velocidad del giro. Avanzar y girar a la vez da una espiral. |
| ![Puntos que avanzan haciendo rulos](docs/media/curva-rulos.png) | **Hacer rulos**<br>`p₀ + v·t·û + R·(−sin kt, 1 − cos kt)` | Un avance más un círculo de radio `R`. Es la curva de un punto en una rueda que rueda. |
| ![Una flor de ocho pétalos](docs/media/curva-flor.png) | **Repartir, reflejar y girar**<br>`C₄` · `y → −y` · `R(Ωt)` | `C₄` repite el disparo cada 90°, el reflejo suma su espejo y el giro los curva a todos. |
| ![Tres espirales que ondulan](docs/media/curva-compuesta.png) | **Componer**<br>`C₃` · `p₀ + R(Ωt)·[v·t·û + A·sin(k·t + φ)·n̂]` | Tres tarjetas en la misma arma: tres espirales que además ondulan. |

Las tarjetas cambian uno de los cuatro momentos del punto:

- **nace:** cuántos puntos, cuándo y hacia dónde, como `Cₙ`, el ángulo áureo o un ritmo euclidiano;
- **viaja:** su camino, como una onda, una espiral, un bumerán o una persecución;
- **pega:** qué hace al golpear, como rebotar, dividirse u orbitar al enemigo;
- **termina:** qué hace al final, como estallar o volver a ti.

El punto apunta a donde se va a cruzar con el enemigo, no a donde está. Al subir de nivel puedes sumar `f₂`, `f₃` y `f₄`. Cada una parte como el punto y se mejora por su lado. La `k`-ésima apunta al `k`-ésimo enemigo más cercano, y si hay menos enemigos que armas, la cuenta da la vuelta. Así el fuego se reparte solo.

![Tres tarjetas. La primera, dada vuelta, muestra la fórmula del arma con el término nuevo subrayado](docs/media/mano.png)

El frente de una tarjeta muestra el arma en movimiento. El reverso, su fórmula, con lo nuevo subrayado y el precio, si lo tiene.

## El jefe

![El jefe: cinco polígonos, uno dentro de otro, con las capas de afuera rotas, entre balas rojas](docs/media/jefe.png)

Cinco polígonos, uno dentro de otro: 128, 84, 52, 28 y 8 líneas. Dispara al ritmo de la música, y cada capa que quiebras suelta enemigos y cambia el ataque.

## Documentos

- [Diseño del juego](docs/diseno-del-juego.md): qué es y cómo se juega.
- [Decisiones](docs/decisiones/): los ADR del stack, la arquitectura, los tests, el balance y el proceso.
- [A quién entretiene cada parte](docs/brainhex.md): cada feature, mirada con los siete tipos de jugador de BrainHex.
- [Planes](docs/planes/): las tareas de cada versión.
- [AGENTS.md](AGENTS.md): cómo se trabaja en el repo, para personas y agentes.

## Desarrollo

Necesitas [uv](https://docs.astral.sh/uv/) 0.13.9. Descarga el Python correcto e instala las dependencias:

```
uv sync
uv run pre-commit install
```

`pre-commit install` hace que cada commit corra `uv run poe fast`. Los comandos del día a día están en [AGENTS.md](AGENTS.md).

Si trabajas con Claude Code, instala una vez por clon el plugin que activa `.claude/settings.json`:

```
claude plugin install superpowers@claude-plugins-official --scope project
```

## Licencia

[MIT](LICENSE). Lo que el repo incluye de terceros, con su licencia, está en [CREDITS.md](CREDITS.md).
