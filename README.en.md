[Español](README.md)

# CircleBH

A survivors-like game made in Python with [pygame-ce](https://pyga.me/). Everything is drawn with code: there are no sprites or images. The arena is a Cartesian plane, and every attack is a point that follows a mathematical function. Upgrading a weapon means changing its function.

**Status:** playable prototype. It tests one idea: every weapon is a function you edit as you play. You can play it from start to finish, but the balance is not final, and no further development is planned for now.

![A run: the player, a circle with two rings, surrounded by polygons with missing lines and red bullets](docs/media/portada.png)

- **Your weapons are functions.** You compose them with 77 cards: wave, spin, differentiate, bounce, split.
- **Enemies are polygons, and their lines are their health.** Each hit removes the exact line it strikes.
- **A run is shaped like a house track:** intro, build-up, drop, break, another drop, a boss and an endless mode that never stops growing.
- **The music comes from the same geometry.** A nearby hexagon plays six hits per bar, and loses one for each line you take from it.

`CircleBH` is a working title. It is also on [itch.io](https://cgrassdev.itch.io/circle-bh).

## Play

Download the zip for your system from [Releases](https://github.com/clemgrass/CircleBH/releases): Windows x64, macOS with Apple Silicon or Linux x64. Unzip it and open `circlebh` (on Windows, `circlebh.exe`) inside the `circlebh` folder.

Or play from source, with [uv](https://docs.astral.sh/uv/) 0.13.9:

```
git clone https://github.com/clemgrass/CircleBH.git
cd CircleBH
uv run circlebh
```

| Action | Keyboard | Gamepad |
|---|---|---|
| Move | WASD or arrow keys | left stick or D-pad |
| Choose in a menu | arrow keys and Enter | D-pad, and ✕ on PlayStation or A on Xbox |
| Flip a card | ↑ and ↓ | ↑ and ↓ |
| Redraw the whole hand | R | △ or Y |
| Remove a card from the run | B | □ or X |
| Pause | Escape or P | Start |
| Restart after dying | R | ✕ or □ on PlayStation; A or X on Xbox |
| Fullscreen | F11 | |

You shoot automatically: your job is to move. When a run ends, you can copy its seed and send it to someone, so that you both start with the same randomness. The game's text is in Spanish.

### The first time

The game is not signed, so your system warns you the first time you open it.

- **Windows:** the blue SmartScreen warning appears. Choose **More info** and then **Run anyway**. If Smart App Control is on in Windows 11, it does not let you open the game.
- **macOS:** the system says it cannot verify `circlebh`. Go to **System Settings > Privacy & Security**, find the warning under **Security** and choose **Open Anyway**. The button lasts about an hour after the attempt. If it warns you again about other files in the folder, remove the quarantine from the whole folder in the Terminal: `xattr -dr com.apple.quarantine circlebh`
- **Linux:** open `./circlebh` from the folder.

If you would rather not open an unsigned program, play from source.

## Weapons

Every attack is a point. Each weapon is a function that tells where the point is `t` seconds after the shot. You start with `f₁`, which moves in a straight line. Each card adds a term or changes a number, and the shapes come from combining them.

The pictures come from the game, with many instants of the same shot on top of each other. The gap between two consecutive points is the speed.

| | The function | What each part does |
|---|---|---|
| ![A straight row of points](docs/media/curva-punto.png) | **The point**<br>`f₁(t) = p₀ + v·t·û` | `p₀` is where you were when you shot, `v` is the speed and `û` the direction. |
| ![Points going up and down like a sine](docs/media/curva-onda.png) | **Wave**<br>`p₀ + v·t·û + A·sin(k·t + φ)·n̂` | `n̂` is perpendicular to `û`. `A` is the width of the wave, and `k`, how often it goes back and forth. |
| ![Points opening into a spiral](docs/media/curva-espiral.png) | **Spin**<br>`p₀ + R(Ωt)·[v·t·û]` | `R` rotates the whole path, and `Ω` is how fast it turns. Moving forward while turning makes a spiral. |
| ![Points moving forward in curls](docs/media/curva-rulos.png) | **Loop**<br>`p₀ + v·t·û + R·(−sin kt, 1 − cos kt)` | Forward motion plus a circle of radius `R`. It is the curve of a point on a rolling wheel. |
| ![A flower with eight petals](docs/media/curva-flor.png) | **Repeat, mirror and spin**<br>`C₄` · `y → −y` · `R(Ωt)` | `C₄` repeats the shot every 90°, the reflection adds its mirror image and the spin bends them all. |
| ![Three waving spirals](docs/media/curva-compuesta.png) | **Compose**<br>`C₃` · `p₀ + R(Ωt)·[v·t·û + A·sin(k·t + φ)·n̂]` | Three cards on the same weapon: three spirals that also wave. |

Each card changes one of the point's four moments:

- **birth:** how many points, when and where to, like `Cₙ`, the golden angle or a Euclidean rhythm;
- **travel:** its path, like a wave, a spiral, a boomerang or a pursuit;
- **hit:** what it does when it strikes, like bouncing, splitting or orbiting the enemy;
- **end:** what it does at the end, like bursting or coming back to you.

The point aims at where it will meet the enemy, not at where the enemy is. When you level up, you can add `f₂`, `f₃` and `f₄`. Each one starts out as the point and is upgraded on its own. The `k`-th one aims at the `k`-th nearest enemy, and if there are fewer enemies than weapons, the count wraps around. That way the fire spreads out by itself.

![Three cards. The first one, flipped, shows the weapon's formula with the new term underlined](docs/media/mano.png)

The front of a card shows the weapon in motion. The back shows its formula, with the new part underlined, and the price, if it has one.

## The boss

![The boss: five polygons, one inside another, with the outer layers broken, among red bullets](docs/media/jefe.png)

Five polygons, one inside another: 128, 84, 52, 28 and 8 lines. It shoots to the beat of the music, and each layer you break releases enemies and changes the attack.

## Documents

The documents are in Spanish.

- [Game design](docs/diseno-del-juego.md): what the game is and how it plays.
- [Decisions](docs/decisiones/): the ADRs for the stack, the architecture, the tests, the balance and the process.
- [Who each part entertains](docs/brainhex.md): each feature, seen through the seven BrainHex player types.
- [Plans](docs/planes/): the tasks of each version.
- [AGENTS.md](AGENTS.md): how work is done in the repo, for people and agents.

## Development

You need [uv](https://docs.astral.sh/uv/) 0.13.9. Download the right Python and install the dependencies:

```
uv sync
uv run pre-commit install
```

`pre-commit install` makes every commit run `uv run poe fast`. The everyday commands are in [AGENTS.md](AGENTS.md).

If you work with Claude Code, install once per clone the plugin that `.claude/settings.json` enables:

```
claude plugin install superpowers@claude-plugins-official --scope project
```

## License

[MIT](LICENSE). Third-party material included in the repo, with its license, is listed in [CREDITS.md](CREDITS.md).
