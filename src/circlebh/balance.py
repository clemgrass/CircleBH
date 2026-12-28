"""Parámetros de las entidades del juego, como dataclasses (ADR 0004).

Este archivo y `balance.json` deben calzar siempre; ninguno manda. Si difieren, el juego
no abre y `poe balance-chequear` nombra el campo. Para igualarlos:

- `poe balance-exportar` escribe `balance.json` desde este archivo.
- `poe balance-importar` reescribe el bloque de datos del final desde `balance.json`.
  Las clases, con sus tipos y docstrings, se escriben a mano y la importación no las toca.

Para agregar un campo, escríbelo en su clase y su valor en el bloque de datos, y después
exporta. Al revés no funciona: con un campo sin valor, este archivo no se puede importar.
"""

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class PlayerSpec:
    """El jugador."""

    speed: float
    """Velocidad máxima, en unidades del plano por segundo."""

    radius: float
    """Radio del círculo de choque, en unidades del plano."""

    charge: float
    """Su carga eléctrica, de signo contrario a la de los enemigos: los atrae. Es una
    carga fija, como de masa infinita: ninguna fuerza lo mueve (ADR 0021)."""


@dataclass(frozen=True)
class RingsSpec:
    """Los anillos de protección del jugador (spec de la 0.3.0, "Fuera del ataque")."""

    spacing: float
    """`Δ`: cuánto agranda cada anillo al jugador. El `i`-ésimo queda a `r₀ + i·Δ`."""

    invulnerability: float
    """Cuántos segundos nada te toca después de perder un anillo."""


@dataclass(frozen=True)
class BurstSpec:
    """El anillo que revienta: al romperse, crece, borra las balas enemigas que cruza y
    se lleva por delante a los enemigos."""

    radius: float
    """Hasta dónde crece, con una tarjeta."""

    growth: float
    """Cuánto más crece con cada tarjeta repetida, como fracción de `radius`."""

    speed: float
    """A qué velocidad crece, en unidades / s."""

    mass: float
    """Hasta esta masa, se lleva al enemigo entero. A uno de masa `m` mayor lo corre solo
    `mass/m` de lo que avanza: el jefe apenas se mueve."""


@dataclass(frozen=True)
class ChargesSpec:
    """La ley de cargas entre cuerpos, una sola para todos (ADR 0021).

    Entre dos enemigos, a distancia `r`, la fuerza sobre cada uno es Coulomb más un
    núcleo duro, en la dirección que los une:

    - Coulomb: `k·qᵢ·qⱼ·[r / (r² + ε²)^{3/2} − rc / (rc² + ε²)^{3/2}]` si `r < rc`.
    - Núcleo: `K·((d₀ / r)ⁿ − 1)` si `r < d₀`, con `d₀ = core_reach · (rᵢ + rⱼ)`.

    Entre el jugador y un enemigo, solo Coulomb, sin corte y con su propio suavizado.
    """

    k: float
    """La constante de Coulomb, en unidades³ / s² por carga²."""

    cutoff: float
    """Distancia entre centros desde la que Coulomb entre enemigos vale 0. Es también el
    tamaño de celda de la grilla que busca vecinos."""

    softening: float
    """`ε`: suaviza Coulomb entre enemigos cerca de `r = 0`, en unidades del plano."""

    player_softening: float
    """`ε` de la atracción del jugador: cerca del centro actúa como un resorte."""

    core_strength: float
    """`K`: la fuerza del núcleo duro."""

    core_reach: float
    """Dónde empieza el núcleo, como múltiplo de la suma de los radios envolventes."""

    core_exponent: float
    """`n`: qué tan empinado sube el núcleo al acercarse."""


@dataclass(frozen=True, kw_only=True)
class SeekSpec:
    """Patrón: una aceleración de largo constante hacia el jugador, como una gravedad que
    apunta hacia él."""

    kind: Literal["seek"] = "seek"

    strength: float
    """Largo de la aceleración, en unidades / s². Con roce `γ`, la rapidez terminal es
    `strength / γ`."""


@dataclass(frozen=True, kw_only=True)
class CoulombSpec:
    """Patrón: el enemigo siente la ley de `charges`, de los otros enemigos y del
    jugador. No tiene números propios."""

    kind: Literal["coulomb"] = "coulomb"


@dataclass(frozen=True, kw_only=True)
class OrbitSpec:
    """Patrón: un resorte que lo lleva a distancia `radius` del jugador, y un empuje que
    lo hace girar a su alrededor. En polares desde el jugador:

    `a = −stiffness·(r − R)·r̂ + tangential·θ̂`.
    """

    kind: Literal["orbit"] = "orbit"

    radius: float
    """`R`: la distancia al jugador a la que tira el resorte, en unidades del plano."""

    stiffness: float
    """La rigidez del resorte, en 1/s². Con roce `γ`, oscila amortiguado si
    `γ² < 4·stiffness`."""

    tangential: float
    """El empuje tangencial, en unidades / s², antihorario si es positivo. Con 0, solo
    mantiene la distancia."""

    follow: bool
    """Si el roce se mide desde el jugador y no desde el suelo. Suma `friction·u`, con
    `u` la velocidad del jugador: el roce total queda `−friction·(v − u)`, y en el marco
    del jugador es la misma órbita que con él quieto. Sin esto, el resorte radial no
    arrastra a los que van a los costados y el anillo queda detrás de quien corre."""


type PatternSpec = SeekSpec | CoulombSpec | OrbitSpec
"""Un patrón de movimiento. En el JSON, su campo `kind` dice cuál es."""


@dataclass(frozen=True, kw_only=True)
class ChargeSpec:
    """Acción: la embestida. Te mira siempre con una punta, salvo al embestir. Si te ve
    con la recta libre, avisa retrocediendo como un resorte, se suelta hacia donde estás,
    embiste en línea recta sin corregir el rumbo y se recupera (`world/actions.py`)."""

    kind: Literal["charge"] = "charge"

    watch_distance: float
    """Solo avisa si el jugador está a esta distancia o menos. Tiene que caber en la
    vista, para que nadie embista desde fuera de la pantalla."""

    telegraph: float
    """Cuánto dura el aviso, en segundos. Te sigue mirando, y la dirección se elige al
    terminarlo."""

    recoil: float
    """Cuánto retrocede durante el aviso, alejándose de ti, en unidades del plano."""

    speed: float
    """La rapidez de la embestida, en unidades del plano por segundo. Pasa el tope
    `EnemySpec.speed`."""

    duration: float
    """Cuánto dura la embestida, en segundos."""

    cooldown: float
    """Cuánto se recupera después, en segundos, antes de volver a observar."""

    turn_rate: float
    """Lo más rápido que gira para mirarte, en rad/s. Como `spin`, cumple
    `turn_rate · STEP ≤ 0,1` (ADR 0027)."""

    lead_chance: float
    """La probabilidad de que una embestida salga desviada, de 0 a 1."""

    lead_angle: float
    """Cuánto se desvía, en radianes, hacia el lado con menos enemigos cerca de ti:
    adivina hacia dónde vas a escapar."""


@dataclass(frozen=True, kw_only=True)
class VolleySpec:
    """Acción: la ráfaga. Si te ve a distancia, avisa congelando su giro, y dispara
    `shots` salvas, una bala por vértice, mientras gira. Cada punta deja un brazo de la
    espiral de Arquímedes `r = (v/ω)·θ`. Después se recupera (`world/actions.py`)."""

    kind: Literal["volley"] = "volley"

    min_distance: float
    """No dispara con el jugador más cerca que esto: una bala que nace encima no se
    puede esquivar."""

    max_distance: float
    """Solo dispara con el jugador a esta distancia o menos. Tiene que caber en la
    vista, para que nadie dispare desde fuera de la pantalla."""

    telegraph: float
    """Cuánto dura el aviso, en segundos. Mientras avisa no gira: sus puntas muestran
    hacia dónde van a salir las balas."""

    shots: int
    """Cuántas salvas dispara en una ráfaga."""

    interval: float
    """Los segundos entre una salva y la siguiente."""

    cooldown: float
    """Cuánto se recupera después de la ráfaga, en segundos, antes de volver a mirar."""


@dataclass(frozen=True, kw_only=True)
class SpiralSpec:
    """Acción: la espiral del círculo. Cruza el centro de la masa crítica a
    `cross_speed`, atrayendo; da media vuelta alrededor del jugador a `carry_speed` y a
    `carry_radius`, llevándose a los que atrapó, y los suelta; y después te persigue en
    la espiral logarítmica `ṙ = −λr`, `θ̇ = ω`, mirando solo dónde estás, no cómo te
    mueves (`world/actions.py`, decisiones 53, 54 y 57)."""

    kind: Literal["spiral"] = "spiral"

    angular_speed: float
    """`ω`, en rad/s, antihorario si es positiva. No puede ser 0: caería recto."""

    decay: float
    """`λ`, en 1/s: el radio se multiplica por `e^(−λ)` cada segundo. Tiene que ser
    mayor que 0, o nunca se acercaría."""

    cross_speed: float
    """Su rapidez al cruzar la masa crítica, en unidades del plano por segundo. Más que
    la del jugador, para que alcance al grupo aunque el jugador se mueva."""

    carry_speed: float
    """Su rapidez en la media vuelta en que se lleva a los que atrapó al otro lado del
    jugador (decisión 57). Menos que la de ellos, para que alcancen a seguirlo."""

    carry_radius: float
    """A qué distancia del jugador da la media vuelta. Tiene que dejar a la bola de
    atrapados lejos de él."""


@dataclass(frozen=True, kw_only=True)
class RegenerateSpec:
    """Acción: el médico. Herido, recupera la línea que le falta de índice menor cada
    `interval`, y un golpe reinicia la cuenta (`world/actions.py`, decisiones 65 a 67
    de la spec de la 0.2.0)."""

    kind: Literal["regenerate"] = "regenerate"

    interval: float
    """Su cooldown, en segundos: cuánto espera desde el último golpe o la última línea
    recuperada."""

    stray: str
    """El tipo de la línea que suelta al donar, una clave de `enemies`: un segmento con
    `deliver`."""


@dataclass(frozen=True, kw_only=True)
class DeliverSpec:
    """Acción: la línea suelta va a su paciente, el herido al que la donó el médico. Si
    el paciente muere, frena por su roce y queda flotando (decisión 68 de la spec de la
    0.2.0)."""

    kind: Literal["deliver"] = "deliver"

    speed: float
    """Su rapidez hacia el paciente, en unidades del plano por segundo."""


@dataclass(frozen=True, kw_only=True)
class StarPolygonShape:
    """La figura de un enemigo: el polígono estrellado `{n/s}` (`world/figures.py`).

    Tiene `vertices` vértices en un círculo, y cada `s` de `steps` une el vértice `k`
    con el `k + s`. El hexágono es `{6/1}`, y la estrella, `{5/1}` más `{5/2}`: sus
    lados y sus diagonales."""

    kind: Literal["star_polygon"] = "star_polygon"

    vertices: int
    """Los vértices `n`, repartidos en el círculo del radio del enemigo."""

    steps: tuple[int, ...]
    """Los saltos `s`, cada uno con `1 ≤ s < n/2`. Con `(1,)`, es un polígono regular."""

    @property
    def line_count(self) -> int:
        """Las líneas de la figura entera: `n` por cada salto."""
        return self.vertices * len(self.steps)


