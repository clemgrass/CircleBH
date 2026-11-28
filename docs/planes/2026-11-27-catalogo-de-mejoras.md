# El catálogo de mejoras: plan de implementación

> **Para agentes:** se ejecuta con superpowers:executing-plans, en la misma sesión (CLAUDE.md prohíbe el desarrollo con subagentes). Las casillas (`- [x]`) marcan el avance. Hay **un commit por grupo** (A a F), no por tarea, como pide el #130. **Al cerrar cada grupo,** Claude muestra el resultado y espera la aprobación del autor antes de seguir (AGENTS.md).

**Objetivo:** el arma con la forma del ADR 0034, los 36 conceptos del catálogo con sus tarjetas, la variedad (#106) y el fundido de la bala (#123).

**Arquitectura:**
- El `WeaponSpec` nuevo vive en `balance.py`, con una unión de dataclasses por momento, elegidas por su `kind`.
- El camino en modo fórmula y los operadores son funciones puras en `world/terms.py`, y apuntar va en `world/aim.py`.
- El nacer va en `world/birth.py` y el renacer, en `world/rebirth.py`.
- `world/weapons.py` queda con `Bullet`, `GuidedBullet` (el modo integrado) y `ProjectileWeapon`.
- `world/cards.py` rearma cada arma desde la base con las tarjetas que tomó.

**Stack:** Python 3.14, pygame-ce 2.5.8, pytest e Hypothesis. Sin dependencias nuevas.

**Spec:** `docs/specs/2026-11-27-catalogo-de-mejoras.md` (aprobada). **ADR:** 0029, 0033 y 0034. **Issue:** #130. **Rama:** `feat/catalogo-de-mejoras`.

## Restricciones globales

- El paso dura `1/60` s (`world/clock.py: STEP`). El azar sale solo de `World.rng` (ADR 0005).
- `datafile` no acepta `null`: "sin" es un valor (`single`, `vanish`, `[]`, `gap: 0`, `lifetime: 0`).
- Cada número va en `balance.py` ↔ `balance.json` (ADR 0004), y lo que es de cómo se ve, en `settings.json` (ADR 0018). `poe balance-chequear` pasa al cerrar cada tarea que toque el balance.
- Las capas: `scenes` → `render | audio` → `world` → `balance`. `world/` no dibuja. `render/` y `scenes/` no se testean (ADR 0007).
- Sin topes de mejora (ADR 0029). El `cooldown` nunca baja de un paso.
- Los tests llevan un caso feliz, uno borde y uno negativo. Los que tienen azar verifican propiedades. Los largos van con `@pytest.mark.simulacion`.
- El modo explicación (ADR 0017): después del verde, en las curvas, el choque, el daño, las tarjetas y apuntar, se muestra el fragmento clave (5 a 10 líneas) y se explica.
- Las tarjetas de cada grupo se muestran al autor en una tabla (título, símbolo, cambio y valores) **antes** de escribirlas en el balance.
- Los identificadores van en inglés y los textos en español de Chile. Los commits siguen Conventional Commits y llevan el trailer de Claude.

## Foco de la revisión

Cosas que la spec implica y que ningún escenario cubre. Cada una tiene su test en la tarea dueña.

1. **Una tarjeta tomada dos veces** (dos `C₃` por perilla, dos armónicos iguales). El rearmado la aplica dos veces y el orden canónico no se rompe con elementos iguales. → Tarea A5, `test_dos_armonicos_iguales_quedan_dos`.
2. **Un enemigo que muere a mitad de las reacciones.** Una hija de `split` o de `chain` no le apunta ni le pega a un muerto. → Tarea D5, `test_chain_no_salta_a_un_muerto`.
3. **Una división profunda** (`m = 3`, `d = 4`): el mundo no se cuelga y suelta a lo más `3 + 9 + 27 + 81` hijas por disparo. → Tarea D7, `test_split_profundo_tiene_su_cuenta`.
4. **Un `lifetime` y un alcance que nunca se alcanzan:** una mina sin duración. La tarjeta `derive` siempre deja una duración, y `check_weapons` rechaza una base que no termina. → Tarea C2, `test_derivar_pone_duracion`, y Tarea A3, `test_rechaza_una_base_que_no_termina`.
5. **La mano al tomar un `set` sobre un campo que ya eligió otra tarjeta.** No se ofrece, aunque cambie el `spec`. → Tarea A5, `test_reparto_elegido_no_ofrece_otro`.

---

## Grupo A: la estructura *(commit 1)*

Al cerrar el grupo, el juego se juega igual que antes: `GOLPES_DE_LA_DEMO` no cambia.

### Tarea A1: El `WeaponSpec` por momentos

**Archivos:**
- Modificar: `src/circlebh/balance.py` (de `AdvanceSpec` a `WeaponSpec`, y las tarjetas) y `src/circlebh/balance.json`.
- Tests: `tests/test_balance.py`.

**Interfaces que produce** (todas `@dataclass(frozen=True)`, con `kind: Literal["…"]`; en esta tarea, cada unión trae solo lo de la base):
- `RankedAim(kind="ranked", order: Literal["nearest", "farthest", "most_lines", "threat"])` y `type AimSpec`.
- `CooldownCadence(kind="cooldown", seconds: float)` y `type CadenceSpec`.
- `PlayerOrigin(kind="player")` y `type OriginSpec`.
- `SingleSpread(kind="single")` y `type SpreadSpec`.
- `type CopySpec`, vacía hasta B5. Se escribe como la unión de los dos tipos de B5 recién en B5; mientras tanto, `copies: tuple[()]` no sirve en `datafile`, así que A1 adelanta `MirrorCopy(kind="mirror")` sin construirlo, y `check_weapons` lo rechaza hasta B5.
- `BirthSpec(aim: AimSpec, cadence: CadenceSpec, origin: OriginSpec, spread: SpreadSpec, copies: tuple[CopySpec, ...])`.
- `AdvanceTerm(kind="advance", axis: Literal["along", "normal"], coefficients: tuple[float, ...])` y `type PathTerm`.
- `BirthAnchor(kind="birth")` y `type AnchorSpec`.
- `type HitSpec`, con el mismo truco que `CopySpec`: `PierceHit(kind="pierce", count: int)` adelantado y rechazado hasta D2.
- `VanishEnd(kind="vanish")` y `type EndSpec`.
- `TrailSpec(gap: float, lifetime: float)` y `PayloadSpec(size: float, growth: float, lines: int)`.
- `WeaponSpec(title, birth, path: tuple[PathTerm, ...], anchor, hit: tuple[HitSpec, ...], end, trail, payload, reach, lifetime, tau)`.
- Salen `AdvanceSpec`, `HarmonicSpec`, el `PayloadSpec` viejo y los campos `kind`, `frame`, `aim`, `advance`, `harmonics`, `spin`, `copies`, `mirror`, `parallel` y `cooldown` de `WeaponSpec`.
- El arma base es la de la spec ("La forma del arma"), con `trail = TrailSpec(0.0, 2.0)` y `lifetime = 0.0`.

- [x] **Paso 1: los tests que fallan** en `tests/test_balance.py`:
  - `test_aim_desconocido_nombra_su_campo`: un `balance.json` con `"aim": {"kind": "motion"}` lanza `DataFileError` con `field == "weapon.birth.aim.kind"`.
  - `test_el_punto_tiene_la_forma_por_momentos`: `BALANCE.weapon.path == (AdvanceTerm("advance", "along", (0.0, 300.0)),)` y `BALANCE.weapon.birth.cadence == CooldownCadence("cooldown", 0.6)`.
  - `test_frame_ya_no_existe`: un `balance.json` con `"frame"` en `weapon` lanza `DataFileError` con `"weapon.frame"` y "sobra el campo".
- [x] **Paso 2:** correr `uv run pytest tests/test_balance.py -k "aim_desconocido or forma_por_momentos or frame_ya" -v`. Fallan porque no existen los tipos.
- [x] **Paso 3:** escribir las dataclasses y el bloque de datos de `balance.py`, y `uv run poe balance-exportar` para `balance.json`.
- [x] **Paso 4:** los tres pasan, y `uv run poe balance-chequear` también. El resto del repo no compila todavía: lo arreglan A2 a A6, antes del commit.

### Tarea A2: El camino en modo fórmula y los operadores

**Archivos:** modificar `src/circlebh/world/terms.py`. Tests: `tests/test_terms.py`, que se reescribe (salen los tests de `frame` y `degree`).

**Interfaces que produce:**
- `advance_at(coefficients: Sequence[float], t: float) -> float`: `Σ cᵢ·tⁱ`.
- `path_time(spec: WeaponSpec, t: float) -> float`: `s(t)`. En A2 es `t`; C9 le suma el roce.
- `turning(spec: WeaponSpec) -> float`: `Ω`, la suma de los `spin`. En A2 es 0.
- `offset_at(spec: WeaponSpec, t: float) -> Vector2`: `R(Ω·t)·Σ términos(s(t))` en el marco local (`û = (1, 0)`, `n̂ = (0, 1)`). Ignora `pursuit` y `charge`.
- `derive(spec: WeaponSpec) -> WeaponSpec` y `integrate(spec: WeaponSpec) -> WeaponSpec`: las fórmulas de la spec sobre cada `AdvanceTerm`, quitando ceros finales (`[0, 0]` queda `[]`, "sin avance").
- `has_advance(spec: WeaponSpec) -> bool`: si algún `advance` tiene un coeficiente distinto de 0.

- [x] **Paso 1: los tests que fallan:**
  - `test_punto_sigue_su_formula` (Hypothesis, `t ∈ [0, 3]`): `offset_at(BALANCE.weapon, t) == Vector2(300·t, 0)`, con `pytest.approx`.
  - `test_derivar_el_punto_da_v_tau`: `derive(punto).path[0].coefficients == (150.0,)`, y `offset_at` en cualquier `t` es `(150, 0)`.
  - `test_integrar_el_punto_da_grado_dos`: `integrate(punto).path[0].coefficients == (0.0, 0.0, 300.0)`.
  - `test_derivar_deshace_integrar` (Hypothesis sobre listas de coeficientes): `derive(integrate(s)) == s`.
  - `test_integrar_deshace_derivar_sin_c0` (Hypothesis, `c₀ = 0`): `integrate(derive(s)) == s`.
  - `test_sin_avance_no_se_mueve` (negativo): con `path = ()`, `offset_at` es `(0, 0)` en todo `t`.
- [x] **Paso 2:** `uv run pytest tests/test_terms.py -v` falla por `ImportError`.
- [x] **Paso 3:** escribir las funciones. Comparar floats con `pytest.approx` en los tests de Hypothesis, y no en el código.
- [x] **Paso 4:** `tests/test_terms.py` pasa.

### Tarea A3: La bala, el alcance y la duración

**Archivos:** modificar `src/circlebh/world/weapons.py` y `src/circlebh/world/game.py` (la llamada a `update`). Tests: `tests/test_weapons.py`.

**Interfaces que produce:**
- `WeaponContext` (`world/weapons.py`): `player_position: Vector2`, `player_velocity: Vector2`, `player_radius: float`, `player_speed: float` (de `PlayerSpec`), `enemies: list[Enemy]`, `steps: int` (pasos del mundo), `bar_seconds: float` (de `director.bpm`) y `charges: ChargesSpec`. `World` lo arma una vez por paso.
- `Weapon.update(self, context: WeaponContext) -> list[Event]`.
- `Bullet(origin: Vector2, direction: Vector2, spec: WeaponSpec)` conserva `position`, `previous`, `age` y `step()`.
  - `Bullet.distance -> float`: `|position − centro|`, con `centro = origin` en A3 (`wrap` lo cambia en E4).
  - `Bullet.remaining -> float`: la fórmula de la spec, acotada a `[0, 1]`.
  - `Bullet.expired -> bool`: `remaining <= 0`.
- `check_weapons(balance: Balance) -> None`: rechaza `reach <= 0`, `tau <= 0`, `seconds <= 0`, `lines < 1`, los tipos adelantados que todavía no se construyen (A1), y una base que no termina (sin avance y con `lifetime = 0`). Siempre nombra el campo.

- [x] **Paso 1: los tests que fallan:**
  - `test_misma_semilla_mismos_golpes`, sin cambios: tiene que seguir pasando con `GOLPES_DE_LA_DEMO`.
  - `test_alcance_es_distancia_a_donde_nacio`: un bala del punto vence en el paso 140 (700/300·60 = 140), igual que antes.
  - `test_vence_con_lo_primero`: con `lifetime = 1.0` y alcance 700, vence en el paso 60.
  - `test_remaining_baja_de_1_a_0`: vale 1 al nacer, `0.5` a 350 de distancia y 0 al vencer.
  - `test_remaining_sin_lifetime_solo_mira_el_alcance` (borde).
  - `test_rechaza_una_base_que_no_termina` (negativo, foco 4): `path = ()` y `lifetime = 0` lanza `ValueError` con `weapon.lifetime`.
  - Se reescriben `test_balance_trae_una_sola_funcion_base` (sin `kind` ni `frame`) y `test_rechaza_lo_que_todavia_no_se_arma`, que pasa a parametrizar `MirrorCopy` en `birth.copies` y `PierceHit` en `hit`. Sale `test_rechaza_un_trazo`.
- [x] **Paso 2:** fallan por la firma y por el alcance.
- [x] **Paso 3:** reescribir `Bullet` sobre `offset_at`, y `ProjectileWeapon.update(context)`. El disparo usa todavía `intercept`, con la rapidez `c₁` del avance, hasta A4. Mismos nombres de eventos: `Shot` y `Hit`.
- [x] **Paso 4:** `uv run pytest tests/test_weapons.py -v` pasa, incluido `test_misma_semilla_mismos_golpes`.

### Tarea A4: Apuntar con cualquier camino

**Archivos:** crear `src/circlebh/world/aim.py`, con `intercept` y `ranked_target`, que salen de `weapons.py`. Tests: crear `tests/test_aim.py`; los tests de `intercept` y `ranked_target` pasan aquí desde `test_weapons.py`.

**Interfaces que produce:**
- `aim_direction(spec: WeaponSpec, origin: Vector2, target: Vector2, velocity: Vector2) -> Vector2`: `û` de largo 1. Busca, de paso en paso (`STEP`), el primer `t` en que `f(t) = |offset_at(spec, t)| − |d + velocity·t|` pasa de negativo a no negativo, hasta que la bala termina. Después afina con 40 bisecciones y devuelve `R(ángulo(d + v·t) − ángulo(offset_at(t)))·x̂`. Sin cruce, o con `offset_at(t) = 0` en el cruce, devuelve la dirección a `target`.
- `ranked_target(origin, enemies, rank, order="nearest") -> Enemy | None`: la firma de hoy, más el orden (que usa B1).
- `end_time(spec: WeaponSpec) -> float` (`world/terms.py`): hasta cuándo buscar. Es `lifetime` si es mayor que 0; si no, el primer `t` en que `|offset_at| ≥ reach`, buscado de paso en paso hasta 60 s.

- [x] **Paso 1: los tests que fallan:**
  - `test_con_el_punto_apunta_como_intercept` (Hypothesis sobre `target` y `velocity` con `|velocity| < 300`): el ángulo de `aim_direction` es el de `intercept(...) − origin`, con una tolerancia de `1e-6`.
  - `test_curva_llega_al_quieto` (borde): con un `advance` por `normal` `[0, 0, 200]` sumado al punto, `origin + R(θ)·offset_at(t*)` queda a menos de `0.5` del objetivo quieto. La espiral se prueba en C2.
  - `test_mina_que_no_llega_apunta_a_donde_esta` (negativo): con `path = [AdvanceTerm(along, (150,))]` y el objetivo a 400, apunta a `target`.
- [x] **Paso 2:** fallan por `ImportError`.
- [x] **Paso 3:** escribir `aim.py`, y que `ProjectileWeapon` dispare con `aim_direction`.
- [x] **Paso 4:** `tests/test_aim.py` y `test_misma_semilla_mismos_golpes` pasan. Si la tolerancia cambia un golpe de la demo, se para y se le muestra al autor antes de regrabar.
- [x] **Paso 5: el modo explicación** de `aim_direction`: por qué se puede girar el camino entero, y qué lo haría fallar (un camino que no es fórmula, o un cruce rasante que la grilla de pasos se salta).

### Tarea A5: Las tarjetas se rearman desde la base

**Archivos:** modificar `src/circlebh/world/cards.py`, `src/circlebh/world/game.py` (`loadout`, `choose` y `_equip`) y `src/circlebh/balance.py` (las tarjetas). Tests: `tests/test_cards.py`.

**Interfaces que produce:**
- `KnobChange(kind="knob", field: str, op: Literal["add", "mul", "set"], values: tuple[float, ...])`.
- `AddChange(kind="add", elements: tuple[AddElement, ...], field: str, values: tuple[float, ...], lifetime: float)`, con `type AddElement = PathTerm | CopySpec | HitSpec`.
- `SetChange(kind="set", value: SetValue, field: str, values: tuple[float, ...], lifetime: float)`, con `type SetValue = AimSpec | CadenceSpec | OriginSpec | SpreadSpec | AnchorSpec | EndSpec`.
- `OperatorChange(kind="operator", operator: Literal["derive", "integrate"], lifetime: float)`.
- `CardSpec` pierde `shape` en F1; en A5 todavía lo tiene. `family` suma `"rule"`, que el frente escribe `REGLA`, para las `set`.
- `Loadout.taken: dict[str, tuple[Offer, ...]]`: las tarjetas de cada arma, en el orden en que llegaron. `Loadout.weapons` sigue siendo el `spec` armado de cada una.
- `build(base: WeaponSpec, taken: Sequence[Offer], cards: Mapping[str, CardSpec]) -> WeaponSpec`: aplica en el orden de la spec (`set`, `add`, operadores netos, perillas `add`, perillas `mul` o `set`) y deja las listas en orden canónico.
- `canonical(spec: WeaponSpec) -> WeaponSpec`: ordena `path` por `PATH_ORDER = ("advance", "harmonic", "spin", "drag", "pursuit", "charge")` y después por `dump(elemento)` como texto; `copies` por `("parallel", "mirror")`; `hit` por `("push", "pierce", "bounce", "refract", "chain", "orbit", "split")`.
- La ruta de una perilla: `momento.kind.campo` (`path.advance.coefficients`, `birth.cadence.seconds`), o un campo directo (`reach`, `payload.growth`, `trail.gap`). Sobre una tupla de números, opera cada uno. Una ruta a un `kind` que el arma no tiene no cambia nada.
- `apply(offer, state, cards, base) -> Loadout`: suma `offer` a `taken[offer.weapon]` y rearma.
- `check_cards` valida las rutas nuevas, que un `SetChange` no ponga `EnemyAnchor` y que `field` exista en los elementos.

- [x] **Paso 1: los tests que fallan:**
  - `test_cualquier_orden_da_el_mismo_spec` (Hypothesis con permutaciones de una lista fija de `Offer` de perillas `add` y `mul` sobre el mismo campo, más dos `operator`): `build` da el mismo `spec`.
  - `test_derivar_e_integrar_se_cancelan` (borde): `taken = (derive, integrate)` sobre el punto da el punto. También con `c₀ ≠ 0`, partiendo de una base con `[50, 300]`.
  - `test_dos_armonicos_iguales_quedan_dos` (foco 1): dos `add` del mismo armónico dejan dos elementos iguales en `path`, y el `spec` es el mismo en los dos órdenes. Usa un `AddChange` de prueba con `AdvanceTerm` por `normal`, porque `HarmonicTerm` entra en C1.
  - `test_perilla_cambia_todos_los_de_su_kind`: con dos `advance` en `path`, `path.advance.coefficients mul 2` duplica los dos.
  - `test_perilla_de_un_kind_que_no_hay_no_se_ofrece` (negativo).
  - `test_reparto_elegido_no_ofrece_otro` (foco 5): después de un `SetChange` de prueba sobre `birth.cadence` (`CooldownCadence(1.0)`), otro `SetChange` sobre `cadence` no está en `available`. Con la cadencia base, sí.
  - Se adaptan los tests de perillas de hoy a las rutas nuevas (`birth.cadence.seconds`, `path.advance.coefficients`).
- [x] **Paso 2:** fallan.
- [x] **Paso 3:** escribir `build`, `canonical` y las reglas de efecto. Las tarjetas `point_speed` y `point_cooldown` cambian de ruta en `balance.py`, y se exporta a JSON.
- [x] **Paso 4:** `tests/test_cards.py` y `uv run poe balance-chequear` pasan.
- [x] **Paso 5: el modo explicación** de `build`: el orden fijo, por qué los operadores se cuentan netos, y qué lo haría fallar (una perilla `add` después de una `mul`).

### Tarea A6: La tarjeta, la voz y lo que queda

**Archivos:** modificar `src/circlebh/render/cards.py` (miniatura, fórmula, `SYMBOLS`, `UNITS` y `FAMILY_NAMES`), `src/circlebh/audio/voices.py`, `scenes/scenarios.py`, `tools/benchmark.py` y `pilot.py`, si los tocan. Tests: `tests/test_voices.py`.

**Interfaces que produce:**
- `points_per_shot(spec: WeaponSpec) -> int` (`world/birth.py`, que nace aquí): `1` en A6, y en B4 y B5, `|spread| · 2^{copias}`.
- `weapon_pattern(spec, bar_seconds)`: `E(min(16, round(compás/seconds)·points_per_shot), 16)` con `cooldown`.
- `weapon_formula(spec, name) -> str`: en A6 escribe la línea de `Viaja` (`f₁(t) = p₀ + v·t·û`) desde `path`. Cada grupo suma su línea.

- [x] **Paso 1:** `test_arma_punto_con_cooldown_06_es_e_3_16` y `test_el_loop_del_arma_sigue_su_cooldown` se reescriben con la ruta nueva y fallan.
- [x] **Paso 2:** implementar. `uv run poe fast` pasa entero.
- [x] **Paso 3:** `uv run poe capturas --escenario mano` muestra la mano igual que antes. Se muestra en la sesión.

### Cierre del grupo A

- [x] `uv run poe fast` en verde, y búsquedas vacías: `grep -n "frame" src/circlebh/balance.py` y `grep -n "unsupported" src/circlebh/world/weapons.py`.
- [x] Commit: `refactor: escribir el arma por momentos (ADR 0034)`.
- [x] Actualizar el estado en el #130. **Parar: mostrar el resultado y esperar la aprobación del autor.**

---

## Grupo B: Nace *(commit 2)*

### Tarea B0: Las tarjetas de Nace

- [x] Mostrar al autor la tabla de tarjetas de Nace (las de la spec, "Las tarjetas, por concepto"), con título, símbolo, cambio, `field` y valores. Partir de `cardsFor` en `docs/prototipos/mejoras_armas.html` donde haya algo parecido. **Esperar la aprobación antes de escribirlas.**

Cada tarea de B escribe sus tarjetas aprobadas en `balance.py`, exporta, y corre `poe balance-chequear`. Hasta F1, cada tarjeta lleva `shape` a mano: `true` en las `set`, `add` y `operator`, y `false` en las perillas. Lo mismo vale para los grupos C a E.

### Tarea B1: El orden del objetivo (N8)

**Archivos:** `balance.py` (`order` ya existe), `world/aim.py`. Tests: `tests/test_aim.py`.

- `ranked_target(..., order)`: `farthest` ordena por distancia al revés, `most_lines` por `len(edges)` de mayor a menor y `threat` por `spec.threat` de mayor a menor. Los empates, por distancia, y después por el orden de la lista.
- [x] Tests: `test_farthest_apunta_al_mas_lejano`, `test_most_lines_empata_por_distancia` (borde) y `test_orden_sin_enemigos_no_hay_objetivo` (negativo). Fallar, implementar, pasar.

### Tarea B2: El paso angular y el centro de masa (N6 y N9)

**Archivos:** `balance.py` (`StepAim(kind="step", angle: float)` y `CentroidAim(kind="centroid", radius: float)`), `world/birth.py` y `world/weapons.py`. Tests: crear `tests/test_birth.py`.

- `BirthMemory` (`world/birth.py`, mutable, uno por arma): `last_angle: float | None` y `last_hit: tuple[Vector2, int] | None` (punto y paso del mundo).
- `aim_unit(spec, origin, enemies, rank, memory) -> Vector2 | None`, en `world/birth.py`: el `û` del disparo, o `None` si no dispara. Un `match` sobre `spec.birth.aim` elige: `ranked` y `centroid` llaman a `aim_direction` con su objetivo y su velocidad, y `step` gira `memory.last_angle` en `ψ`.
- [x] Tests:
  - `test_paso_aureo_no_repite_angulo`: 100 disparos con `ψ = π(3 − √5)`, todos a más de `1e-3` rad entre sí.
  - `test_paso_racional_tiene_q_direcciones` (borde): `ψ = 2π/4` da 4 ángulos distintos en 12 disparos.
  - `test_paso_dispara_sin_enemigos`: el primero sale a `+x`.
  - `test_centroide_apunta_al_medio_del_grupo`.
  - `test_centroide_rodeado_parejo_no_dispara` (borde): 4 enemigos en cruz centrada en el jugador.
  - `test_centroide_fuera_de_rho_no_cuenta` (negativo).
- [x] Fallar, implementar, pasar.

### Tarea B3: La cadencia: ritmo y movimiento (N11 y N12)

**Archivos:** `balance.py` (`RhythmCadence(kind="rhythm", hits: int)` y `MotionCadence(kind="motion", seconds: float, rate: float)`), `world/birth.py` y `audio/voices.py`. Tests: `tests/test_birth.py` y `tests/test_voices.py`.

- `fires_now(cadence, context, steps_since_last) -> bool`, en `world/birth.py`:
  - `cooldown`: cuando `steps_since_last ≥ max(1, round(seconds/STEP))`, como hoy.
  - `motion`: igual, con `seconds·(1 + rate·|v|/player.speed)`.
  - `rhythm`: en el primer paso de cada semicorchea `s` con `euclid(hits, 16)[s]`, contando el compás con `context.steps`, `bar_seconds` y `STEP`, como `bar_at`.
- `weapon_pattern`: con `rhythm`, `euclid(min(hits, 16), 16)`.
- [x] Tests:
  - `test_ritmo_da_hits_por_compas`: `E(5, 16)` da 5 disparos en un compás.
  - `test_ritmo_16_dispara_cada_semicorchea` (borde).
  - `test_movimiento_acorta_el_cooldown`: con `rate = −0.5` y a toda velocidad, el cooldown es la mitad.
  - `test_quieto_es_seconds` (borde).
  - `test_ninguna_cadencia_baja_de_un_paso` (negativo, parametrizado sobre los tres `kind`).
  - En voces: `test_la_voz_del_ritmo_es_su_patron`.
- [x] Fallar, implementar, pasar. **Modo explicación** de `fires_now` con `rhythm`.

### Tarea B4: El origen y el reparto (N13, N1, N2 y N3)

**Archivos:** `balance.py` (`LastHitOrigin(kind="last_hit", window: float)`, `RotatedSpread(kind="rotated", count: int)`, `SectorsSpread(kind="sectors", count: int)` y `FanSpread(kind="fan", count: int, width: float)`), `world/birth.py` y `world/weapons.py`. Tests: `tests/test_birth.py`.

- `shot_origin(origin_spec, player_position, memory, steps) -> Vector2`.
- `spread_directions(spread, u, rank, origin, enemies) -> list[Vector2]`. `sectors` devuelve, por cada sector con enemigos, el `û` de `aim_direction` al más cercano del sector. El sector `j` está centrado en `θ₀ + 2πj/n + π/n·rank`.
- `ProjectileWeapon` guarda en `memory.last_hit` el punto del último `Hit` de sus balas.
- [x] Tests:
  - `test_ultimo_golpe_es_el_origen`, `test_pasada_la_ventana_vuelve_al_jugador` (borde) y `test_sin_golpes_nace_en_el_jugador` (negativo).
  - `test_cn_grande_sin_tope` (foco 3 del plan de la 0.3.0): `n = 64` da 64 direcciones a `2π/64`, con una tolerancia de `1e-9`.
  - `test_cn_uno_es_single` (borde) y `test_rotated_apunta_la_copia_cero`.
  - `test_sectores_rodeado_dispara_n`, `test_sectores_un_enemigo_dispara_uno` (borde), `test_sectores_sin_enemigos_no_dispara` (negativo) y `test_sectores_de_f2_estan_corridos`.
  - `test_abanico_sigue_su_formula`, `test_abanico_de_uno_es_single` (borde) y `test_abanico_sin_objetivo_no_dispara` (negativo).
- [x] Fallar, implementar, pasar. `points_per_shot` cuenta el reparto.

### Tarea B5: Las copias (N4 y N5)

**Archivos:** `balance.py` (`ParallelCopy(kind="parallel", distance: float)`; `MirrorCopy` ya existe y deja de rechazarse), `world/birth.py`, `world/weapons.py` (`Bullet` lleva `shift: float` por `n̂` y `mirrored: bool`) y `world/cards.py` (la regla del reflejo). Tests: `tests/test_birth.py`, `tests/test_weapons.py` y `tests/test_cards.py`.

- `copy_variants(copies) -> list[tuple[float, bool]]`: `(shift, mirrored)`, primero las paralelas y después los reflejos, duplicando en cada elemento.
- `Bullet` con `mirrored` invierte la `y` del marco local, y el sentido de `Ω`.
- `has_normal_part(spec) -> bool` (`world/terms.py`): algún término por `normal`, o `turning ≠ 0`.
- [x] Tests:
  - `test_paralela_corre_dos_rieles`, `test_dos_paralelas_dan_cuatro` (borde) y `test_paralela_cero_coincide` (negativo).
  - `test_reflejo_invierte_la_normal`, `test_reflejo_invierte_el_giro` (borde) y `test_reflejo_sin_normal_no_se_ofrece` (negativo).
  - `test_ritmo_con_cn_no_pasa_de_16` (foco 3): `C₆₄` con `cooldown` 0,6 da `E(16, 16)`.
- [x] Fallar, implementar, pasar.

### Cierre del grupo B

- [x] `weapon_formula` suma la línea de Nace: `Nace: C₃ · ψ = 137,5° · ‖d`, por ejemplo, solo con lo que no está en la base.
- [x] Un escenario `nace` en `scenes/scenarios.py`: el jugador rodeado, con `f₁` con `C₄` por sectores y `f₂` con el paso áureo. Correr `uv run poe capturas --escenario nace` y mostrar el inicio, la interacción y el resultado.
- [x] `uv run poe fast` en verde. Commit: `feat: construir Nace del catálogo de mejoras`.
- [x] Actualizar el #130. **Parar: mostrar y esperar la aprobación del autor.**

---

## Grupo C: Viaja *(commit 3)*

### Tarea C0: Las tarjetas de Viaja

- [x] Como B0, con las tarjetas de Viaja de la spec y la perilla de `reach` (#123). **Esperar la aprobación.**

### Tarea C1: Los armónicos (V1 y V2)

**Archivos:** `balance.py` (`HarmonicTerm(kind="harmonic", axis, amplitude: float, k: float, phase: float)`) y `world/terms.py`. Tests: `tests/test_terms.py`.

- [x] Tests: `test_armonico_normal_desvia_de_lado` (Hypothesis sobre `t`), `test_armonico_along_avanza_a_tirones`, `test_dos_armonicos_se_suman` (Confirmación del 0034) y `test_armonico_de_amplitud_cero_no_cambia` (negativo). Fallar, implementar, pasar.
- [x] Mover `test_dos_armonicos_iguales_quedan_dos` (A5) a `HarmonicTerm`.

### Tarea C2: Los operadores como tarjetas y el giro (V4, V5 y V3)

**Archivos:** `balance.py` (`SpinTerm(kind="spin", omega: float)`), `world/terms.py` y `world/cards.py` (`lifetime` de las tarjetas). Tests: `tests/test_terms.py` y `tests/test_cards.py`.

- La regla de efecto: `derive` e `integrate` no se ofrecen sin `has_advance`.
- [x] Tests:
  - `test_giro_gira_la_suma` (Confirmación del 0034): `offset_at` con `spin` es `R(Ω·t)` del de sin giro.
  - `test_giro_cero_no_cambia` (borde).
  - `test_espiral_llega_al_quieto_despues_de_girar`: con `spin`, `aim_direction` deja la bala a menos de `0.5` del objetivo quieto.
  - `test_derivar_pone_duracion` (foco 4): `derive` con `lifetime = 3.0` deja `lifetime = 3.0` si era 0, y no lo cambia si ya era 2.0.
  - `test_operador_sin_avance_no_se_ofrece` (negativo).
- [x] Fallar, implementar, pasar.

### Tarea C3: El ancla al jugador (V6)

**Archivos:** `balance.py` (`FollowAnchor(kind="follow")` y `EnemyAnchor(kind="enemy")`), `world/weapons.py` (la posición suma el origen del ancla) y `world/aim.py` (la velocidad relativa). Tests: `tests/test_weapons.py` y `tests/test_aim.py`.

- `Bullet.step` recibe el contexto, para saber dónde está el jugador.
- [x] Tests: `test_follow_se_mueve_con_el_jugador`, `test_follow_con_jugador_quieto_es_birth` (borde) y `test_follow_apunta_con_velocidad_relativa`. Negativo: `test_base_con_ancla_enemy_se_rechaza`. Fallar, implementar, pasar.

### Tarea C4: El bumerán, el rizo y la curva (V7, V8 y V9)

Solo datos y tests: los arman `AdvanceTerm` y `HarmonicTerm`.

- [x] Tests:
  - `test_bumeran_vuelve_en_T`: con `[0, 300]` y el bumerán `[0, 0, −c]`, `offset_at(300/c)` es 0.
  - `test_bumeran_sigue_de_largo_y_vence` (borde): vence por distancia detrás del origen.
  - `test_rizo_parte_en_cero` y `test_rizo_hace_rulos_si_R_mayor_que_v_sobre_k`, viendo que `x` retrocede en algún `t`.
  - `test_curva_se_tuerce_hacia_su_signo`.
  - `test_add_de_un_kind_que_ya_esta_no_se_ofrece` (negativo, con `spin`), salvo `advance` y `harmonic`.
- [x] Pasan sin código nuevo. Si no, el arreglo va en `terms.py`.

### Tarea C5: El roce (T4)

**Archivos:** `balance.py` (`DragTerm(kind="drag", tau: float)`) y `world/terms.py` (`path_time`). Tests: `tests/test_terms.py`.

- [x] Tests: `test_roce_tiende_a_v_tau_f` (Hypothesis: `offset_at.x < v·τ_f` en todo `t`, y a `t = 10·τ_f` está a menos de `1e-3·v·τ_f`), `test_dos_roces_se_componen` (borde) y `test_roce_con_tau_grande_casi_no_frena` (negativo). Fallar, implementar, pasar.

### Tarea C6: El modo integrado: persecución y carga (V10 y V11)

**Archivos:** `balance.py` (`PursuitTerm(kind="pursuit", turn: float)` y `ChargeTerm(kind="charge", charge: float)`), `world/terms.py` (`is_guided(spec) -> bool`) y `world/weapons.py`. Tests: `tests/test_weapons.py`.

- `GuidedBullet(Bullet)`: guarda `guide: Vector2`, `heading: float` y `target: Enemy | None`, y sobreescribe `step(context)` y `position`.
  - En cada paso, la guía avanza `a(t) − a(t − STEP)` de los `advance` por `along`, por `ĥ`.
  - `ĥ` gira `Ω·STEP`, más la persecución (acotada a `turn·STEP`), más `(F·n̂)/rapidez·STEP` de la carga.
  - `F` es la suma de `pair_force` de cada enemigo vivo a menos de `charges.cutoff`, con `q` y `contact = radio del enemigo`.
  - La rapidez es `|a(t) − a(t − STEP)|/STEP`. Con rapidez 0, la carga no gira.
- `ProjectileWeapon` crea una `GuidedBullet` si `is_guided(spec)`.
- [x] Tests:
  - `test_persecucion_alcanza_al_que_gira`: un enemigo en círculo de radio 100 a 300 de distancia recibe el golpe antes de 3 s.
  - `test_persecucion_cero_va_derecho` (borde).
  - `test_persecucion_no_cambia_la_rapidez`: el largo de cada paso es `300·STEP`, con una tolerancia de `1e-9`.
  - `test_si_su_enemigo_muere_sigue_al_mas_cercano`.
  - `test_carga_contraria_se_tuerce_hacia_el_enemigo` y `test_carga_cero_va_derecho` (negativo).
- [x] Fallar, implementar, pasar. **Modo explicación** de `GuidedBullet.step`.

### Tarea C7: Crece y choca con radio (V12)

**Archivos:** `world/enemy.py` (`touched_by(start: Vector2, end: Vector2, radius: float) -> tuple[float, int] | None`, en el marco relativo como `hit_by`), `world/collisions.py` (`segment_segment_distance(a0, a1, b0, b1) -> float`, si no existe) y `world/weapons.py` (`Bullet.size -> float`). Tests: `tests/test_enemy.py` y `tests/test_collisions.py`.

- `touched_by` con `radius = 0` delega en `hit_by`. Con radio, devuelve la primera línea, por `t` del tramo, cuya distancia al tramo de la bala es `≤ radius`.
- [x] Tests:
  - `test_bala_que_crece_pega_lo_que_el_punto_no`.
  - `test_radio_cero_es_hit_by` (Hypothesis, borde): sobre tramos al azar, el mismo resultado que `hit_by`.
  - `test_radio_que_no_alcanza_no_pega` (negativo).
  - `test_distancia_entre_tramos_que_se_cruzan_es_cero`.
- [x] Fallar, implementar, pasar. **Modo explicación** de `touched_by`.

### Tarea C8: El rastro (T6)

**Archivos:** `world/weapons.py` (`ProjectileWeapon` suelta los puntos del rastro). Tests: `tests/test_weapons.py`.

- Un punto del rastro es una `Bullet` con `path = ()`, `trail.gap = 0`, `hit = ()`, `end = vanish` y `lifetime = trail.lifetime` del arma, nacida en la posición de la bala madre.
- [x] Tests: `test_rastro_deja_un_punto_cada_gap`, `test_punto_del_rastro_dura_su_lifetime`, `test_enemigo_que_pasa_por_el_rastro_pierde_una_linea`, `test_los_puntos_no_dejan_rastro` (borde) y `test_gap_cero_no_deja_rastro` (negativo). Fallar, implementar, pasar.

### Cierre del grupo C

- [x] La línea de Viaja de `weapon_formula`, con cada `kind`. La miniatura de la tarjeta usa `offset_at`, `spread` y las copias, y en modo integrado dibuja sin fuerzas.
- [x] Escenario `viaja`: `f₁` espiral con armónico, `f₂` bumerán, `f₃` persecución y `f₄` rastro. `poe capturas --escenario viaja`, y mostrar.
- [x] `uv run poe fast`. Commit: `feat: construir Viaja del catálogo de mejoras`.
- [x] Actualizar el #130. **Parar y esperar la aprobación.**

---

## Grupo D: Pega *(commit 4)*

### Tarea D0: Las tarjetas de Pega

- [x] Como B0. **Esperar la aprobación.**

### Tarea D1: El golpe y el renacer

**Archivos:** crear `src/circlebh/world/rebirth.py`; modificar `world/weapons.py` y `world/enemy.py` (`line_normal(k) -> Vector2`, la normal de la línea `k` en el plano, hacia afuera del centro). Tests: crear `tests/test_rebirth.py`.

**Interfaces que produce:**
- `Strike(enemy: Enemy, edge: int, point: Vector2, normal: Vector2)`: el golpe, con su punto en el plano.
- `Bullet` suma `generation: int`, `struck: tuple[Enemy, ...]`, `spent: dict[str, int]` y `born_on: Enemy | None` (el enemigo donde nació, que no golpea en su primer paso).
- `child(bullet, point, direction) -> Bullet` (`rebirth.py`): `t = 0`, el mismo `spec`, `generation + 1`, y hereda `struck` y `spent`.
- `on_hit(bullet: Bullet, strike: Strike, context: WeaponContext) -> tuple[bool, list[Bullet]]`: si la madre sigue, y las hijas. En D1, con `hit = ()`, devuelve `(False, [])`.
- `ProjectileWeapon.update` aplica `on_hit`, quita las líneas (`Hit`), y suma las hijas a `bullets` desde el paso siguiente.
- [x] Tests: `test_sin_reacciones_la_bala_muere_al_pegar` (lo de hoy), `test_la_hija_nace_en_el_golpe_con_t_cero` y `test_la_hija_no_pega_donde_nacio_en_su_primer_paso` (borde). Fallar, implementar, pasar.

### Tarea D2: Empujar y atravesar (P7 y P1)

**Archivos:** `balance.py` (`PushHit(kind="push", strength: float)`; `PierceHit` deja de rechazarse), `world/enemy.py` (`inertia -> float` y `apply_impulse(impulse: Vector2, point: Vector2) -> None`) y `world/rebirth.py`.

- `inertia`: `Σ mass_per_line·(L²/12 + |centro de la línea − centro de masa|²)`.
- `apply_impulse`: `velocity += J/mass`, y `omega += (r × J)/inertia`, con `r = point − position`. No hace nada con un anclado. `_recenter` pasa a mirar `omega` en vez de `spec.spin` (ADR 0027).
- [x] Tests:
  - `test_golpe_al_centro_empuja_sin_girar`, `test_golpe_al_borde_hace_girar` (borde) y `test_anclado_no_se_mueve` (negativo).
  - `test_atraviesa_a_count_mas_uno`, `test_no_cuenta_dos_veces_al_mismo` (borde) y `test_sin_usos_desaparece` (negativo).
- [x] Fallar, implementar, pasar. **Modo explicación** de `apply_impulse`.

### Tarea D3: Rebotar y refractarse (P4 y P6)

**Archivos:** `balance.py` (`BounceHit(kind="bounce", count: int)` y `RefractHit(kind="refract", count: int, eta: float)`) y `world/rebirth.py` (`reflect(u, n) -> Vector2` y `refract(u, n, eta) -> Vector2`).

- [x] Tests:
  - `test_rebote_sale_con_el_angulo_de_entrada` (Hypothesis sobre `u` y `n`: `u'·n = −u·n` y `|u'| = 1`).
  - `test_rebote_gastado_desaparece` (negativo).
  - `test_refraccion_con_eta_uno_sigue_derecho` (borde).
  - `test_refraccion_rasante_se_refleja` (borde).
  - `test_refractada_puede_pegar_al_otro_lado`.
- [x] Fallar, implementar, pasar.

### Tarea D4: Saltar al vecino (P5)

**Archivos:** `balance.py` (`ChainHit(kind="chain", count: int, radius: float)`) y `world/rebirth.py`.

- [x] Tests: `test_salta_al_vecino_mas_cercano_no_golpeado`, `test_sin_vecino_cerca_no_salta` (negativo) y `test_chain_no_salta_a_un_muerto` (foco 2: el vecino que murió en este paso no cuenta). Fallar, implementar, pasar.

### Tarea D5: Orbitar (P8)

**Archivos:** `balance.py` (`OrbitHit(kind="orbit", count: int, omega: float, seconds: float)`), `world/rebirth.py` y `world/weapons.py` (`Bullet.anchor_enemy: Enemy | None`).

- La hija tiene `path = (HarmonicTerm(along, ρ, Ω, π/2 + φ₀), HarmonicTerm(normal, ρ, Ω, φ₀))`, con `ρ = 1,2·radio` y `φ₀` el ángulo del golpe desde el centro, `anchor = EnemyAnchor`, `hit = ()`, `end = vanish` y `lifetime = seconds`.
- Cada `2π/Ω` segundos, la hija le quita al enemigo la línea cuyo punto medio queda más cerca de ella, y emite un `Hit`. Muere con el enemigo.
- [x] Tests: `test_orbita_quita_una_linea_por_vuelta`, `test_orbita_muere_con_su_enemigo` (borde) y `test_orbita_termina_a_los_seconds` (negativo). Fallar, implementar, pasar.

### Tarea D6: Varias líneas por golpe (P2)

**Archivos:** `world/enemy.py` (`remove_edges(k: int, count: int) -> list[int]`) y `world/weapons.py`.

- Quita `k`, después la siguiente y la anterior de `edges` (alternando), hasta `count` o hasta que no queden. Devuelve las quitadas, en orden.
- [x] Tests: `test_tres_lineas_seguidas`, `test_con_menos_lineas_quita_las_que_hay` (borde) y `test_una_linea_es_lo_de_hoy` (negativo). Fallar, implementar, pasar.

### Tarea D7: Dividirse (P3) y el orden fijo

**Archivos:** `balance.py` (`SplitHit(kind="split", count: int, depth: int)`) y `world/rebirth.py`.

- [x] Tests:
  - `test_split_suelta_m_en_cm`.
  - `test_split_gastado_no_se_divide` (negativo).
  - `test_rebotada_todavia_se_divide` (borde).
  - `test_split_profundo_tiene_su_cuenta` (foco 3): `m = 3` y `d = 4` dan, sumando las generaciones, a lo más 120 hijas por disparo.
  - `test_las_hijas_conservan_el_end`.
  - `test_cualquier_orden_de_hit_da_el_mismo_spec` (Hypothesis, Confirmación del 0034).
- [x] Fallar, implementar, pasar. **Modo explicación** de `on_hit` y su orden.

### Cierre del grupo D

- [x] La línea de Pega de `weapon_formula`.
- [x] Escenario `pega`: un grupo denso, con `f₁` dividiéndose, `f₂` rebotando y `f₃` orbitando a un grande. `poe capturas --escenario pega`, y mostrar.
- [x] `uv run poe fast`. Commit: `feat: construir Pega del catálogo de mejoras`.
- [x] Actualizar el #130. **Parar y esperar la aprobación.**

---

## Grupo E: Termina y el fundido *(commit 5)*

### Tarea E0: Las tarjetas de Termina

- [x] Como B0. **Esperar la aprobación.**

### Tarea E1: El final y el estallido (T2)

**Archivos:** `balance.py` (`BurstEnd(kind="burst", count: int)`), `world/rebirth.py` (`on_end(bullet, context) -> list[Bullet]`) y `world/weapons.py`.

- `on_end` corre solo cuando `expired`. Las hijas de `burst` tienen `end = vanish`.
- [x] Tests: `test_estallido_suelta_m_al_vencer`, `test_hijas_del_estallido_no_estallan` (borde) y `test_morir_al_pegar_no_estalla` (negativo). Fallar, implementar, pasar.

### Tarea E2: Volver a ti (T3)

**Archivos:** `balance.py` (`ReturnEnd(kind="return")`), `world/rebirth.py` y `world/weapons.py` (la hija desaparece al tocar el círculo del jugador).

- La hija tiene `path = (AdvanceTerm(along, (0, rapidez media)),)` y `end = vanish`, y se apunta con `aim_direction` hacia el jugador, con su velocidad.
- [x] Tests: `test_vuelve_y_desaparece_al_tocarte`, `test_si_la_esquivas_vence_en_su_alcance` (borde) y `test_vuelta_con_rapidez_media` (negativo: no usa la rapidez del último paso). Fallar, implementar, pasar.

### Tarea E3: Reaparecer (T5)

**Archivos:** `balance.py` (`WrapEnd(kind="wrap", count: int)`), `world/weapons.py` (`Bullet.center: Vector2`, que por defecto es `origin`) y `world/rebirth.py`.

- [x] Tests: `test_reaparece_en_el_punto_opuesto`, `test_cruza_el_circulo_entero_con_el_centro_original` (borde) y `test_wrap_gastado_desaparece` (negativo). Fallar, implementar, pasar.

### Tarea E4: El fundido (#123)

**Archivos:** `src/circlebh/settings.py` (`BulletSettings(fade: float)` y el campo `Settings.bullets`), `src/circlebh/settings.json` (`"bullets": {"fade": 0.2}`) y `render/world_view.py`. Tests: `tests/test_settings.py`.

- `render/world_view.py`: con `remaining < fade` y `end = vanish`, el color de la bala es la mezcla de `palette.foreground` y `palette.background` en `remaining/fade`.
- [x] Tests: `test_fade_fuera_de_0_1_se_rechaza` (negativo; el mundo ya prueba `remaining` en A3) y `test_settings_del_paquete_traen_fade`.
- [x] Fallar, implementar, pasar. `poe capturas` con una bala que se apaga al llegar al alcance, y mostrar. Proponer el valor de `fade` con la captura.
- [x] Anotar en la spec ("El fundido") y en el PR cómo se resolvió sin que `world/` conozca la pantalla.

### Cierre del grupo E

- [x] La línea de Termina de `weapon_formula`. Escenario `termina`: estallido, vuelta y reaparecer. `poe capturas --escenario termina`, y mostrar.
- [x] `uv run poe fast`. Commit: `feat: construir Termina y el fundido de la bala`.
- [x] Actualizar el #130. **Parar y esperar la aprobación.**

---

## Grupo F: la variedad *(commit 6)*

### Tarea F1: La clase de forma

**Archivos:** `world/cards.py` (`shape_class(spec: WeaponSpec) -> tuple` y `loadout_shape(state: Loadout) -> tuple`) y `balance.py` (sale `CardSpec.shape`). Tests: `tests/test_cards.py`.

- `deal` favorece a los pares que cambian `loadout_shape`.
- [x] Tests:
  - `test_es_de_forma_si_cambia_la_clase` (Hypothesis sobre tarjetas del balance).
  - `test_perilla_de_amplitud_no_es_de_forma`.
  - `test_arma_nueva_es_de_forma`.
  - `test_misma_semilla_mismos_valores_de_tarjeta` (#106).
  - `test_mano_trae_una_de_forma_si_hay` y `test_mano_sin_tarjetas_de_forma_no_falla` (borde).
- [x] Fallar, implementar, pasar.

### Tarea F2: El test de variedad

**Archivos:** crear `tests/test_variedad.py`.

- `test_variedad_de_formas` (`@pytest.mark.simulacion`): 500 partidas sin mundo, sobre `Loadout`, con 8 tarjetas al azar con efecto, elegidas con una `Random` propia. Mide la proporción de la `loadout_shape` más común y `2^H`, con `H` la entropía en bits.
- [x] Avisar cuánto tarda antes de correrlo (memoria "avisar la duración"). Correrlo con un tope y un piso provisorios y mostrar las medidas. **Proponer al autor el tope y el piso, y esperar.**
- [x] Escribir los valores aprobados, y que pase con `uv run pytest -m simulacion tests/test_variedad.py`.

### Cierre del grupo F y del issue

- [x] `uv run poe fast` y `uv run poe check`.
- [x] Commit: `test: proteger la variedad de formas (#106)`.
- [x] Los documentos:
  - las casillas de la tarea 8c en `docs/planes/2026-11-25-version-0-3-0.md`;
  - el README y `README.en.md`, si muestran el arma o las tarjetas;
  - `docs/diseno-del-juego.md`, si nombra campos viejos (`frame`, `harmonics`).
- [ ] La prueba manual: escribir los pasos en el chat y esperar el resultado del autor (memoria "prueba manual antes del PR").
- [ ] Revisar el diff contra los ADR 0029, 0033 y 0034, la spec y AGENTS.md. Mostrar el título y el cuerpo del PR, y esperar la aprobación.
