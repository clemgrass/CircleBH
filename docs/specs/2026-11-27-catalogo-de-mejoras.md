# El catálogo de mejoras, construido

Estado: **aprobada** el 2026-11-27 (#130), con las propuestas de Claude marcadas. Rama `feat/catalogo-de-mejoras`.

Construye el [ADR 0034](../decisiones/0034-el-arma-por-momentos.md) y los 36 conceptos aprobados de `docs/investigaciones/2026-11-27-catalogo-de-mejoras.md`. Absorbe al #106 (la variedad) y al #123 (el final de la bala). Es la tarea 8c del plan `docs/planes/2026-11-25-version-0-3-0.md`.

## Decisiones del usuario

Tomadas en la sesión del 2026-11-27.

1. **Cada concepto trae su tarjeta y además perillas para sus números** (A). Una perilla sin efecto no se ofrece, así que no aparece en la mano hasta que el arma tiene el concepto. Así `n` crece sin tope (ADR 0029). Se descartó traer solo la tarjeta que agrega (B), porque un `C₃` nunca llegaría a `C₈`. La contra: unas 55 tarjetas, con sus valores aprobados por el autor.
2. **El final de la bala se ve con un fundido solo en el dibujo** (A, #123). El mundo entrega cuánto le queda a la bala, entre 0 y 1, y `render/` baja su brillo en el último tramo. Se descartaron un `reach` que pase el borde de la vista (B), porque ata el balance al zoom de `settings.json` y no vale para caminos curvos, y las dos a la vez (C).
3. **Una bala que se apaga todavía pega.** El fundido no cambia el mundo: lo que se ve es lo que pasa.
4. **La persecución (V10) y la carga (V11) solo tuercen el rumbo; la rapidez la da el avance** (A). Resuelve la pregunta abierta del ADR 0034. Los demás términos se suman en el marco del rumbo de ese momento. Se descartó la física completa (B), porque `d/dt` y `∫dt` perderían su sentido y una bala podría orbitar sin fin.
5. **Se construye en el orden del issue:** la estructura de una vez, después los conceptos momento por momento, y al final la variedad y el fundido. Se descartaron migrar con los dos `WeaponSpec` conviviendo, porque duplica todo y el ADR saca `frame` de una vez, y construir conceptos antes de la estructura, porque escribe dos veces lo mismo.
6. **El arma se rearma desde la base, en un orden fijo, y lo que se excluye se elige una vez por arma** (A). Cada arma guarda las tarjetas que tomó, y su `spec` se arma de nuevo con ellas. Así las mismas tarjetas dan la misma arma en cualquier orden, como pide el ADR 0029, también fuera de `hit` y `copies`. Se descartó que cada tarjeta cambie el arma al tomarla (B), porque el orden importaría en el avance, los operadores, las perillas y los `set`. La contra: el jugador se compromete, y un `C₃` no pasa a abanico. *(2026-11-27, al revisar la spec.)*
7. **El autor aprobó, sin cambios, estas propuestas de Claude:** el valor por semilla de una tarjeta `add` o `set` es el número principal de su plantilla; una sola función de apuntar para todo camino que sea fórmula; el ritmo (N12) reemplaza al `cooldown`; los sectores de `fₖ` corridos en `π/n·(k − 1)`; la duración la pone la tarjeta que la necesita; los precios y el rendimiento quedan fuera; el tope y el piso de la variedad se proponen después de medir.

## Para qué

Que mejorar el punto sea el corazón del juego (ADR 0033): las formas salen de combinar tarjetas, y cada tarjeta cambia una ley que se ve en pantalla. El catálogo ya está aprobado en papel. Falta que exista en el código y en el balance.

## Metas, no-metas y anti-metas

- **Metas:**
  - `WeaponSpec` con la forma del ADR 0034, y el punto de hoy igual que antes;
  - los 36 conceptos, cada uno con su caso feliz, uno borde y uno negativo, y sus tarjetas;
  - la variedad (#106): valores por semilla, una mano con una tarjeta de forma si hay alguna, y el test de variedad;
  - el final de la bala (#123): el fundido de `end: vanish` y una perilla de `reach`;
  - la miniatura, la fórmula de la tarjeta y la voz del arma con la forma nueva.
- **No-metas:**
  - los precios y las contras de cada concepto (tarea 17);
  - el rendimiento: `Cₙ` con `n = 64`, una división con `mᵈ` puntos o un rastro largo pueden llenar el cuadro, y eso es del #42;
  - las mejoras fuera del ataque (tareas 14 y 15);
  - afinar los números (tarea 20). Los valores de esta spec son de partida.
- **Anti-metas:**
  - una tarjeta que solo sube un número sin que se vea qué cambió;
  - una fórmula escrita a mano para una mezcla, en vez de sumar conceptos;
  - que el orden en que se toman las tarjetas cambie el arma (ADR 0029 y 0034);
  - que `world/` conozca la pantalla para apagar una bala;
  - que el azar salga de otro lado que `World.rng` (ADR 0005).

## Enfoques considerados

Ver la decisión 5. El ADR 0034 ya eligió la forma (K por momentos) contra J, K y L.

## Diseño

Lo que no viene de "Decisiones del usuario" ni de un ADR es propuesta de Claude, y va marcado *(propuesta)*. Lo que no se decide aquí lo resuelve quien construye y lo cuenta en el PR.

### La forma del arma

Sigue el JSON del ADR 0034, con tres ajustes *(propuesta)*:

- **Todo valor único es un objeto con `kind`,** también `origin` y `anchor`, que el ADR muestra como texto. Así una tarjeta `set` los pone a todos igual, y N13 lleva su ventana.
- **Los `kind` de los valores únicos no se repiten entre momentos,** para que la tarjeta `set` diga solo el valor y el código sepa dónde va. El ancla al jugador se llama `follow`, para no chocar con el origen `player`.
- **Sale `kind: "projectile"` del arma.** Todo ataque es un punto (ADR 0033), y el ADR 0034 no lo lleva.

```json
"weapon": {
  "title": "Punto",
  "birth": {
    "aim":     {"kind": "ranked", "order": "nearest"},
    "cadence": {"kind": "cooldown", "seconds": 0.6},
    "origin":  {"kind": "player"},
    "spread":  {"kind": "single"},
    "copies":  []
  },
  "path":   [{"kind": "advance", "axis": "along", "coefficients": [0.0, 300.0]}],
  "anchor": {"kind": "birth"},
  "hit":    [],
  "end":    {"kind": "vanish"},
  "trail":  {"gap": 0.0, "lifetime": 2.0},
  "payload": {"size": 0.0, "growth": 0.0, "lines": 1},
  "reach": 700.0,
  "lifetime": 0.0,
  "tau": 0.5
}
```

`trail.gap: 0` es "sin rastro"; `trail.lifetime` vale desde que hay rastro *(propuesta: así T6 es una perilla `set` de `gap`)*.

**`check_weapons`** deja la lista de rechazos (Confirmación del 0034). Solo revisa valores imposibles, nombrando el campo: `reach`, `tau` y los segundos de `cooldown` mayores que 0, y `lines` de al menos 1.

### El alcance y la duración

- **El alcance se mide como distancia a donde nació la bala,** `|p(t) − origen(t)|`, y no como el avance *(propuesta)*. Para el punto es lo mismo. El bumerán, que vuelve, sigue de largo por detrás de ti hasta su alcance, y la espiral termina igual que antes.
- **La bala termina con lo primero que pase:** el alcance, o `lifetime` si es mayor que 0.
- **La duración la pone la tarjeta que la necesita** (decisión 6). Las tarjetas `add`, `set` y `operator` llevan un campo `lifetime`. Si el arma tiene `lifetime: 0`, queda con ese valor, y si ya tiene uno, no cambia. La necesitan `d/dt` (la mina, V4) y el roce (T4), cuyo avance nunca llega al alcance.
- **Cuánto le queda,** `remaining ∈ [0, 1]`: `1 − max(distancia/reach, edad/lifetime)`, sin el segundo término si `lifetime` es 0. Es lo único que `render/` necesita para el fundido.

### La trayectoria

- **En modo fórmula** (sin `pursuit` ni `charge`): `p(t) = origen(t) + R(θ₀ + Ω·t)·Σ términos(s(t))`, como en el ADR 0034.
  - `origen(t)`: donde nació (`birth`), el jugador de ahora (`follow`) o el centro de un enemigo (`enemy`, solo en las hijas de `orbit`).
  - `Ω` es la suma de los `spin`.
  - `s(t)` es el tiempo del camino: `t` sin roce, y con un `drag` de constante `τ_f`, `s(t) = τ_f·(1 − e^{−t/τ_f})` (T4). Con varios `drag`, se componen en el orden de la lista *(propuesta)*.
  - Cada término va por su eje: `along` (`û`) o `normal` (`n̂`).
- **`advance`:** `a(t) = Σ cᵢ·tⁱ` sobre `coefficients`.
  - `d/dt`: `c'ᵢ₋₁ = τ·i·cᵢ`, y `c₀` se pierde. Sobre el punto da `[150]`, igual que hoy `v·τ`.
  - `∫dt`: `c'ᵢ₊₁ = cᵢ/(τ·(i + 1))`, y `c'₀ = 0`. Sobre el punto da `[0, 0, 300]`, igual que hoy `v·t²/(2τ)`.
  - `d/dt` deshace a `∫dt` siempre; `∫dt` deshace a `d/dt` cuando `c₀ = 0`.
  - Actúan sobre todos los `advance` de la lista.
- **`harmonic`:** `A·sin(k·t + φ)`, por su eje.
- **En modo integrado** (con algún `pursuit` o `charge`), decisión 4:
  - un punto guía avanza por su rumbo `ĥ` lo que crece `a(t)` de los `advance` por `along` en cada paso;
  - la persecución gira `ĥ` hacia su enemigo, a lo más `ω_max·dt` por paso. Su enemigo es el que apuntó el arma al disparar. Si el disparo no apuntó a nadie (`step`, `centroid`) o es una hija, es el apuntable más cercano a la bala al nacer. Si muere, pasa al apuntable más cercano a la bala en ese paso, y sin ninguno va derecho *(propuesta)*;
  - la carga suma la fuerza de la ley de cargas sobre una carga `q` de masa 1, y solo su parte normal gira `ĥ`: `Δθ = (F·n̂)/rapidez·dt`;
  - el giro (`spin`) suma `Ω` a lo que gira `ĥ`;
  - la posición es `guía + R(ĥ)·(lo demás)`: los `advance` por `normal` y los armónicos, en el marco del rumbo de ese momento.
- **El ancla con el modo integrado:** con `follow`, la guía se suma al jugador igual que en el modo fórmula *(propuesta)*.

### Apuntar

- **Una sola función,** `aim_direction`, para todo camino en modo fórmula *(decisión 6)*. El camino entero gira con `û`. Por eso basta encontrar el menor `t > 0` en que `|o(t)| = |d + vₑ·t|` y girar `û` en `ángulo(d + vₑ·t) − ángulo(o(t))`.
  - `o(t)` es el desplazamiento del camino sin girar, `d = objetivo − origen` y `vₑ` es la velocidad del objetivo.
  - Con `follow`, `vₑ` es relativa: la del objetivo menos la tuya.
  - El cruce se busca de paso en paso hasta que la bala termina, y se afina con bisección.
  - Si no hay cruce (la mina que no llega, o un objetivo que escapa), apunta a donde está el objetivo.
  - Con el punto de hoy da el mismo rumbo que `intercept`, con una tolerancia de `1e-6`.
- **En modo integrado,** apunta igual, como si no hubiera fuerzas.

### Nace

| Campo | `kind` | Números | Concepto |
|---|---|---|---|
| `aim` | `ranked` | `order`: `nearest`, `farthest`, `most_lines` o `threat` | base, N8 |
| | `step` | `angle` (`ψ`) | N6 |
| | `centroid` | `radius` (`ρ`) | N9 |
| `cadence` | `cooldown` | `seconds` | base |
| | `rhythm` | `hits` (`k` de `E(k, 16)`) | N12 |
| | `motion` | `seconds`, `rate` (`c`) | N11 |
| `origin` | `player` | — | base |
| | `last_hit` | `window` (`T`) | N13 |
| `spread` | `single` | — | base |
| | `rotated` | `count` (`n`) | N1 |
| | `sectors` | `count` (`n`) | N2 |
| | `fan` | `count` (`n`), `width` (`α`) | N3 |
| `copies` | `parallel` | `distance` (`d`) | N4 |
| | `mirror` | — | N5 |

- **`ranked`** es el `ranked_target` de hoy, con la clave que diga `order`. `fₖ` toma el `k`-ésimo según esa clave, y la cuenta da la vuelta (ADR 0033).
- **`step`:** el disparo sale `ψ` más allá del anterior, sin mirar enemigos. El primero, después de tomar la tarjeta, sale hacia su enemigo, o hacia `+x` si no hay ninguno. Siempre dispara, aunque no haya enemigos *(propuesta)*. El arma guarda el ángulo del último disparo.
- **`centroid`:** apunta al centro de masa de los enemigos apuntables a menos de `ρ` del origen, con su velocidad media como `vₑ`. Si no hay ninguno, o el centro cae en el origen, no dispara.
- **`rhythm`:** dispara en los golpes de `E(hits, 16)` sobre las semicorcheas del compás del director (`director.bpm`). El arma necesita el paso del mundo para saber en qué semicorchea está.
- **`motion`:** `cooldown = seconds·(1 + c·s/s_max)`, con `s` tu rapidez y `s_max` la de `player.speed`. Con `c < 0` disparas más rápido mientras te mueves.
- **`cooldown` no baja de un paso** (foco 4 del plan) en ningún tipo de cadencia.
- **`last_hit`:** el disparo nace donde pegó el último disparo de esa arma, si fue hace menos de `T` segundos. Si no, nace en el jugador. `ranked` se cuenta desde ese origen.
- **`rotated`:** `ûⱼ = R(2πj/n)·û`, con `j = 0, …, n − 1`, sin tope (foco 3).
- **`sectors`:** `n` sectores de `2π/n`, el primero centrado en `û` y corrido `π/n·(k − 1)` para `fₖ`. Cada sector apunta al enemigo más cercano que tenga, y un sector vacío no dispara. Si no hay ningún enemigo, no dispara.
- **`fan`:** `ûⱼ = R(α·(j/(n − 1) − 1/2))·û`. Con `n = 1`, es `single`.
- **Las copias van en orden fijo** *(propuesta, del plan viejo)*: primero `parallel` (cada una duplica en `±d` por `n̂`) y después `mirror` (cada una duplica con la normal invertida, `y → −y`, y `Ω → −Ω`). Un disparo suelta `|spread| · 2^{copias}` balas.
- **Cada disparo es un `Shot`,** suelte las balas que suelte.

### Viaja

| Campo | `kind` | Números | Concepto |
|---|---|---|---|
| `path` | `advance` | `axis`, `coefficients` | base, V4, V5, V7, V9 |
| | `harmonic` | `axis`, `amplitude`, `k`, `phase` | V1, V2, V8 |
| | `spin` | `omega` (`Ω`) | V3 |
| | `drag` | `tau` (`τ_f`) | T4 |
| | `pursuit` | `turn` (`ω_max`) | V10 |
| | `charge` | `charge` (`q`) | V11 |
| `anchor` | `birth`, `follow` y `enemy` | — | base, V6, P8 |
| `payload` | — | `growth` | V12 |
| `trail` | — | `gap`, `lifetime` | T6 |

- **V7, el bumerán:** un `advance` por `along` con `[0, 0, −c]`. Con el avance del punto, da `v·t − c·t²`.
- **V8, el rizo:** una tarjeta `add` que suma tres elementos: un armónico por `along` `(R, k, π)`, uno por `normal` `(R, k, −π/2)` y un `advance` por `normal` `[R]`. Juntos dan `R·(−sin kt, 1 − cos kt)`, que parte en 0. Por eso `add` lleva una lista de elementos y no uno solo *(propuesta; el ADR dice "un elemento")*.
- **V9, la curva:** un `advance` por `normal` con `[0, 0, c]`.
- **V12, crece:** el radio es `size + growth·t`. Con radio mayor que 0, la bala choca como un círculo que barre: pega en la primera línea a menos del radio de su tramo, medido en el marco del enemigo como `hit_by`. Es una función nueva de `world/`, que con radio 0 da lo mismo que `hit_by`.
- **T6, el rastro:** cada `gap` segundos, la bala deja un punto quieto que dura `trail.lifetime`. El punto es otra bala del arma, quieta, sin rastro ni reacciones (`hit: []`), que pega cuando una línea pasa sobre ella (`hit_by` ya mide el tramo relativo). Los puntos del rastro no dejan rastro. Desde la 1.0.0, las hijas que nacen de a varias (`split` y `burst`) tampoco (ADR 0040).

### Pega: renacer

- **El orden es el del ADR 0034, y la lista `hit` se guarda ordenada:** `push`, después la primera con usos entre `pierce`, `bounce`, `refract`, `chain` y `orbit`, y al final `split`, si la bala no siguió.
- **La bala guarda su generación, a quién ya pegó y cuántos usos gastó de cada reacción** *(propuesta: el ADR dice "generación y a quién ya pegó", pero con varias reacciones hay que saber cuál se gastó)*. `split.depth` se cuenta con las divisiones gastadas, no con la generación: una bala que rebotó dos veces todavía se divide.
- **Al renacer,** las hijas nacen en el punto del golpe con `t = 0`, el mismo `spec` y la generación más uno. Heredan a quién ya pegó y los usos gastados. Cada hija es un disparo nuevo: su alcance se mide desde donde nació, con `lifetime` entero y `remaining` en 1 *(propuesta)*. La excepción es `wrap` (ver Termina).
- **A quién ya pegó** *(propuesta)*:
  - una bala con `pierce` no vuelve a pegarle a un enemigo que ya golpeó: así no cuenta dos veces la línea de salida;
  - `chain` salta solo a enemigos que la bala no golpeó;
  - las hijas de `bounce`, `refract` y `split` no pegan, en el paso en que nacen, al enemigo donde nacieron; después sí. Una bala refractada puede pegar en el otro lado del mismo enemigo.

| `kind` | Números | Qué hace | Concepto |
|---|---|---|---|
| `push` | `strength` (`μ`) | impulso `J = μ·v·û` en el punto del golpe | P7 |
| `pierce` | `count` | sigue igual, sin renacer | P1 |
| `bounce` | `count` | renace con `û' = û − 2(û·n̂)·n̂` | P4 |
| `refract` | `count`, `eta` (`η`) | renace torcida por Snell; si no hay refracción, se refleja | P6 |
| `chain` | `count`, `radius` (`ρ`) | renace hacia el enemigo más cercano a menos de `ρ` que no golpeó | P5 |
| `orbit` | `count`, `omega`, `seconds` | renace girando en torno al enemigo | P8 |
| `split` | `count` (`m`), `depth` (`d`) | suelta `m` hijas en `Cₘ` alrededor de `û`, hasta la generación `d` | P3 |

- **`push`:** el enemigo gana `Δv = J/M` y `Δω = (r × J)/I`, con `I` el momento de inercia de sus líneas en torno a su centro de masa. Es una función nueva, `Enemy.apply_impulse`. No mueve a los anclados. El tope de rapidez de `Enemy.step` sigue valiendo *(propuesta)*. Un enemigo sin giro que recibe `Δω` empieza a girar como cuerpo rígido (ADR 0027).
- **`chain`:** si no hay vecino a menos de `ρ`, la reacción no tiene usos en ese golpe y se pasa a la siguiente.
- **`orbit`:** la hija tiene `anchor: enemy`, un camino de dos armónicos que da un círculo de radio `1,2·radio` del enemigo, y su propia duración `seconds`. Como ese círculo queda fuera de todas sus líneas, **le quita una línea por vuelta** (`2π/Ω`): la más cercana a la hija en ese momento, sin morir. Termina cuando el enemigo muere o se cumple `seconds` *(propuesta: un círculo que cruzara las líneas no sirve con el enemigo círculo, cuya única línea es su borde)*.
- **`payload.lines` (P2):** el golpe quita la línea que cruzó y `lines − 1` más, alternando entre la siguiente y la anterior en `edges`. Si al enemigo le quedan menos, quita las que haya.
- **Cada línea quitada es un `Hit`,** como hoy.

### Termina

| `kind` | Números | Qué hace | Concepto |
|---|---|---|---|
| `vanish` | — | desaparece, con fundido en el dibujo | base, #123 |
| `burst` | `count` (`m`) | suelta `m` hijas en `Cₘ` | T2 |
| `return` | — | renace hacia donde vas a estar tú y desaparece al tocarte | T3 |
| `wrap` | `count` (`w`) | reaparece en `2·origen − p`, con el mismo `û` | T5 |

- **`end` actúa solo cuando la bala llega a su alcance o a su `lifetime`,** haya pegado antes o no *(propuesta; el catálogo dice "sin haber pegado" en T2, pero una bala que pegó y siguió llega igual a su final)*. Una bala que muere al pegar, sin reacción que la siga, no dispara su `end`.
- **Las hijas de `bounce`, `refract`, `chain` y `split` conservan el `end` del arma,** porque nacen con el mismo `spec` (ADR 0034). Las hijas de `burst` y `return` terminan con `vanish`, para que no se repitan sin fin.
- **`return`:** la hija va derecho hacia ti, apuntada con `aim_direction` a donde vas a estar, con tu velocidad, a la rapidez media de su viaje (`reach / edad`). Desaparece al tocar tu círculo, o al llegar a su alcance si la esquivas *(propuesta: con el camino del arma, una onda o una espiral podrían no volver nunca)*.
- **`wrap`:** la hija guarda el centro de la bala original. Reaparece en `2·centro − p`, mide su alcance desde ese centro y cruza el círculo entero. Cada vuelta gasta un uso.

### Las tarjetas

| `kind` | Qué hace | Valor por semilla |
|---|---|---|
| `knob` | cambia un número por su ruta: `op` `add`, `mul` o `set` *(`set`, propuesta)* | el valor |
| `add` | suma elementos a `path`, `copies` o `hit` | reemplaza el número `field` de los elementos |
| `set` | pone un valor único (`aim`, `cadence`, `origin`, `spread`, `anchor` o `end`) | reemplaza el número `field` del valor |
| `operator` | `derive` o `integrate` sobre los `advance` | — |
| `weapon` y `player` | como hoy | como hoy |

- **La ruta de una perilla** nombra el momento y el `kind`, como `path.harmonic.amplitude` o `birth.spread.count`. En una lista, cambia todos los elementos de ese `kind`. En un valor único, solo si es de ese `kind`. Sobre una lista de números, como `coefficients`, cambia cada uno.
- **El valor por semilla:** una tarjeta `add` o `set` trae su plantilla con los números fijos, `field` dice cuál reemplaza la semilla (`""` si ninguno) y `values` son los posibles. `Offer.value` sigue siendo un número. Sin `field`, `values` es `[0]`.
- **El arma se rearma desde la base** (decisión 6). `Loadout` guarda, por arma, las tarjetas que tomó con su valor (`Offer`), y el `spec` sale de aplicarlas a la función base en este orden:
  1. los `set`;
  2. los `add`;
  3. los operadores, que se cancelan de a pares: con `i` integrales y `d` derivadas, se integra `i − d` veces, o se deriva `d − i` veces *(propuesta: así `d/dt` e `∫dt` se deshacen siempre como tarjetas, aunque `d/dt` pierda `c₀`)*;
  4. las perillas que suman;
  5. las perillas que multiplican, o que ponen (`set`).

  Las listas quedan en un orden canónico: `hit` en el del ADR 0034, `copies` con `parallel` antes que `mirror`, y `path` por `kind` y, dentro de un `kind`, por sus números. El mundo guarda el `spec` ya armado de cada arma, y lo rearma solo al elegir una tarjeta.
- **Lo que se excluye se elige una vez por arma** (decisión 6). Si un valor único ya lo puso una tarjeta `set`, no se ofrece otro `set` para ese campo. El valor base (el `ranked` del punto, por ejemplo) no cuenta como elegido.
- **Sin efecto, no se ofrece** (ADR 0029). Se compara el `Loadout` antes y después, y además:
  - un `add` de un `kind` que el arma ya tiene no se ofrece, salvo `advance` y `harmonic`, que se suman *(propuesta: dos `pierce` serían un `count` mayor, y eso lo hace su perilla)*;
  - el reflejo no se ofrece si ningún término tiene parte por `normal` ni giro.
- **`shape` sale del balance y se calcula:** una tarjeta es de forma si cambia `shape_class` *(propuesta: un dato a mano puede mentir)*.
- **Las tarjetas, por concepto** (los valores se muestran al autor por grupo antes de escribirlos):

| Grupo | Tarjetas que agregan o ponen | Perillas |
|---|---|---|
| Base | — | `birth.cadence.seconds` (`mul`, existe), `path.advance.coefficients` (`mul`, existe), `reach` (`mul`, #123) |
| Nace | `set` de `rotated`, `sectors`, `fan`, `step`, `centroid`, `motion`, `rhythm` y `last_hit`; tres `set` de `ranked` (`farthest`, `most_lines`, `threat`); `add` de `parallel` y `mirror` | `count` de `rotated`, `sectors` y `fan`; `width` de `fan`; `distance` de `parallel`; `radius` de `centroid`; `hits` de `rhythm` |
| Viaja | `add` de armónico por `normal` (V1) y por `along` (V2), `spin`, bumerán, rizo, curva, `pursuit`, `charge` y `drag`; `set` de `follow`; `operator` `derive` e `integrate` | `amplitude` de `harmonic`; `omega` de `spin`; `turn` de `pursuit`; `charge` de `charge`; `payload.growth` (`add`); `trail.gap` (`set`, T6) y después `trail.gap` y `trail.lifetime` (`mul`) |
| Pega | `add` de `push`, `pierce`, `bounce`, `refract`, `chain`, `orbit` y `split` | `count` de cada uno; `depth` de `split`; `radius` de `chain`; `seconds` de `orbit`; `strength` de `push`; `payload.lines` (`add`) |
| Termina | `set` de `burst`, `return` y `wrap` | `count` de `burst` y `wrap` |

### La tarjeta en pantalla

- **La miniatura** usa la misma función de posición que el mundo, con `spread` y las copias, y sin enemigos. En modo integrado, dibuja el camino sin fuerzas. Las reacciones al pegar no se ven, porque no hay enemigos.
- **La fórmula** se escribe momento por momento, con una línea por cada uno que no esté en su valor base: `Nace`, `Viaja` (la suma de términos, como hoy), `Pega` y `Termina`. El reverso subraya lo nuevo, como hoy.

### La voz del arma

`weapon_pattern` sale de la cadencia:
- `cooldown` y `motion`: `E(min(16, round(compás/seconds)·balas por disparo), 16)`, como el plan viejo (foco 3);
- `rhythm`: `E(hits, 16)`, que ahora manda sobre la música.

### La variedad (#106)

- **La clase de forma de lo que tienes** es la tupla de las `shape_class` de tus armas, en orden. Por eso sumar un arma también es de forma, como hoy `new_weapon` *(propuesta)*.
- **`shape_class(spec)`:** una tupla con el `kind` de cada valor único, `count` de `spread`, los `kind` de las copias, los `kind` y ejes de `path`, el grado de cada `advance` y los `k` de los armónicos, el `kind` del ancla, los `kind` de `hit` y el de `end`, y si hay rastro. Deja fuera lo que solo escala: rapidez, amplitud, `Ω`, cooldown, tamaño, alcance, duración y los `count` de las reacciones.
- **Los valores por semilla** ya salen de `World.rng` en `deal`. Un test lo fija.
- **La mano con una de forma** ya está en `deal`. Cambia de dónde sale `shape`.
- **El test de variedad** (`simulacion`): 500 partidas de 8 tarjetas al azar con efecto. La forma más común no pasa del tope, y `2^H` no baja del piso. **Se mide primero y después se proponen el tope y el piso** (decisión 6).

### El fundido (#123)

- `Bullet.remaining` (ver "El alcance y la duración").
- En `render/`, una bala con `end: vanish` baja su brillo cuando `remaining` cae bajo una fracción, de la configuración (`settings.json`, ADR 0018): es cómo se ve, no una entidad.
- La perilla de `reach` es la de la tabla de tarjetas, con su valor aprobado por el autor.
- Queda escrito en el PR y en esta spec: el mundo no conoce la pantalla, y el fundido vive solo en el dibujo.
- **Cómo quedó** *(2026-11-28)*: `world/bullets.py` da `Bullet.remaining`, y `render/world_view.py` mezcla el trazo con el fondo en `remaining / fade` cuando `remaining < fade` y el `end` es `vanish`. `fade` vive en `settings.json` (`bullets.fade`, 0,2) y se valida entre 0 y 1. La bala que se apaga pega igual (decisión 3). El escenario `fundido` lo muestra: a 638 de distancia, la bala va con el 44 % de su brillo.

### Dónde va cada cosa

- **`balance.py` y `balance.json`:** las dataclasses de cada concepto, las uniones por momento y las tarjetas.
- **`world/terms.py`:** el camino en modo fórmula, los operadores y `aim_direction`.
- **`world/weapons.py`:** `Bullet` (fórmula e integrada), `ProjectileWeapon`, el nacer y las reacciones.
- **`world/enemy.py`:** `apply_impulse`, el choque con radio y quitar varias líneas.
- **`world/cards.py`:** las tarjetas nuevas, la regla de efecto y `shape_class`.
- **`render/` y `audio/`:** la miniatura, la fórmula, el fundido y la voz.
- **`scenes/scenarios.py`:** un escenario de captura por grupo.
- **El mundo le pasa a cada arma un contexto por paso:** tu posición y tu velocidad, los enemigos, el paso del mundo y el compás *(propuesta: `motion`, `rhythm`, `follow` y `return` los necesitan)*.

### Los commits y las paradas

Un commit por grupo: la estructura, Nace, Viaja, Pega, Termina (con el fundido) y la variedad. Al cerrar cada grupo, Claude muestra el resultado y espera la aprobación del autor antes de seguir (AGENTS.md). Las tarjetas de cada grupo se muestran en una tabla antes de escribirlas.

## Escenarios de test

Cada concepto lleva un caso feliz, uno borde y uno negativo (AGENTS.md). Entran tal cual los de la **Confirmación** del ADR 0034 y los casos de foco `test_cn_grande_sin_tope` y `test_ritmo_con_cn_no_pasa_de_16`. Aquí van los que esta spec suma, por grupo; el plan los nombra uno a uno.

**La estructura**
- **Feliz:** el punto de `balance.json` da `p₀ + v·t·û` en cualquier `t` (Hypothesis), y una partida con la misma semilla da los mismos `Shot` y `Hit` que antes del cambio.
- **Borde:** `d/dt` sobre el punto da `[150]` y `∫dt` da `[0, 0, 300]`, las posiciones de los grados 0 y 2 de hoy.
- **Negativo:** un `aim` con un `kind` desconocido no carga, y el error nombra `weapon.birth.aim.kind`.
- **Feliz:** `aim_direction` con el punto da el rumbo de `intercept` (Hypothesis, tolerancia `1e-6`).
- **Borde:** `aim_direction` con una espiral llega al enemigo quieto después de girar.
- **Negativo:** `aim_direction` con una mina que no llega apunta a donde está el enemigo.

**Nace** (uno por concepto; ejemplos)
- `rotated`: `n = 64` da 64 balas a `2π/64` (foco 3); con un enemigo, la copia 0 va hacia él; `n = 1` es `single`.
- `sectors`: rodeado por 4 enemigos en cruz, `C₄` dispara 4; con uno solo, dispara 1; sin enemigos, no dispara.
- `step`: con `ψ` áureo, 100 disparos no repiten ángulo; sin enemigos, igual dispara; con `ψ = 2π·1/4`, solo hay 4 direcciones.
- `rhythm`: `E(5, 16)` da 5 disparos por compás; con `hits = 16`, uno por semicorchea; con `Cₙ`, la voz no pasa de 16 (foco 3).
- `motion`: con `c < 0`, moverse acorta el cooldown; quieto, es `seconds`; nunca baja de un paso.
- `last_hit`: después de pegar, el disparo nace en el golpe; pasado `T`, vuelve al jugador; sin golpes, nace en el jugador.
- `ranked` con `farthest`: `f₁` apunta al más lejano; con empate, al primero de la lista; sin enemigos, no dispara.
- `centroid`: dispara al centro del grupo; con un grupo que te rodea parejo, no dispara; fuera de `ρ`, no cuenta.
- `fan`, `parallel` y `mirror`: posiciones de sus fórmulas; el reflejo no se ofrece sin parte normal ni giro.

**Viaja**
- Cada término sigue su fórmula (Hypothesis sobre `t`); dos armónicos se suman; `spin` gira la suma en `Ω·t`.
- El bumerán vuelve a donde nació en `T = v/c`; el rizo parte en 0; la curva se tuerce hacia el signo de `c`.
- `follow`: la bala se mueve con el jugador; con el jugador quieto, es `birth`.
- `drag`: el avance tiende a `v·τ_f` y nunca lo pasa; la tarjeta pone `lifetime` si era 0, y no lo cambia si ya había uno.
- `pursuit`: la bala llega a un enemigo que se mueve en círculo; con `turn = 0`, va derecho; su rapidez es la del avance; si su enemigo muere, sigue al más cercano.
- `charge`: una carga del signo contrario se tuerce hacia un enemigo y no se acelera; con `q = 0`, va derecho.
- `growth`: una bala que crece pega a una línea que un punto no tocaría; con radio 0, da lo mismo que `hit_by`.
- El rastro deja un punto cada `gap`, que dura `trail.lifetime`; un enemigo que pasa encima pierde una línea; los puntos no dejan rastro.

**Pega**
- Con Hypothesis, cualquier orden de las mismas tarjetas `add` de `hit` da el mismo `spec` (Confirmación del 0034).
- `pierce`: atraviesa a `count + 1` enemigos distintos y no cuenta dos veces al mismo.
- `bounce`: el ángulo de salida es el de entrada respecto de la línea; con `count` gastado, desaparece.
- `refract`: con `η = 1`, sigue derecho; con ángulo rasante y `η < 1`, se refleja.
- `chain`: salta al vecino más cercano que no golpeó; sin vecino a menos de `ρ`, no salta.
- `orbit`: la hija gira en torno al enemigo y le quita una línea por vuelta; muere con él o a los `seconds`.
- `split`: suelta `m` hijas en `Cₘ`; con `depth` gastado, no se divide más; las hijas no pegan al mismo enemigo al nacer; una bala que rebotó todavía se divide.
- Una bala que muere al pegar no dispara su `end`; las hijas de `split` conservan el `end` del arma.
- `push`: un golpe en el centro empuja sin girar, y uno en el borde hace girar; un anclado no se mueve.
- `payload.lines = 3` quita tres líneas seguidas; con menos líneas, quita las que haya.

**Termina**
- `burst` suelta `m` puntos al llegar al alcance, y sus hijas no estallan; `return` vuelve derecho y desaparece al tocarte; `wrap` reaparece en `2·centro − p` con el centro original, `count` veces.
- Termina con lo primero que pase: el alcance o `lifetime`.
- `remaining` va de 1 a 0; una bala con `remaining` cerca de 0 todavía pega; con `lifetime: 0`, solo cuenta el alcance.

**Las tarjetas y la variedad**
- Con Hypothesis, cualquier orden de las mismas tarjetas (de todos los tipos) da el mismo `spec` (decisión 6).
- Derivar y después integrar, o al revés, deja el arma como estaba, también con `c₀ ≠ 0`.
- Con un reparto ya puesto por una tarjeta, no se ofrece otro; con el reparto base, sí.
- Una perilla sobre `path.harmonic.amplitude` cambia todos los armónicos; una ruta a un `kind` que el arma no tiene no se ofrece (Confirmación del 0034).
- Un `add` de un `kind` que ya está no se ofrece, salvo `advance` y `harmonic`.
- La misma semilla da los mismos valores de tarjeta; la mano trae una de forma si hay alguna, y sin ninguna, no falla.
- Una tarjeta es de forma si y solo si cambia `shape_class`.
- `test_variedad_de_formas` (`simulacion`) con el tope y el piso aprobados.

## Preguntas abiertas

- **Los valores de cada tarjeta:** se muestran al autor por grupo, antes de escribirlos.
- **El tope y el piso de la variedad:** se proponen después de medir.
- **La fracción del fundido** en `settings.json`: se propone con la captura.
- **Si una perilla tiene que poder mejorar un solo elemento de una lista:** sigue abierta, como en el ADR 0034.