@dataclass(frozen=True, kw_only=True)
class CircleShape:
    """La figura del círculo: una sola línea curva, el círculo del radio del enemigo.
    Choca como círculo, no por segmentos (spec de la 0.2.0, "El círculo")."""

    kind: Literal["circle"] = "circle"

    @property
    def line_count(self) -> int:
        """Una sola línea: muere de un golpe."""
        return 1


@dataclass(frozen=True, kw_only=True)
class SegmentShape:
    """La figura de la línea suelta que dona el regenerador: un solo segmento, el
    diámetro de largo `2·radius` sobre el eje x de su marco (decisión 68 de la spec de
    la 0.2.0)."""

    kind: Literal["segment"] = "segment"

    @property
    def line_count(self) -> int:
        """Una sola línea: muere de un golpe."""
        return 1


@dataclass(frozen=True, kw_only=True)
class LayerSpec:
    """Una capa del jefe: un polígono regular con el centro de los demás."""

    sides: int
    """Cuántos lados tiene. Cada uno es una línea."""

    scale: float
    """Su radio, como fracción del radio del enemigo. La primera capa mide 1."""

    holds: float
    """Con qué fracción de sus líneas ya no se sostiene: al llegar ahí, se quiebra
    entera. Con 0, hay que quitárselas todas."""

    brood: str
    """El enemigo que sale al quebrarse, una clave de `enemies`, o `""` si ninguno."""

    count: int
    """Cuántos salen."""


@dataclass(frozen=True, kw_only=True)
class NestedShape:
    """La figura del jefe: polígonos regulares, uno dentro de otro (ADR 0036)."""

    kind: Literal["nested"] = "nested"

    layers: tuple[LayerSpec, ...]
    """Las capas, de afuera hacia adentro."""

    @property
    def line_count(self) -> int:
        """Las líneas de la figura entera: los lados de todas sus capas."""
        return sum(layer.sides for layer in self.layers)


type Shape = StarPolygonShape | CircleShape | SegmentShape | NestedShape
"""La figura de un enemigo. En el JSON, su campo `kind` dice cuál es."""


@dataclass(frozen=True, kw_only=True)
class BarragePhase:
    """Cómo dispara el jefe con cierta cantidad de capas quebradas. Usa los mismos
    operadores que tus armas: reparto, giro, reflejo y ritmo."""

    arms: int
    """Cuántas balas salen a la vez, repartidas en la vuelta: `Cₙ`."""

    turn: float
    """Cuánto gira el reparto entre un golpe y el siguiente, en radianes."""

    mirror: bool
    """Si cada golpe dispara también el reflejo: el mismo reparto, girado al revés."""

    hits: int
    """Los golpes por compás, repartidos lo más parejo posible: `E(hits, 16)`."""

    bars: float
    """Cuántos compases dura la ronda."""

    rest: float
    """Cuántos compases calla antes de la siguiente. La cadencia del peligro lo acorta."""


@dataclass(frozen=True, kw_only=True)
class BarrageSpec:
    """Acción: el ataque del jefe, por rondas y al ritmo de la música (ADR 0036)."""

    kind: Literal["barrage"] = "barrage"

    speed: float
    """La rapidez de sus balas. Más lentas que las de una ráfaga: son muchas."""

    warning: float
    """Cuántos compases avisa antes de cada ronda. Mientras avisa, deja de girar."""

    max_distance: float
    """Solo empieza una ronda con el jugador a esta distancia o menos: nadie dispara
    desde fuera de la vista."""

    clearance: float
    """Ninguna bala nace a menos de esto del jugador: no se podría esquivar."""

    phases: tuple[BarragePhase, ...]
    """Una por cada capa quebrada, desde ninguna. Con más capas quebradas que fases,
    sigue en la última."""


type ActionSpec = (
    ChargeSpec | VolleySpec | SpiralSpec | RegenerateSpec | DeliverSpec | BarrageSpec
)
"""Una acción: lo que el enemigo hace y no es una fuerza (ADR 0021). En el JSON, su
campo `kind` dice cuál es."""


@dataclass(frozen=True)
class EnemySpec:
    """Un tipo de enemigo: una figura hecha de líneas, que se mueve por sus patrones
    (ADR 0020 y 0021)."""

    shape: Shape
    """Su figura. Aparece con todas sus líneas: cada bala quita la que golpea y, sin
    líneas, muere."""

    radius: float
    """Radio de la figura, en unidades del plano: el del círculo que pasa por sus
    vértices. Es también su círculo envolvente."""

    speed: float
    """Velocidad máxima, en unidades del plano por segundo."""

    friction: float
    """Roce `γ`, en 1/s: resta `γ·v` a la aceleración. Sin roce, se desliza para
    siempre."""

    spin: float
    """Su velocidad angular al aparecer, `ω` en rad/s, antihoraria si es positiva. Con
    0 no gira. No es un patrón: los patrones son aceleraciones lineales (ADR 0027)."""

    anchored: bool
    """Si está anclado, como la estrella: nada lo mueve, ni sus patrones, ni las
    fuerzas, ni la red de seguridad. Tampoco gira, aunque tenga `spin`. Los demás lo
    sienten igual por Coulomb y por el núcleo duro."""

    phantom: bool
    """Si los enemigos lo atraviesan, como la gran estrella roja: no entra al paso del
    enjambre, ni a sus fuerzas ni a la red de seguridad, y el arma no le apunta. Las
    balas del jugador sí le quitan líneas, y sus líneas matan al jugador. Se dibuja con
    el acento: lo rojo no choca con los enemigos."""

    solitary: bool
    """Si aparece siempre solo: el director lo compra como `single`, aunque la sección
    sortee otra formación."""

    charge_per_line: float
    """Carga de cada línea. Su carga es esto por las líneas que le quedan."""

    mass_per_line: float
    """Masa de cada línea. Su masa es esto por las líneas que le quedan (ADR 0027). Vale
    1 en todos menos el círculo. Al círculo hoy no le cambia nada, porque su espiral
    impone su velocidad y no siente fuerzas; el campo queda porque lo decide el ADR
    0027."""

    patterns: tuple[PatternSpec, ...]
    """Su conducta: los patrones de movimiento, cuyas aceleraciones se suman."""

    threat: float
    """Su amenaza: lo que le cuesta al director comprarlo (ADR 0025)."""

    actions: tuple[ActionSpec, ...]
    """Sus acciones, como la embestida. Mientras una está activa, puede apagar sus
    patrones."""

    split_into: str
    """El tipo de enemigo en que se parte al morir, o `""`. Un polígono regular de `n`
    lados suelta `n − 2`, en los centroides de su triangulación (decisión 71 de la spec
    de la 0.2.0)."""


@dataclass(frozen=True)
class SpawningSpec:
    """Cómo aparecen los enemigos."""

    distance: float
    """Distancia al jugador a la que aparecen, en unidades del plano. Tiene que quedar
    fuera de la vista: más que la esquina de la pantalla, más el radio del enemigo."""

    max_per_step: int
    """Cuántos enemigos salen de la cola, como mucho, en un paso. Reparte una oleada
    grande en varios pasos, fuera de la vista."""

    formation_gap: float
    """El espacio libre entre dos vecinos de una formación, más allá del alcance del
    núcleo duro (`charges.core_reach`). En unidades del plano."""

    formation_size: tuple[int, int]
    """El menor y el mayor tamaño de una formación que no es `single`."""


@dataclass(frozen=True)
class DeckEntry:
    """Un tipo de enemigo en el mazo de una sección."""

    enemy: str
    """El nombre del tipo, una clave de `enemies`."""

    weight: float
    """Su peso al sortear: con pesos 1 y 3, el segundo sale tres veces más."""


@dataclass(frozen=True)
class SectionSpec:
    """Una sección del tema: intro, subida, drop o respiro (ADR 0025)."""

    name: str
    """Su nombre, para el registro de la demo."""

    kind: Literal["build", "wave", "endless"]
    """`build` compra de a poco a lo largo de sus compases. `wave` es la oleada de un
    drop: compra todo su `burst` al empezar, y el tema no sigue hasta que se limpia. Una
    `wave` no tiene tasa, y su mazo no tiene anclados. `endless` es el modo infinito, la
    última sección: su tasa crece como `budget_start · 2^(x/T)` (`EndlessSpec`), y no
    usa `budget_end`, `burst` ni `bars`."""

    bars: float
    """Su largo, en compases. La última sección sigue después de ellos. En una `wave`
    es el largo mínimo: dura al menos esto y, además, hasta que se limpia."""

    budget_start: float
    """El presupuesto al empezar, en amenaza por compás."""

    budget_end: float
    """El presupuesto al terminar, en amenaza por compás. Entre los dos, la tasa cambia
    de forma lineal, y lo que gana la sección es su integral."""

    burst: float
    """La ráfaga: amenaza que la sección compra entera en su primer paso, aparte de la
    tasa. Es lo que llueve justo después del golpe de un drop. En una `wave`, es la
    oleada entera."""

    layers: tuple[int, int]
    """La capa mínima y la máxima de la música en esta sección, de 0 a 3 (ADR 0026).
    Dentro de ese rango, la intensidad elige."""

    deck: tuple[DeckEntry, ...]
    """Los tipos que puede comprar, con sus pesos. Sin mazo, no compra."""

    formations: tuple[str, ...]
    """Las formaciones que puede usar: `single`, `ring`, `line` o `cluster`
    (`world/spawning.py`). Con mazo, al menos una."""


@dataclass(frozen=True)
class EndlessSpec:
    """Cómo crece el modo infinito (ADR 0037).

    La tasa del presupuesto se duplica cada `doubling` compases. Con el tope de cuerpos
    lleno, lo que no se gasta sube el nivel `ℓ`, y con él, el peligro, sin parar."""

    doubling: float
    """`T`: cada cuántos compases se duplica el presupuesto."""

    step: float
    """Cuánto sube el peligro con cada nivel. La cadencia y los lados suman `step`; la
    rapidez recorre la mitad de lo que le falta para su tope cada `1/step` niveles."""

    speed_cap: float
    """El multiplicador de rapidez al que se acerca sin llegar nunca."""


@dataclass(frozen=True)
class OvertimeSpec:
    """El apuro de una oleada que no se limpia: el peligro sube con la misma escala del
    infinito, hasta que la limpias o te alcanza (ADR 0041)."""

    patience: float
    """Cuántos compases tiene una oleada antes de apurarse."""

    rise: float
    """Después, cada cuántos compases sube un nivel."""


@dataclass(frozen=True)
class DirectorSpec:
    """El director: la forma del tema que sigue la partida (ADR 0025)."""

    bpm: float
    """El tempo, en pulsos por minuto. Un compás son 4 pulsos. La música lo lee de aquí."""

    max_alive: int
    """El tope de cuerpos del modo infinito: los vivos y los de la cola, cada uno por los
    cuerpos que puede llegar a ser. Es una regla del juego: deja siempre por dónde
    escapar (ADR 0040)."""

    sections: tuple[SectionSpec, ...]
    """Las secciones, en orden."""

    endless: EndlessSpec
    """Los números propios del modo infinito."""

    overtime: OvertimeSpec
    """Lo que pasa con una oleada que se alarga."""


@dataclass(frozen=True)
class MergeSpec:
    """La fusión: `count` enemigos `enemy` vivos a la vez se juntan en un `into`, que
    aparece encima del jugador tras un aviso al pulso de la música (`world/merge.py`)."""

    enemy: str
    """El tipo que se junta, una clave de `enemies`."""

    count: int
    """Cuántos vivos a la vez disparan la fusión."""

    into: str
    """El tipo en que se juntan, una clave de `enemies`. Aparece centrado en el jugador,
    y ninguna de sus líneas puede tocarlo."""

    beats: int
    """Los pulsos que titila el aviso. Aparece al empezar el pulso siguiente."""

    release: float
    """Se desvanece cuando el jugador queda a más de `release` radios de su centro."""

    fade_beats: float
    """Cuántos pulsos dura el desvanecerse. Mientras, ya no mata ni se golpea."""


@dataclass(frozen=True)
class CriticalMassSpec:
    """La masa crítica: con `count` enemigos o más, cargados hacia un lado del jugador,
    aparece un `enemy` que los reparte (`world/critical_mass.py`). No lo compra el
    director, y hay a lo más uno a la vez."""

    enemy: str
    """El tipo que aparece, una clave de `enemies`: el círculo."""

    count: int
    """Cuántos enemigos tiene que haber, sin contar anclados ni fantasmas."""

    imbalance: float
    """El mínimo de `R̄ = |Σ ûᵢ| / N`, entre 0 y 1: 0 si te rodean parejo, 1 si están
    todos del mismo lado."""

    cooldown_bars: float
    """Cuántos compases espera, después de que muere, antes de que pueda aparecer otro."""


# --- El arma, por momentos (ADR 0034) ---
#
# Donde los conceptos se excluyen hay un solo valor, y donde se suman, una lista. Cada
# concepto es una dataclass con su `kind`, y cada momento es una unión de ellas, como los
# patrones de los enemigos. Un concepto que todavía no se construye no está en su unión.


@dataclass(frozen=True)
class RankedAim:
    """Apunta al `k`-ésimo enemigo según `order`, con `fₖ` (ADR 0033)."""

    kind: Literal["ranked"]

    order: Literal["nearest", "farthest", "most_lines", "threat"]
    """La clave: la distancia, la distancia al revés, las líneas que le quedan o su
    `threat`, de mayor a menor (N8)."""


@dataclass(frozen=True)
class StepAim:
    """Cada disparo sale `angle` más allá que el anterior, sin mirar enemigos (N6)."""

    kind: Literal["step"]

    angle: float
    """`ψ`, en radianes: el ángulo áureo `π(3 − √5)` o una fracción `2π·p/q`."""


@dataclass(frozen=True)
class CentroidAim:
    """Apunta al centro de masa de los enemigos cercanos (N9)."""

    kind: Literal["centroid"]

    radius: float
    """`ρ`: cuentan los que tienen el centro a menos de esto del origen."""


type AimSpec = RankedAim | StepAim | CentroidAim
"""Hacia dónde apunta `û`."""


@dataclass(frozen=True)
class CooldownCadence:
    """Dispara cada `seconds` segundos."""

    kind: Literal["cooldown"]

    seconds: float
    """Segundos entre un disparo y el siguiente."""


@dataclass(frozen=True)
class RhythmCadence:
    """Dispara en los golpes de `E(hits, 16)` sobre las semicorcheas del compás del
    director (N12)."""

    kind: Literal["rhythm"]

    hits: int
    """`k`: cuántos golpes por compás, repartidos con el algoritmo de Euclides."""


@dataclass(frozen=True)
class MotionCadence:
    """El cooldown depende de tu rapidez: `seconds·(1 + rate·s/s_max)` (N11)."""

    kind: Literal["motion"]

    seconds: float
    """El cooldown con el jugador quieto, en segundos."""

    rate: float
    """`c`: con `c < 0`, disparas más rápido al moverte; con `c > 0`, quieto."""


type CadenceSpec = CooldownCadence | RhythmCadence | MotionCadence
"""Cuándo dispara."""


@dataclass(frozen=True)
class PlayerOrigin:
    """El disparo nace en el jugador."""

    kind: Literal["player"]


@dataclass(frozen=True)
class LastHitOrigin:
    """El disparo nace donde pegó el último disparo del arma, si fue hace menos de
    `window` segundos; si no, en el jugador (N13)."""

    kind: Literal["last_hit"]

    window: float
    """`T`, en segundos."""


type OriginSpec = PlayerOrigin | LastHitOrigin
"""Desde dónde nace el disparo."""


@dataclass(frozen=True)
class SingleSpread:
    """Un solo punto por disparo, hacia `û`."""

    kind: Literal["single"]


@dataclass(frozen=True)
class RotatedSpread:
    """`Cₙ`: `n` puntos rotados `2π/n`, el primero hacia `û` (N1)."""

    kind: Literal["rotated"]

    count: int
    """`n`."""


@dataclass(frozen=True)
class SectorsSpread:
    """`Cₙ` por sectores: la vuelta en `n` sectores, el primero centrado en `û` y
    corrido `π/n·(k − 1)` para `fₖ`. Cada sector dispara a su enemigo más cercano, y
    uno vacío no dispara (N2)."""

    kind: Literal["sectors"]

    count: int
    """`n`."""


@dataclass(frozen=True)
class FanSpread:
    """El abanico: `n` puntos en un arco de ancho `width` centrado en `û` (N3)."""

    kind: Literal["fan"]

    count: int
    """`n`."""

    width: float
    """`α`, el ancho del arco, en radianes."""


type SpreadSpec = SingleSpread | RotatedSpread | SectorsSpread | FanSpread
"""Cómo reparte el disparo sus puntos en la vuelta."""


@dataclass(frozen=True)
class MirrorCopy:
    """Una copia con la normal invertida: `y → −y` y `Ω → −Ω` (N5)."""

    kind: Literal["mirror"]


@dataclass(frozen=True)
class ParallelCopy:
    """La paralela: cada punto se duplica en `±distance` por la normal (N4)."""

    kind: Literal["parallel"]

    distance: float
    """`d`, en unidades del plano."""


type CopySpec = ParallelCopy | MirrorCopy
"""Una copia que se agrega a cada punto del disparo. Cada una duplica los puntos."""


@dataclass(frozen=True)
class BirthSpec:
    """Nace: cuántos puntos, cuándo y hacia dónde."""

    aim: AimSpec
    """Hacia dónde apunta."""

    cadence: CadenceSpec
    """Cuándo dispara."""

    origin: OriginSpec
    """Desde dónde nace."""

    spread: SpreadSpec
    """Cómo reparte sus puntos."""

    copies: tuple[CopySpec, ...]
    """Las copias, en orden canónico."""


@dataclass(frozen=True)
class AdvanceTerm:
    """Un avance polinomial, `a(t) = Σ cᵢ·tⁱ`, por su eje (V4, V5, V7 y V9)."""

    kind: Literal["advance"]

    axis: Literal["along", "normal"]
    """Por `û` (`along`) o por `n̂` (`normal`)."""

    coefficients: tuple[float, ...]
    """`c₀, c₁, …`: `c₁` es la rapidez en unidades del plano por segundo. Vacío: sin
    avance."""


@dataclass(frozen=True)
class HarmonicTerm:
    """Un armónico, `A·sin(k·t + φ)`, por su eje (V1, V2 y V8)."""

    kind: Literal["harmonic"]

    axis: Literal["along", "normal"]
    """Por `û` (`along`, el vaivén) o por `n̂` (`normal`, la onda)."""

    amplitude: float
    """`A`, en unidades del plano."""

    k: float
    """`k`, en radianes por segundo."""

    phase: float
    """`φ`, en radianes."""


@dataclass(frozen=True)
class SpinTerm:
    """El giro: la suma de los términos gira en `Ω·t` (V3). Los giros se suman."""

    kind: Literal["spin"]

    omega: float
    """`Ω`, en radianes por segundo, antihorario."""


@dataclass(frozen=True)
class DragTerm:
    """El roce: el tiempo del camino se frena, `s(t) = τ_f·(1 − e^{−t/τ_f})`, y con el
    avance de grado 1 la bala se queda a `v·τ_f` de donde nació (T4)."""

    kind: Literal["drag"]

    tau: float
    """`τ_f`, en segundos."""


@dataclass(frozen=True)
class PursuitTerm:
    """La persecución: el rumbo gira hacia su enemigo, a lo más `turn` radianes por
    segundo (V10). La rapidez la sigue dando el avance (decisión 4 de la spec del
    catálogo)."""

    kind: Literal["pursuit"]

    turn: float
    """`ω_max`, en radianes por segundo."""


@dataclass(frozen=True)
class ChargeTerm:
    """La carga: la bala siente la ley de cargas como un cuerpo de masa 1, y la parte
    normal de la fuerza tuerce su rumbo (V11). No acelera."""

    kind: Literal["charge"]

    charge: float
    """`q`. Con el signo contrario al de los enemigos, se tuerce hacia ellos."""


type PathTerm = (
    AdvanceTerm | HarmonicTerm | SpinTerm | DragTerm | PursuitTerm | ChargeTerm
)
"""Un término de la trayectoria. Los términos se suman."""


@dataclass(frozen=True)
class BirthAnchor:
    """La trayectoria parte de donde nació la bala."""

    kind: Literal["birth"]


@dataclass(frozen=True)
class FollowAnchor:
    """La trayectoria parte del jugador de ahora: tus disparos se mueven contigo (V6).
    Se llama `follow` para no repetir el `kind` del origen `player`."""

    kind: Literal["follow"]


@dataclass(frozen=True)
class EnemyAnchor:
    """La trayectoria parte del centro de un enemigo: la pone `orbit` en sus hijas, al
    pegar (P8). Una tarjeta ni la base pueden ponerla."""

    kind: Literal["enemy"]


type AnchorSpec = BirthAnchor | FollowAnchor | EnemyAnchor
"""Desde dónde se mide la trayectoria mientras la bala viaja."""


@dataclass(frozen=True)
class PierceHit:
    """Sigue igual después de pegar, hasta `count + 1` enemigos distintos (P1)."""

    kind: Literal["pierce"]

    count: int
    """A cuántos enemigos atraviesa."""


@dataclass(frozen=True)
class PushHit:
    """Empuja: el golpe le da al enemigo un impulso `J = μ·v·û` en el punto del golpe
    (P7). Actúa en cada golpe, antes que las demás reacciones."""

    kind: Literal["push"]

    strength: float
    """`μ`."""


@dataclass(frozen=True)
class BounceHit:
    """Rebota: renace reflejada en la línea que golpeó, `û' = û − 2(û·n̂)·n̂` (P4)."""

    kind: Literal["bounce"]

    count: int
    """Cuántas veces rebota."""


@dataclass(frozen=True)
class RefractHit:
    """Se refracta: cruza la línea y renace torcida por Snell, `sin θ₂ = sin θ₁ / η`.
    Si no puede refractarse, se refleja (P6)."""

    kind: Literal["refract"]

    count: int
    """Cuántas veces se refracta."""

    eta: float
    """`η`: con `η > 1` se tuerce hacia la normal, y con `η < 1` se abre."""


@dataclass(frozen=True)
class ChainHit:
    """Salta: renace hacia el enemigo más cercano al golpe que no golpeó, si está a
    menos de `radius` (P5). Sin vecino, se pasa a la reacción siguiente."""

    kind: Literal["chain"]

    count: int
    """Cuántas veces salta."""

    radius: float
    """`ρ`, en unidades del plano."""


@dataclass(frozen=True)
class OrbitHit:
    """Orbita: renace girando en torno al enemigo a `1,2·radio` de su centro, y le quita
    una línea por vuelta hasta que muere o se cumplen `seconds` (P8)."""

    kind: Literal["orbit"]

    count: int
    """Cuántas veces puede quedarse orbitando."""

    omega: float
    """`Ω`, la velocidad angular de la órbita, en radianes por segundo."""

    seconds: float
    """Cuánto dura la órbita."""


@dataclass(frozen=True)
class SplitHit:
    """Se divide: si la bala no siguió, suelta `count` hijas en `Cₘ` alrededor de su
    dirección, hasta `depth` divisiones en su linaje (P3)."""

    kind: Literal["split"]

    count: int
    """`m`, cuántas hijas."""

    depth: int
    """`d`, cuántas veces se divide un linaje. Se cuenta con las divisiones, no con la
    generación: una bala que rebotó todavía se divide."""


type HitSpec = (
    PushHit | PierceHit | BounceHit | RefractHit | ChainHit | OrbitHit | SplitHit
)
"""Una reacción al pegar, en el orden fijo del ADR 0034."""


@dataclass(frozen=True)
class VanishEnd:
    """Desaparece al terminar."""

    kind: Literal["vanish"]


@dataclass(frozen=True)
class BurstEnd:
    """Estalla: al terminar, suelta `count` puntos en `Cₘ` desde donde está (T2). Sus
    hijas terminan con `vanish`."""

    kind: Literal["burst"]

    count: int
    """`m`."""


@dataclass(frozen=True)
class ReturnEnd:
    """Vuelve: al terminar, renace derecho hacia donde vas a estar, a la rapidez media
    de su viaje, y desaparece al tocarte (T3)."""

    kind: Literal["return"]


@dataclass(frozen=True)
class WrapEnd:
    """Reaparece: al terminar, renace en el punto opuesto del círculo de su alcance,
    `2·centro − p`, con el mismo `û`, y lo cruza entero otra vez (T5)."""

    kind: Literal["wrap"]

    count: int
    """`w`, cuántas veces reaparece."""


type EndSpec = VanishEnd | BurstEnd | ReturnEnd | WrapEnd
"""Qué pasa cuando la bala llega a su alcance o a su duración."""


@dataclass(frozen=True)
class TrailSpec:
    """El rastro: cada `gap` segundos, la bala deja un punto quieto (T6)."""

    gap: float
    """Segundos entre un punto y el siguiente. Con 0, no hay rastro."""

    lifetime: float
    """Cuánto dura cada punto del rastro, en segundos."""


@dataclass(frozen=True)
class PayloadSpec:
    """Lo que viaja: el punto que dispara el arma (ADR 0029 y 0033)."""

    size: float
    """El radio del punto al nacer, en unidades del plano. Con 0, es un punto."""

    growth: float
    """Cuánto crece su radio por segundo (V12)."""

    lines: int
    """Cuántas líneas quita un golpe (P2)."""


@dataclass(frozen=True)
class WeaponSpec:
    """Un arma: una función del punto, escrita por momentos (ADR 0033 y 0034).

    En modo fórmula, la posición es una función pura de este `spec` y del tiempo
    (`world/terms.py`). Mejorar el arma es reemplazar su `spec`.
    """

    title: str
    """Su nombre, como se muestra al jugador."""

    birth: BirthSpec
    """Nace."""

    path: tuple[PathTerm, ...]
    """Viaja: los términos de la trayectoria, sumados, en orden canónico."""

    anchor: AnchorSpec
    """Desde dónde se mide la trayectoria."""

    hit: tuple[HitSpec, ...]
    """Pega: las reacciones, en el orden fijo del ADR 0034."""

    end: EndSpec
    """Termina."""

    trail: TrailSpec
    """El rastro."""

    payload: PayloadSpec
    """Lo que viaja."""

    reach: float
    """El alcance: la bala termina a esta distancia de donde nació, en unidades del
    plano."""

    lifetime: float
    """La duración, en segundos: la bala termina con lo primero que pase, el alcance o
    la duración. Con 0, no tiene."""

    tau: float
    """`τ`, en segundos: la constante de `d/dt` y `∫dt`, que deja las unidades en largo."""


@dataclass(frozen=True)
class EnemyBulletSpec:
    """Las balas enemigas: puntos que van en línea recta, `p(t) = p₀ + v·t`. Atraviesan
    a los enemigos sin tocarlos, matan al jugador y se borran al pasar
    `spawning.distance` de él (`world/enemy_bullets.py`)."""

    speed: float
    """Su rapidez, en unidades del plano por segundo. Más que la del jugador: no se las
    deja atrás corriendo, hay que esquivarlas."""

    radius: float
    """Su radio, en unidades del plano. Tocan al jugador a `player.radius + radius` de
    su centro, y se dibujan de este tamaño."""


@dataclass(frozen=True)
class RegrowSpec:
    """Las líneas que vuelven: nunca aparecen de golpe (decisión 66 de la spec de la
    0.2.0)."""

    fade: float
    """Cuánto dura el fundido de una línea que vuelve, en segundos, desde el color del
    fondo hasta el del trazo."""


@dataclass(frozen=True)
class ExperienceSpec:
    """La experiencia: el punto que deja cada enemigo al morir y lo que cuesta cada nivel
    (spec de la 0.3.0, decisiones 3 y 13).

    El punto es un cuerpo del plano sin choque, de masa 1. Siente la carga del jugador
    con la ley de cargas (ADR 0021), y no a los enemigos."""

    charge: float
    """La carga de cada punto, del signo de la de los enemigos: la del jugador lo atrae."""

    friction: float
    """`γ`: el roce del punto, en 1/s. Sin roce, un punto que pasa de largo orbitaría al
    jugador sin llegar nunca."""

    base: float
    """`a` en `a·nᵇ`: la experiencia que pide subir del nivel 1. Tiene que ser mayor que
    0."""

    exponent: float
    """`b` en `a·nᵇ`: cuánto más cuesta cada nivel que el anterior."""


@dataclass(frozen=True)
class KnobChange:
    """Una perilla: cambia un número del arma (ADR 0029, M1, y ADR 0034)."""

    kind: Literal["knob"]

    field: str
    """La ruta del número: el momento, el `kind` y el campo, como
    `"path.advance.coefficients"` o `"birth.cadence.seconds"`, o un campo directo, como
    `"reach"`. En una lista, cambia todos los elementos de ese `kind`; sobre una lista de
    números, cada uno."""

    op: Literal["add", "mul", "set"]
    """Si el valor se suma, multiplica o pone. Un campo entero queda entero, redondeado.
    Una perilla `set` se elige una vez por campo."""

    values: tuple[float, ...]
    """Los valores posibles. La mano elige uno con la `Random` del mundo."""


type AddElement = PathTerm | CopySpec | HitSpec
"""Lo que una tarjeta `add` suma a una lista: a `path`, a `birth.copies` o a `hit`."""


@dataclass(frozen=True)
class AddChange:
    """Suma elementos a las listas del arma (ADR 0034)."""

    kind: Literal["add"]

    elements: tuple[AddElement, ...]
    """La plantilla: lo que suma, cada uno a su lista. El rizo (V8) suma tres."""

    field: str
    """El número de los elementos que reemplaza el valor por semilla. `""`: ninguno."""

    values: tuple[float, ...]
    """Los valores posibles. Sin `field`, `[0]`."""

    lifetime: float
    """La duración que deja si el arma no tiene una. 0: no la toca."""


type SetValue = AimSpec | CadenceSpec | OriginSpec | SpreadSpec | AnchorSpec | EndSpec
"""Un valor único del arma. Su `kind` dice en qué campo va."""


@dataclass(frozen=True)
class SetChange:
    """Pone un valor único del arma (ADR 0034). Lo que se excluye se elige una vez por
    arma."""

    kind: Literal["set"]

    value: SetValue
    """La plantilla del valor."""

    field: str
    """El número del valor que reemplaza el valor por semilla. `""`: ninguno."""

    values: tuple[float, ...]
    """Los valores posibles. Sin `field`, `[0]`."""

    lifetime: float
    """La duración que deja si el arma no tiene una. 0: no la toca."""


@dataclass(frozen=True)
class OperatorChange:
    """`d/dt` o `∫dt` sobre los avances del arma (ADR 0029, M3)."""

    kind: Literal["operator"]

    operator: Literal["derive", "integrate"]
    """Cuál."""

    lifetime: float
    """La duración que deja si el arma no tiene una. 0: no la toca."""


@dataclass(frozen=True)
class NewWeaponChange:
    """Un arma nueva: suma la `fₖ` que sigue, igual a la función base (ADR 0033)."""

    kind: Literal["weapon"]


@dataclass(frozen=True)
class PlayerChange:
    """Una mejora fuera del ataque: cambia al jugador, sus anillos o sus usos de reroll y
    banish."""

    kind: Literal["player"]

    field: Literal["speed", "radius", "charge", "rerolls", "banishes", "rings", "burst"]
    """Lo que cambia: un campo de `PlayerSpec`, los usos que quedan, los anillos que
    llevas o cuántas veces tomaste el reventón."""

    op: Literal["add", "mul"]
    """Si el valor se suma o multiplica. Los usos quedan enteros, redondeados."""

    values: tuple[float, ...]
    """Los valores posibles. La mano elige uno con la `Random` del mundo."""


type CardChange = (
    KnobChange | AddChange | SetChange | OperatorChange | NewWeaponChange | PlayerChange
)
"""Lo que cambia una tarjeta, elegido por su `kind`."""


@dataclass(frozen=True)
class NoPrice:
    """No cobra nada."""

    kind: Literal["none"]


@dataclass(frozen=True)
class BudgetPrice:
    """Trae más enemigos: multiplica el presupuesto de las secciones que quedan."""

    kind: Literal["budget"]

    factor: float
    """Por cuánto. Dos precios de estos se multiplican."""


@dataclass(frozen=True)
class EnemyPrice:
    """Cambia a todos los enemigos, también a los vivos, por el resto de la partida.
    Menos que 1 los frena: es un regalo, no un cobro."""

    kind: Literal["enemy"]

    speed: float
    """Multiplica la rapidez de los que persiguen."""

    cadence: float
    """Multiplica la cadencia de sus ataques."""

    sides: float
    """Carga el mazo hacia los de más lados, como `Danger.sides`."""


@dataclass(frozen=True)
class TimedPrice:
    """Como `EnemyPrice`, pero dura unos compases."""

    kind: Literal["timed"]

    bars: float
    """Cuántos compases dura, desde que tomas la tarjeta."""

    speed: float
    cadence: float
    sides: float


type PriceSpec = NoPrice | BudgetPrice | EnemyPrice | TimedPrice
"""Lo que cobra una tarjeta (ADR 0029, M8), elegido por su `kind`."""


@dataclass(frozen=True)
class CardSpec:
    """Una tarjeta de la mano (spec de la 0.3.0, "La mano"). Solo entra a la mano si
    tiene efecto sobre lo que tienes."""

    title: str
    """El verbo del frente: la idea matemática, como "Acelerar el punto"."""

    symbol: str
    """El símbolo grande del frente, como `v × 1,25`."""

    family: Literal["knob", "term", "rule", "operator", "weapon", "player"]
    """El tipo que muestra el frente: perilla, suma, regla (una `set`), operador, arma
    nueva o jugador."""

    weapons: tuple[str, ...]
    """Las armas a las que sirve, de `"f1"` a `"f4"`. Vacío: a toda arma que tengas."""

    change: CardChange
    """Lo que cambia."""

    price: PriceSpec
    """Lo que cobra. Va en el reverso."""


@dataclass(frozen=True)
class LevelUpSpec:
    """Lo que pasa al subir de nivel (spec de la 0.3.0, "La mano")."""

    freeze_steps: int
    """Cuántos pasos más da el mundo después de llenar el nivel, antes de repartir. La
    escena los reparte en unos 0,4 s para que el juego frene."""

    hand_size: int
    """Cuántas tarjetas trae la mano."""

    max_weapons: int
    """Cuántas armas puedes tener a la vez."""

    rerolls: int
    """Cuántas veces puedes cambiar la mano entera, al empezar la partida."""

    banishes: int
    """Cuántas tarjetas puedes sacar de la partida, al empezar."""


@dataclass(frozen=True)
class Balance:
    """Todas las entidades del juego."""

    player: PlayerSpec
    """El jugador."""

    rings: RingsSpec
    """Los anillos de protección."""

    burst: BurstSpec
    """El anillo que revienta."""

    charges: ChargesSpec
    """La ley de cargas entre enemigos y con el jugador."""

    enemies: dict[str, EnemySpec]
    """Los tipos de enemigo, por nombre."""

    spawning: SpawningSpec
    """Cómo aparecen los enemigos."""

    director: DirectorSpec
    """La forma del tema: cuándo y qué se compra."""

    merge: MergeSpec
    """La fusión de las estrellas en la gran estrella roja."""

    critical_mass: CriticalMassSpec
    """Cuándo aparece el círculo que reparte al enjambre."""

    weapon: WeaponSpec
    """La función base, el punto: con ella parte `f₁`, y cada arma nueva (ADR 0033)."""

    enemy_bullet: EnemyBulletSpec
    """Las balas que disparan los enemigos."""

    regrow: RegrowSpec
    """Cómo vuelven las líneas."""

    experience: ExperienceSpec
    """La experiencia y los niveles."""

    level_up: LevelUpSpec
    """La mano al subir de nivel."""

    cards: dict[str, CardSpec]
    """Las tarjetas, por nombre."""


# >>> datos (lo genera poe balance-importar)
BALANCE = Balance(
    player=PlayerSpec(speed=240.0, radius=12.0, charge=-14.0),
    rings=RingsSpec(spacing=7.0, invulnerability=1.2),
    burst=BurstSpec(radius=190.0, growth=0.25, speed=420.0, mass=12.0),
    charges=ChargesSpec(
        k=171000.0,
        cutoff=150.0,
        softening=1.0,
        player_softening=24.0,
        core_strength=30000.0,
        core_reach=1.2,
        core_exponent=4.0,
    ),
    enemies={
        "hexagon": EnemySpec(
            shape=StarPolygonShape(kind="star_polygon", vertices=6, steps=(1,)),
            radius=24.0,
            speed=120.0,
            friction=2.0,
            spin=0.0,
            anchored=False,
            phantom=False,
            solitary=False,
            charge_per_line=1.0,
            mass_per_line=1.0,
            patterns=(
                SeekSpec(kind="seek", strength=240.0),
                CoulombSpec(kind="coulomb"),
            ),
            threat=1.0,
            actions=(),
            split_into="",
        ),
        "square": EnemySpec(
            shape=StarPolygonShape(kind="star_polygon", vertices=4, steps=(1,)),
            radius=20.0,
            speed=120.0,
            friction=2.0,
            spin=1.5,
            anchored=False,
            phantom=False,
            solitary=False,
            charge_per_line=1.0,
            mass_per_line=1.0,
            patterns=(
                SeekSpec(kind="seek", strength=240.0),
                CoulombSpec(kind="coulomb"),
            ),
            threat=1.0,
            actions=(),
            split_into="",
        ),
        "triangle": EnemySpec(
            shape=StarPolygonShape(kind="star_polygon", vertices=3, steps=(1,)),
            radius=14.0,
            speed=150.0,
            friction=3.0,
            spin=0.0,
            anchored=False,
            phantom=False,
            solitary=False,
            charge_per_line=1.0,
            mass_per_line=1.0,
            patterns=(
                OrbitSpec(
                    kind="orbit",
                    radius=280.0,
                    stiffness=4.0,
                    tangential=0.0,
                    follow=False,
                ),
                CoulombSpec(kind="coulomb"),
            ),
            threat=1.5,
            actions=(
                ChargeSpec(
                    kind="charge",
                    watch_distance=320.0,
                    telegraph=0.5,
                    recoil=14.0,
                    speed=720.0,
                    duration=0.8,
                    cooldown=2.0,
                    turn_rate=6.0,
                    lead_chance=0.1,
                    lead_angle=0.3,
                ),
            ),
            split_into="",
        ),
        "pentagon": EnemySpec(
            shape=StarPolygonShape(kind="star_polygon", vertices=5, steps=(1,)),
            radius=22.0,
            speed=100.0,
            friction=2.0,
            spin=1.0,
            anchored=False,
            phantom=False,
            solitary=False,
            charge_per_line=1.0,
            mass_per_line=1.0,
            patterns=(
                OrbitSpec(
                    kind="orbit",
                    radius=300.0,
                    stiffness=6.0,
                    tangential=0.0,
                    follow=False,
                ),
                CoulombSpec(kind="coulomb"),
            ),
            threat=2.0,
            actions=(
                VolleySpec(
                    kind="volley",
                    min_distance=120.0,
                    max_distance=320.0,
                    telegraph=0.6,
                    shots=4,
                    interval=0.15,
                    cooldown=2.5,
                ),
            ),
            split_into="",
        ),
        "octagon": EnemySpec(
            shape=StarPolygonShape(kind="star_polygon", vertices=8, steps=(1,)),
            radius=26.0,
            speed=300.0,
            friction=4.0,
            spin=0.0,
            anchored=False,
            phantom=False,
            solitary=False,
            charge_per_line=1.0,
            mass_per_line=1.0,
            patterns=(
                OrbitSpec(
                    kind="orbit",
                    radius=200.0,
                    stiffness=12.0,
                    tangential=240.0,
                    follow=True,
                ),
                CoulombSpec(kind="coulomb"),
            ),
            threat=1.5,
            actions=(),
            split_into="",
        ),
        "magnet": EnemySpec(
            shape=StarPolygonShape(kind="star_polygon", vertices=6, steps=(2,)),
            radius=26.0,
            speed=120.0,
            friction=2.0,
            spin=0.0,
            anchored=False,
            phantom=False,
            solitary=True,
            charge_per_line=-2.0,
            mass_per_line=1.0,
            patterns=(
                SeekSpec(kind="seek", strength=240.0),
                CoulombSpec(kind="coulomb"),
            ),
            threat=2.0,
            actions=(),
            split_into="",
        ),
        "regenerator": EnemySpec(
            shape=StarPolygonShape(kind="star_polygon", vertices=7, steps=(3,)),
            radius=24.0,
            speed=120.0,
            friction=2.0,
            spin=0.0,
            anchored=False,
            phantom=False,
            solitary=True,
            charge_per_line=3.0,
            mass_per_line=1.0,
            patterns=(
                OrbitSpec(
                    kind="orbit",
                    radius=300.0,
                    stiffness=6.0,
                    tangential=0.0,
                    follow=False,
                ),
                CoulombSpec(kind="coulomb"),
            ),
            threat=3.0,
            actions=(
                RegenerateSpec(kind="regenerate", interval=2.0, stray="stray_line"),
            ),
            split_into="",
        ),
        "stray_line": EnemySpec(
            shape=SegmentShape(kind="segment"),
            radius=12.0,
            speed=200.0,
            friction=3.0,
            spin=0.0,
            anchored=False,
            phantom=False,
            solitary=True,
            charge_per_line=0.2,
            mass_per_line=1.0,
            patterns=(CoulombSpec(kind="coulomb"),),
            threat=0.0,
            actions=(DeliverSpec(kind="deliver", speed=180.0),),
            split_into="",
        ),
        "star": EnemySpec(
            shape=StarPolygonShape(kind="star_polygon", vertices=5, steps=(1, 2)),
            radius=40.0,
            speed=0.0,
            friction=0.0,
            spin=0.0,
            anchored=True,
            phantom=False,
            solitary=True,
            charge_per_line=0.6,
            mass_per_line=1.0,
            patterns=(),
            threat=2.0,
            actions=(),
            split_into="",
        ),
        "red_star": EnemySpec(
            shape=StarPolygonShape(kind="star_polygon", vertices=5, steps=(2,)),
            radius=150.0,
            speed=0.0,
            friction=0.0,
            spin=0.0,
            anchored=True,
            phantom=True,
            solitary=True,
            charge_per_line=0.0,
            mass_per_line=1.0,
            patterns=(),
            threat=0.0,
            actions=(),
            split_into="",
        ),
        "circle": EnemySpec(
            shape=CircleShape(kind="circle"),
            radius=8.0,
            speed=0.0,
            friction=0.0,
            spin=0.0,
            anchored=False,
            phantom=False,
            solitary=False,
            charge_per_line=60.0,
            mass_per_line=600.0,
            patterns=(),
            threat=0.0,
            actions=(
                SpiralSpec(
                    kind="spiral",
                    angular_speed=1.2,
                    decay=0.3,
                    cross_speed=360.0,
                    carry_speed=100.0,
                    carry_radius=250.0,
                ),
            ),
            split_into="",
        ),
        "divider": EnemySpec(
            shape=StarPolygonShape(kind="star_polygon", vertices=7, steps=(1,)),
            radius=36.0,
            speed=120.0,
            friction=2.0,
            spin=0.0,
            anchored=False,
            phantom=False,
            solitary=False,
            charge_per_line=1.0,
            mass_per_line=1.0,
            patterns=(
                SeekSpec(kind="seek", strength=240.0),
                CoulombSpec(kind="coulomb"),
            ),
            threat=2.5,
            actions=(),
            split_into="shard",
        ),
        "shard": EnemySpec(
            shape=StarPolygonShape(kind="star_polygon", vertices=3, steps=(1,)),
            radius=7.0,
            speed=150.0,
            friction=3.0,
            spin=0.0,
            anchored=False,
            phantom=False,
            solitary=False,
            charge_per_line=1.0,
            mass_per_line=1.0,
            patterns=(
                OrbitSpec(
                    kind="orbit",
                    radius=280.0,
                    stiffness=4.0,
                    tangential=0.0,
                    follow=False,
                ),
                CoulombSpec(kind="coulomb"),
            ),
            threat=0.0,
            actions=(
                ChargeSpec(
                    kind="charge",
                    watch_distance=320.0,
                    telegraph=0.5,
                    recoil=14.0,
                    speed=720.0,
                    duration=0.8,
                    cooldown=2.0,
                    turn_rate=6.0,
                    lead_chance=0.1,
                    lead_angle=0.3,
                ),
            ),
            split_into="",
        ),
        "boss": EnemySpec(
            shape=NestedShape(
                kind="nested",
                layers=(
                    LayerSpec(
                        sides=128, scale=1.0, holds=0.4, brood="triangle", count=4
                    ),
                    LayerSpec(
                        sides=84, scale=0.77, holds=0.4, brood="hexagon", count=6
                    ),
                    LayerSpec(sides=52, scale=0.55, holds=0.4, brood="square", count=6),
                    LayerSpec(
                        sides=28, scale=0.35, holds=0.3, brood="triangle", count=5
                    ),
                    LayerSpec(sides=8, scale=0.16, holds=0.0, brood="", count=0),
                ),
            ),
            radius=180.0,
            speed=200.0,
            friction=2.0,
            spin=0.25,
            anchored=False,
            phantom=False,
            solitary=True,
            charge_per_line=0.1,
            mass_per_line=5.0,
            patterns=(
                OrbitSpec(
                    kind="orbit",
                    radius=300.0,
                    stiffness=5.0,
                    tangential=50.0,
                    follow=False,
                ),
            ),
            threat=400.0,
            actions=(
                BarrageSpec(
                    kind="barrage",
                    speed=230.0,
                    warning=0.5,
                    max_distance=620.0,
                    clearance=60.0,
                    phases=(
                        BarragePhase(
                            arms=17, turn=0.13, mirror=False, hits=6, bars=2.0, rest=0.5
                        ),
                        BarragePhase(
                            arms=20, turn=0.22, mirror=False, hits=7, bars=2.0, rest=0.5
                        ),
                        BarragePhase(
                            arms=13, turn=0.1, mirror=True, hits=6, bars=2.0, rest=0.5
                        ),
                        BarragePhase(
                            arms=22, turn=0.2, mirror=False, hits=8, bars=2.0, rest=0.5
                        ),
                        BarragePhase(
                            arms=17, turn=0.13, mirror=True, hits=8, bars=3.0, rest=0.5
                        ),
                    ),
                ),
            ),
            split_into="",
        ),
    },
    spawning=SpawningSpec(
        distance=800.0, max_per_step=4, formation_gap=20.0, formation_size=(3, 6)
    ),
    director=DirectorSpec(
        bpm=124.0,
        max_alive=150,
        sections=(
            SectionSpec(
                name="intro",
                kind="build",
                bars=24.0,
                budget_start=0.5,
                budget_end=1.0,
                burst=0.0,
                layers=(0, 3),
                deck=(
                    DeckEntry(enemy="hexagon", weight=1.0),
                    DeckEntry(enemy="square", weight=1.0),
                    DeckEntry(enemy="star", weight=0.25),
                ),
                formations=("single",),
            ),
            SectionSpec(
                name="subida",
                kind="build",
                bars=24.0,
                budget_start=1.0,
                budget_end=1.6,
                burst=0.0,
                layers=(1, 3),
                deck=(
                    DeckEntry(enemy="hexagon", weight=1.0),
                    DeckEntry(enemy="square", weight=1.0),
                    DeckEntry(enemy="triangle", weight=1.0),
                    DeckEntry(enemy="star", weight=0.35),
                ),
                formations=("single", "line"),
            ),
            SectionSpec(
                name="drop_1",
                kind="wave",
                bars=8.0,
                budget_start=0.0,
                budget_end=0.0,
                burst=13.0,
                layers=(3, 3),
                deck=(
                    DeckEntry(enemy="hexagon", weight=1.0),
                    DeckEntry(enemy="square", weight=1.0),
                    DeckEntry(enemy="triangle", weight=1.0),
                ),
                formations=("ring", "line", "cluster"),
            ),
            SectionSpec(
                name="respiro",
                kind="build",
                bars=24.0,
                budget_start=0.5,
                budget_end=0.5,
                burst=0.0,
                layers=(0, 1),
                deck=(
                    DeckEntry(enemy="hexagon", weight=1.0),
                    DeckEntry(enemy="square", weight=1.0),
                    DeckEntry(enemy="triangle", weight=1.0),
                    DeckEntry(enemy="pentagon", weight=1.0),
                    DeckEntry(enemy="star", weight=0.5),
                ),
                formations=("single",),
            ),
            SectionSpec(
                name="subida_2",
                kind="build",
                bars=16.0,
                budget_start=1.0,
                budget_end=2.5,
                burst=0.0,
                layers=(1, 3),
                deck=(
                    DeckEntry(enemy="hexagon", weight=1.0),
                    DeckEntry(enemy="square", weight=1.0),
                    DeckEntry(enemy="triangle", weight=1.0),
                    DeckEntry(enemy="pentagon", weight=1.0),
                    DeckEntry(enemy="octagon", weight=1.0),
                    DeckEntry(enemy="magnet", weight=0.5),
                    DeckEntry(enemy="regenerator", weight=0.5),
                    DeckEntry(enemy="divider", weight=0.5),
                    DeckEntry(enemy="star", weight=0.5),
                ),
                formations=("single", "line", "cluster"),
            ),
            SectionSpec(
                name="drop_2",
                kind="wave",
                bars=8.0,
                budget_start=0.0,
                budget_end=0.0,
                burst=24.0,
                layers=(3, 3),
                deck=(
                    DeckEntry(enemy="hexagon", weight=1.0),
                    DeckEntry(enemy="square", weight=1.0),
                    DeckEntry(enemy="triangle", weight=1.0),
                    DeckEntry(enemy="pentagon", weight=1.0),
                    DeckEntry(enemy="octagon", weight=1.0),
                    DeckEntry(enemy="magnet", weight=0.5),
                    DeckEntry(enemy="regenerator", weight=0.5),
                    DeckEntry(enemy="divider", weight=0.5),
                ),
                formations=("ring", "line", "cluster"),
            ),
            SectionSpec(
                name="jefe",
                kind="wave",
                bars=8.0,
                budget_start=0.0,
                budget_end=0.0,
                burst=400.0,
                layers=(3, 3),
                deck=(DeckEntry(enemy="boss", weight=1.0),),
                formations=("single",),
            ),
            SectionSpec(
                name="infinito",
                kind="endless",
                bars=4.0,
                budget_start=3.0,
                budget_end=0.0,
                burst=0.0,
                layers=(2, 3),
                deck=(
                    DeckEntry(enemy="hexagon", weight=1.0),
                    DeckEntry(enemy="square", weight=1.0),
                    DeckEntry(enemy="triangle", weight=1.0),
                    DeckEntry(enemy="pentagon", weight=1.0),
                    DeckEntry(enemy="octagon", weight=1.0),
                    DeckEntry(enemy="magnet", weight=0.5),
                    DeckEntry(enemy="regenerator", weight=0.5),
                    DeckEntry(enemy="divider", weight=0.5),
                    DeckEntry(enemy="star", weight=0.5),
                ),
                formations=("single", "ring", "line", "cluster"),
            ),
        ),
        endless=EndlessSpec(doubling=16.0, step=0.25, speed_cap=1.9),
        overtime=OvertimeSpec(patience=16.0, rise=4.0),
    ),
    merge=MergeSpec(
        enemy="star", count=5, into="red_star", beats=3, release=1.5, fade_beats=1.0
    ),
    critical_mass=CriticalMassSpec(
        enemy="circle", count=30, imbalance=0.5, cooldown_bars=8.0
    ),
    weapon=WeaponSpec(
        title="Punto",
        birth=BirthSpec(
            aim=RankedAim(kind="ranked", order="nearest"),
            cadence=CooldownCadence(kind="cooldown", seconds=0.35),
            origin=PlayerOrigin(kind="player"),
            spread=SingleSpread(kind="single"),
            copies=(),
        ),
        path=(AdvanceTerm(kind="advance", axis="along", coefficients=(0.0, 450.0)),),
        anchor=BirthAnchor(kind="birth"),
        hit=(),
        end=VanishEnd(kind="vanish"),
        trail=TrailSpec(gap=0.0, lifetime=2.0),
        payload=PayloadSpec(size=6.0, growth=0.0, lines=1),
        reach=700.0,
        lifetime=0.0,
        tau=0.5,
    ),
    enemy_bullet=EnemyBulletSpec(speed=330.0, radius=4.0),
    regrow=RegrowSpec(fade=0.4),
    experience=ExperienceSpec(charge=3.0, friction=3.0, base=1.5, exponent=1.1),
    level_up=LevelUpSpec(
        freeze_steps=12, hand_size=3, max_weapons=4, rerolls=1, banishes=1
    ),
    cards={
        "point_speed": CardSpec(
            title="Acelerar el punto",
            symbol="v × 1,25",
            family="knob",
            weapons=(),
            change=KnobChange(
                kind="knob", field="path.advance.coefficients", op="mul", values=(1.25,)
            ),
            price=NoPrice(kind="none"),
        ),
        "point_cooldown": CardSpec(
            title="Disparar más seguido",
            symbol="cooldown × 0,8",
            family="knob",
            weapons=(),
            change=KnobChange(
                kind="knob", field="birth.cadence.seconds", op="mul", values=(0.8,)
            ),
            price=NoPrice(kind="none"),
        ),
        "spread_rotated": CardSpec(
            title="Repartir en la vuelta",
            symbol="R(2π/n)",
            family="rule",
            weapons=(),
            change=SetChange(
                kind="set",
                value=RotatedSpread(kind="rotated", count=2),
                field="count",
                values=(2.0, 3.0, 4.0),
                lifetime=0.0,
            ),
            price=BudgetPrice(kind="budget", factor=1.06),
        ),
        "spread_sectors": CardSpec(
            title="Un disparo por sector",
            symbol="2π/n por sector",
            family="rule",
            weapons=(),
            change=SetChange(
                kind="set",
                value=SectorsSpread(kind="sectors", count=3),
                field="count",
                values=(3.0, 4.0),
                lifetime=0.0,
            ),
            price=NoPrice(kind="none"),
        ),
        "spread_fan": CardSpec(
            title="Abrir en abanico",
            symbol="α/(n − 1)",
            family="rule",
            weapons=(),
            change=SetChange(
                kind="set",
                value=FanSpread(kind="fan", count=3, width=0.6),
                field="count",
                values=(3.0, 5.0),
                lifetime=0.0,
            ),
            price=NoPrice(kind="none"),
        ),
        "copy_parallel": CardSpec(
            title="Disparar en paralelo",
            symbol="± d·n̂",
            family="term",
            weapons=(),
            change=AddChange(
                kind="add",
                elements=(ParallelCopy(kind="parallel", distance=12.0),),
                field="distance",
                values=(12.0, 16.0),
                lifetime=0.0,
            ),
            price=NoPrice(kind="none"),
        ),
        "copy_mirror": CardSpec(
            title="Reflejar",
            symbol="y → −y",
            family="term",
            weapons=(),
            change=AddChange(
                kind="add",
                elements=(MirrorCopy(kind="mirror"),),
                field="",
                values=(0.0,),
                lifetime=0.0,
            ),
            price=NoPrice(kind="none"),
        ),
        "aim_step": CardSpec(
            title="Girar cada disparo",
            symbol="θ + ψ",
            family="rule",
            weapons=(),
            change=SetChange(
                kind="set",
                value=StepAim(kind="step", angle=2.399963229728653),
                field="angle",
                values=(2.399963229728653, 2.5132741228718345, 2.356194490192345),
                lifetime=0.0,
            ),
            price=BudgetPrice(kind="budget", factor=0.85),
        ),
        "aim_farthest": CardSpec(
            title="Apuntar al más lejano",
            symbol="máx |d|",
            family="rule",
            weapons=(),
            change=SetChange(
                kind="set",
                value=RankedAim(kind="ranked", order="farthest"),
                field="",
                values=(0.0,),
                lifetime=0.0,
            ),
            price=NoPrice(kind="none"),
        ),
        "aim_lines": CardSpec(
            title="Apuntar al más entero",
            symbol="máx líneas",
            family="rule",
            weapons=(),
            change=SetChange(
                kind="set",
                value=RankedAim(kind="ranked", order="most_lines"),
                field="",
                values=(0.0,),
                lifetime=0.0,
            ),
            price=NoPrice(kind="none"),
        ),
        "aim_threat": CardSpec(
            title="Apuntar al más peligroso",
            symbol="máx threat",
            family="rule",
            weapons=(),
            change=SetChange(
                kind="set",
                value=RankedAim(kind="ranked", order="threat"),
                field="",
                values=(0.0,),
                lifetime=0.0,
            ),
            price=NoPrice(kind="none"),
        ),
        "aim_centroid": CardSpec(
            title="Apuntar al medio del grupo",
            symbol="Σp / N",
            family="rule",
            weapons=(),
            change=SetChange(
                kind="set",
                value=CentroidAim(kind="centroid", radius=400.0),
                field="radius",
                values=(400.0, 550.0),
                lifetime=0.0,
            ),
            price=NoPrice(kind="none"),
        ),
        "cadence_moving": CardSpec(
            title="Disparar al moverte",
            symbol="cooldown·(1 − s/2)",
            family="rule",
            weapons=(),
            change=SetChange(
                kind="set",
                value=MotionCadence(kind="motion", seconds=0.5, rate=-0.5),
                field="",
                values=(0.0,),
                lifetime=0.0,
            ),
            price=NoPrice(kind="none"),
        ),
        "cadence_still": CardSpec(
            title="Disparar quieto",
            symbol="cooldown·(1 + s)",
            family="rule",
            weapons=(),
            change=SetChange(
                kind="set",
                value=MotionCadence(kind="motion", seconds=0.18, rate=1.0),
                field="",
                values=(0.0,),
                lifetime=0.0,
            ),
            price=NoPrice(kind="none"),
        ),
        "cadence_rhythm": CardSpec(
            title="Disparar al ritmo",
            symbol="E(k, 16)",
            family="rule",
            weapons=(),
            change=SetChange(
                kind="set",
                value=RhythmCadence(kind="rhythm", hits=6),
                field="hits",
                values=(6.0, 7.0, 9.0),
                lifetime=0.0,
            ),
            price=NoPrice(kind="none"),
        ),
        "origin_last_hit": CardSpec(
            title="Nacer en el último golpe",
            symbol="p₀ ← golpe",
            family="rule",
            weapons=(),
            change=SetChange(
                kind="set",
                value=LastHitOrigin(kind="last_hit", window=0.8),
                field="window",
                values=(0.8, 1.2),
                lifetime=0.0,
            ),
            price=NoPrice(kind="none"),
        ),
        "rotated_more": CardSpec(
            title="Una copia más",
            symbol="n + 1",
            family="knob",
            weapons=(),
            change=KnobChange(
                kind="knob", field="birth.spread.rotated.count", op="add", values=(1.0,)
            ),
            price=NoPrice(kind="none"),
        ),
        "sectors_more": CardSpec(
            title="Un sector más",
            symbol="n + 1",
            family="knob",
            weapons=(),
            change=KnobChange(
                kind="knob", field="birth.spread.sectors.count", op="add", values=(1.0,)
            ),
            price=NoPrice(kind="none"),
        ),
        "fan_more": CardSpec(
            title="Un punto más en el abanico",
            symbol="n + 1",
            family="knob",
            weapons=(),
            change=KnobChange(
                kind="knob", field="birth.spread.fan.count", op="add", values=(1.0,)
            ),
            price=NoPrice(kind="none"),
        ),
        "fan_wider": CardSpec(
            title="Abrir más el abanico",
            symbol="α × 1,25",
            family="knob",
            weapons=(),
            change=KnobChange(
                kind="knob", field="birth.spread.fan.width", op="mul", values=(1.25,)
            ),
            price=NoPrice(kind="none"),
        ),
        "parallel_wider": CardSpec(
            title="Separar los rieles",
            symbol="d × 1,25",
            family="knob",
            weapons=(),
            change=KnobChange(
                kind="knob",
                field="birth.copies.parallel.distance",
                op="mul",
                values=(1.25,),
            ),
            price=NoPrice(kind="none"),
        ),
        "centroid_wider": CardSpec(
            title="Mirar más lejos",
            symbol="ρ × 1,25",
            family="knob",
            weapons=(),
            change=KnobChange(
                kind="knob", field="birth.aim.centroid.radius", op="mul", values=(1.25,)
            ),
            price=NoPrice(kind="none"),
        ),
        "rhythm_more": CardSpec(
            title="Un golpe más en el compás",
            symbol="k + 1",
            family="knob",
            weapons=(),
            change=KnobChange(
                kind="knob", field="birth.cadence.rhythm.hits", op="add", values=(1.0,)
            ),
            price=NoPrice(kind="none"),
        ),
        "wave_normal": CardSpec(
            title="Ondular",
            symbol="A·sin(kt)·n̂",
            family="term",
            weapons=(),
            change=AddChange(
                kind="add",
                elements=(
                    HarmonicTerm(
                        kind="harmonic", axis="normal", amplitude=30.0, k=8.0, phase=0.0
                    ),
                ),
                field="k",
                values=(8.0, 12.0, 16.0),
                lifetime=0.0,
            ),
            price=NoPrice(kind="none"),
        ),
        "wave_along": CardSpec(
            title="Avanzar a tirones",
            symbol="A·sin(kt)·û",
            family="term",
            weapons=(),
            change=AddChange(
                kind="add",
                elements=(
                    HarmonicTerm(
                        kind="harmonic", axis="along", amplitude=40.0, k=8.0, phase=0.0
                    ),
                ),
                field="k",
                values=(8.0, 12.0),
                lifetime=0.0,
            ),
            price=NoPrice(kind="none"),
        ),
        "spin": CardSpec(
            title="Girar",
            symbol="R(Ωt)",
            family="term",
            weapons=(),
            change=AddChange(
                kind="add",
                elements=(SpinTerm(kind="spin", omega=2.0),),
                field="omega",
                values=(2.0, 3.0),
                lifetime=0.0,
            ),
            price=NoPrice(kind="none"),
        ),
        "derive": CardSpec(
            title="Derivar",
            symbol="d/dt",
            family="operator",
            weapons=(),
            change=OperatorChange(kind="operator", operator="derive", lifetime=3.0),
            price=EnemyPrice(kind="enemy", speed=0.94, cadence=1.0, sides=1.0),
        ),
        "integrate": CardSpec(
            title="Integrar",
            symbol="∫dt",
            family="operator",
            weapons=(),
            change=OperatorChange(kind="operator", operator="integrate", lifetime=0.0),
            price=EnemyPrice(kind="enemy", speed=1.04, cadence=1.0, sides=1.0),
        ),
        "anchor_follow": CardSpec(
            title="Anclar a ti",
            symbol="p₀ = @(t)",
            family="rule",
            weapons=(),
            change=SetChange(
                kind="set",
                value=FollowAnchor(kind="follow"),
                field="",
                values=(0.0,),
                lifetime=0.0,
            ),
            price=NoPrice(kind="none"),
        ),
        "boomerang": CardSpec(
            title="Ir y volver",
            symbol="− c·t²·û",
            family="term",
            weapons=(),
            change=AddChange(
                kind="add",
                elements=(
                    AdvanceTerm(
                        kind="advance", axis="along", coefficients=(0.0, 0.0, -60.0)
                    ),
                ),
                field="coefficients[2]",
                values=(-60.0, -90.0),
                lifetime=0.0,
            ),
            price=NoPrice(kind="none"),
        ),
        "loop": CardSpec(
            title="Hacer rulos",
            symbol="R·(−sin kt, 1 − cos kt)",
            family="term",
            weapons=(),
            change=AddChange(
                kind="add",
                elements=(
                    HarmonicTerm(
                        kind="harmonic",
                        axis="along",
                        amplitude=30.0,
                        k=14.0,
                        phase=3.141592653589793,
                    ),
                    HarmonicTerm(
                        kind="harmonic",
                        axis="normal",
                        amplitude=30.0,
                        k=14.0,
                        phase=-1.5707963267948966,
                    ),
                    HarmonicTerm(
                        kind="harmonic",
                        axis="normal",
                        amplitude=30.0,
                        k=0.0,
                        phase=1.5707963267948966,
                    ),
                ),
                field="k",
                values=(14.0, 20.0),
                lifetime=0.0,
            ),
            price=NoPrice(kind="none"),
        ),
        "curve": CardSpec(
            title="Curvar",
            symbol="c·t²·n̂",
            family="term",
            weapons=(),
            change=AddChange(
                kind="add",
                elements=(
                    AdvanceTerm(
                        kind="advance", axis="normal", coefficients=(0.0, 0.0, 60.0)
                    ),
                ),
                field="coefficients[2]",
                values=(60.0, -60.0),
                lifetime=0.0,
            ),
            price=NoPrice(kind="none"),
        ),
        "pursuit": CardSpec(
            title="Perseguir",
            symbol="ω ≤ ωmáx",
            family="term",
            weapons=(),
            change=AddChange(
                kind="add",
                elements=(PursuitTerm(kind="pursuit", turn=2.0),),
                field="turn",
                values=(2.0, 3.0),
                lifetime=0.0,
            ),
            price=NoPrice(kind="none"),
        ),
        "charge": CardSpec(
            title="Cargar el punto",
            symbol="q",
            family="term",
            weapons=(),
            change=AddChange(
                kind="add",
                elements=(ChargeTerm(kind="charge", charge=-3.0),),
                field="charge",
                values=(-3.0, -5.0),
                lifetime=0.0,
            ),
            price=NoPrice(kind="none"),
        ),
        "drag": CardSpec(
            title="Frenar",
            symbol="v·τ·(1 − e^(−t/τ))",
            family="term",
            weapons=(),
            change=AddChange(
                kind="add",
                elements=(DragTerm(kind="drag", tau=0.8),),
                field="tau",
                values=(0.8, 1.2),
                lifetime=3.0,
            ),
            price=NoPrice(kind="none"),
        ),
        "wave_wider": CardSpec(
            title="Ondular más ancho",
            symbol="A × 1,25",
            family="knob",
            weapons=(),
            change=KnobChange(
                kind="knob", field="path.harmonic.amplitude", op="mul", values=(1.25,)
            ),
            price=NoPrice(kind="none"),
        ),
        "spin_faster": CardSpec(
            title="Girar más rápido",
            symbol="Ω × 1,25",
            family="knob",
            weapons=(),
            change=KnobChange(
                kind="knob", field="path.spin.omega", op="mul", values=(1.25,)
            ),
            price=NoPrice(kind="none"),
        ),
        "pursuit_sharper": CardSpec(
            title="Perseguir más cerrado",
            symbol="ω × 1,5",
            family="knob",
            weapons=(),
            change=KnobChange(
                kind="knob", field="path.pursuit.turn", op="mul", values=(1.5,)
            ),
            price=NoPrice(kind="none"),
        ),
        "charge_stronger": CardSpec(
            title="Cargar más el punto",
            symbol="q × 1,5",
            family="knob",
            weapons=(),
            change=KnobChange(
                kind="knob", field="path.charge.charge", op="mul", values=(1.5,)
            ),
            price=NoPrice(kind="none"),
        ),
        "grow": CardSpec(
            title="Crecer al viajar",
            symbol="s + c·t",
            family="knob",
            weapons=(),
            change=KnobChange(
                kind="knob", field="payload.growth", op="add", values=(6.0, 10.0)
            ),
            price=NoPrice(kind="none"),
        ),
        "trail": CardSpec(
            title="Dejar un rastro",
            symbol="· · ·",
            family="knob",
            weapons=(),
            change=KnobChange(
                kind="knob", field="trail.gap", op="set", values=(0.15, 0.25)
            ),
            price=NoPrice(kind="none"),
        ),
        "trail_denser": CardSpec(
            title="Rastro más denso",
            symbol="Δ × 0,8",
            family="knob",
            weapons=(),
            change=KnobChange(kind="knob", field="trail.gap", op="mul", values=(0.8,)),
            price=NoPrice(kind="none"),
        ),
        "trail_longer": CardSpec(
            title="Rastro más largo",
            symbol="L × 1,25",
            family="knob",
            weapons=(),
            change=KnobChange(
                kind="knob", field="trail.lifetime", op="mul", values=(1.25,)
            ),
            price=NoPrice(kind="none"),
        ),
        "reach_longer": CardSpec(
            title="Llegar más lejos",
            symbol="alcance × 1,25",
            family="knob",
            weapons=(),
            change=KnobChange(kind="knob", field="reach", op="mul", values=(1.25,)),
            price=NoPrice(kind="none"),
        ),
        "push": CardSpec(
            title="Empujar",
            symbol="J = μ·v·û",
            family="term",
            weapons=(),
            change=AddChange(
                kind="add",
                elements=(PushHit(kind="push", strength=0.5),),
                field="strength",
                values=(0.5, 1.0),
                lifetime=0.0,
            ),
            price=NoPrice(kind="none"),
        ),
        "pierce": CardSpec(
            title="Atravesar",
            symbol="atraviesa n",
            family="term",
            weapons=(),
            change=AddChange(
                kind="add",
                elements=(PierceHit(kind="pierce", count=1),),
                field="count",
                values=(1.0, 2.0),
                lifetime=0.0,
            ),
            price=NoPrice(kind="none"),
        ),
        "bounce": CardSpec(
            title="Rebotar",
            symbol="û − 2(û·n̂)n̂",
            family="term",
            weapons=(),
            change=AddChange(
                kind="add",
                elements=(BounceHit(kind="bounce", count=1),),
                field="count",
                values=(1.0, 2.0),
                lifetime=0.0,
            ),
            price=NoPrice(kind="none"),
        ),
        "refract": CardSpec(
            title="Refractarse",
            symbol="sin θ₂ = sin θ₁ / η",
            family="term",
            weapons=(),
            change=AddChange(
                kind="add",
                elements=(RefractHit(kind="refract", count=2, eta=1.3),),
                field="eta",
                values=(1.3, 0.8),
                lifetime=0.0,
            ),
            price=NoPrice(kind="none"),
        ),
        "chain": CardSpec(
            title="Saltar al vecino",
            symbol="→ vecino ≤ ρ",
            family="term",
            weapons=(),
            change=AddChange(
                kind="add",
                elements=(ChainHit(kind="chain", count=2, radius=150.0),),
                field="count",
                values=(2.0, 3.0),
                lifetime=0.0,
            ),
            price=BudgetPrice(kind="budget", factor=1.05),
        ),
        "orbit": CardSpec(
            title="Orbitar",
            symbol="c + ρ·R(Ωt)",
            family="term",
            weapons=(),
            change=AddChange(
                kind="add",
                elements=(OrbitHit(kind="orbit", count=1, omega=6.0, seconds=2.0),),
                field="seconds",
                values=(2.0, 3.0),
                lifetime=0.0,
            ),
            price=NoPrice(kind="none"),
        ),
        "split": CardSpec(
            title="Dividirse al pegar",
            symbol="2π/m al pegar",
            family="term",
            weapons=(),
            change=AddChange(
                kind="add",
                elements=(SplitHit(kind="split", count=2, depth=1),),
                field="count",
                values=(2.0, 3.0),
                lifetime=0.0,
            ),
            price=BudgetPrice(kind="budget", factor=1.06),
        ),
        "lines_more": CardSpec(
            title="Quitar una línea más",
            symbol="líneas + 1",
            family="knob",
            weapons=(),
            change=KnobChange(
                kind="knob", field="payload.lines", op="add", values=(1.0,)
            ),
            price=BudgetPrice(kind="budget", factor=1.08),
        ),
        "push_harder": CardSpec(
            title="Empujar más fuerte",
            symbol="μ × 1,5",
            family="knob",
            weapons=(),
            change=KnobChange(
                kind="knob", field="hit.push.strength", op="mul", values=(1.5,)
            ),
            price=NoPrice(kind="none"),
        ),
        "pierce_more": CardSpec(
            title="Atravesar uno más",
            symbol="n + 1",
            family="knob",
            weapons=(),
            change=KnobChange(
                kind="knob", field="hit.pierce.count", op="add", values=(1.0,)
            ),
            price=NoPrice(kind="none"),
        ),
        "bounce_more": CardSpec(
            title="Un rebote más",
            symbol="n + 1",
            family="knob",
            weapons=(),
            change=KnobChange(
                kind="knob", field="hit.bounce.count", op="add", values=(1.0,)
            ),
            price=NoPrice(kind="none"),
        ),
        "refract_more": CardSpec(
            title="Una refracción más",
            symbol="n + 1",
            family="knob",
            weapons=(),
            change=KnobChange(
                kind="knob", field="hit.refract.count", op="add", values=(1.0,)
            ),
            price=NoPrice(kind="none"),
        ),
        "chain_more": CardSpec(
            title="Un salto más",
            symbol="n + 1",
            family="knob",
            weapons=(),
            change=KnobChange(
                kind="knob", field="hit.chain.count", op="add", values=(1.0,)
            ),
            price=NoPrice(kind="none"),
        ),
        "chain_wider": CardSpec(
            title="Saltar más lejos",
            symbol="ρ × 1,25",
            family="knob",
            weapons=(),
            change=KnobChange(
                kind="knob", field="hit.chain.radius", op="mul", values=(1.25,)
            ),
            price=NoPrice(kind="none"),
        ),
        "orbit_longer": CardSpec(
            title="Orbitar más rato",
            symbol="T × 1,25",
            family="knob",
            weapons=(),
            change=KnobChange(
                kind="knob", field="hit.orbit.seconds", op="mul", values=(1.25,)
            ),
            price=NoPrice(kind="none"),
        ),
        "split_more": CardSpec(
            title="Una hija más",
            symbol="m + 1",
            family="knob",
            weapons=(),
            change=KnobChange(
                kind="knob", field="hit.split.count", op="add", values=(1.0,)
            ),
            price=NoPrice(kind="none"),
        ),
        "split_deeper": CardSpec(
            title="Las hijas también se dividen",
            symbol="d + 1",
            family="knob",
            weapons=(),
            change=KnobChange(
                kind="knob", field="hit.split.depth", op="add", values=(1.0,)
            ),
            price=NoPrice(kind="none"),
        ),
        "end_burst": CardSpec(
            title="Estallar al final",
            symbol="2π/m al final",
            family="rule",
            weapons=(),
            change=SetChange(
                kind="set",
                value=BurstEnd(kind="burst", count=3),
                field="count",
                values=(3.0, 5.0),
                lifetime=0.0,
            ),
            price=NoPrice(kind="none"),
        ),
        "end_return": CardSpec(
            title="Volver a ti",
            symbol="→ @",
            family="rule",
            weapons=(),
            change=SetChange(
                kind="set",
                value=ReturnEnd(kind="return"),
                field="",
                values=(0.0,),
                lifetime=0.0,
            ),
            price=NoPrice(kind="none"),
        ),
        "end_wrap": CardSpec(
            title="Reaparecer por el otro lado",
            symbol="p → 2c − p",
            family="rule",
            weapons=(),
            change=SetChange(
                kind="set",
                value=WrapEnd(kind="wrap", count=1),
                field="count",
                values=(1.0,),
                lifetime=0.0,
            ),
            price=NoPrice(kind="none"),
        ),
        "burst_more": CardSpec(
            title="Un punto más al estallar",
            symbol="m + 1",
            family="knob",
            weapons=(),
            change=KnobChange(
                kind="knob", field="end.burst.count", op="add", values=(1.0,)
            ),
            price=NoPrice(kind="none"),
        ),
        "wrap_more": CardSpec(
            title="Una vuelta más",
            symbol="w + 1",
            family="knob",
            weapons=(),
            change=KnobChange(
                kind="knob", field="end.wrap.count", op="add", values=(1.0,)
            ),
            price=NoPrice(kind="none"),
        ),
        "player_speed": CardSpec(
            title="Moverte más rápido",
            symbol="speed × 1,1",
            family="player",
            weapons=(),
            change=PlayerChange(kind="player", field="speed", op="mul", values=(1.1,)),
            price=NoPrice(kind="none"),
        ),
        "player_radius": CardSpec(
            title="Achicar tu círculo",
            symbol="r × 0,9",
            family="player",
            weapons=(),
            change=PlayerChange(kind="player", field="radius", op="mul", values=(0.9,)),
            price=NoPrice(kind="none"),
        ),
        "player_charge": CardSpec(
            title="Cargarte más",
            symbol="q × 1,25",
            family="player",
            weapons=(),
            change=PlayerChange(
                kind="player", field="charge", op="mul", values=(1.25,)
            ),
            price=NoPrice(kind="none"),
        ),
        "overclock": CardSpec(
            title="Adelantar tu reloj",
            symbol="cooldown × 0,6",
            family="knob",
            weapons=(),
            change=KnobChange(
                kind="knob", field="birth.cadence.seconds", op="mul", values=(0.6,)
            ),
            price=TimedPrice(kind="timed", bars=8.0, speed=1.3, cadence=1.3, sides=1.0),
        ),
        "ring": CardSpec(
            title="Sumar un anillo",
            symbol="r₀ + i·Δ",
            family="player",
            weapons=(),
            change=PlayerChange(kind="player", field="rings", op="add", values=(1.0,)),
            price=NoPrice(kind="none"),
        ),
        "ring_burst": CardSpec(
            title="Reventar al romperse",
            symbol="r → R",
            family="player",
            weapons=(),
            change=PlayerChange(kind="player", field="burst", op="add", values=(1.0,)),
            price=NoPrice(kind="none"),
        ),
        "rerolls": CardSpec(
            title="Otra mano más",
            symbol="manos + 1",
            family="player",
            weapons=(),
            change=PlayerChange(
                kind="player", field="rerolls", op="add", values=(1.0,)
            ),
            price=NoPrice(kind="none"),
        ),
        "banishes": CardSpec(
            title="Sacar una más",
            symbol="sacar + 1",
            family="player",
            weapons=(),
            change=PlayerChange(
                kind="player", field="banishes", op="add", values=(1.0,)
            ),
            price=NoPrice(kind="none"),
        ),
        "slow_plane": CardSpec(
            title="Frenar el plano",
            symbol="d/dt de todo",
            family="player",
            weapons=(),
            change=PlayerChange(kind="player", field="speed", op="mul", values=(0.95,)),
            price=EnemyPrice(kind="enemy", speed=0.88, cadence=1.0, sides=1.0),
        ),
        "raise_stakes": CardSpec(
            title="Subir la apuesta",
            symbol="manos + 2",
            family="player",
            weapons=(),
            change=PlayerChange(
                kind="player", field="rerolls", op="add", values=(2.0,)
            ),
            price=EnemyPrice(kind="enemy", speed=1.0, cadence=1.1, sides=1.25),
        ),
        "new_weapon": CardSpec(
            title="Sumar otro punto",
            symbol="+ f",
            family="weapon",
            weapons=(),
            change=NewWeaponChange(kind="weapon"),
            price=BudgetPrice(kind="budget", factor=1.12),
        ),
    },
)
# <<< datos
