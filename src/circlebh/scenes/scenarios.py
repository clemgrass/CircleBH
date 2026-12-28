"""Escenarios de la demo: estados de partida con nombre, para capturas y pruebas (ADR 0013)."""

from dataclasses import dataclass

from circlebh.controls import HandCommand


@dataclass(frozen=True)
class Scenario:
    name: str
    description: str
    pilot: bool
    """Si el piloto mueve al jugador. Si no, el jugador se queda quieto."""
    crowd: int = 0
    """Enemigos extra al empezar, en una red triangular alrededor del jugador."""
    crowd_enemy: str = "hexagon"
    """El tipo de esos enemigos, una clave de `enemies` en el balance."""
    crowd_center: tuple[float, float] = (0.0, 0.0)
    """El centro de esa red, relativo al jugador."""
    crowd_spacing: float = 90.0
    """La separación de esa red. 90 es más abierta que el equilibrio (≈ 55)."""
    crowd_wounded: tuple[int, ...] = ()
    """Las líneas que se le quitan a cada uno de esa red al nacer."""
    guest: str | None = None
    """Un enemigo más al empezar, como el círculo que persigue al jugador."""
    guest_at: tuple[float, float] = (0.0, 0.0)
    """Dónde nace el invitado, relativo al jugador."""
    guest_wounded: tuple[int, ...] = ()
    """Las líneas que se le quitan al invitado al nacer."""
    lethal: bool = True
    """Si el contacto termina la partida."""
    armed: bool = True
    """Si el jugador tiene armas. Con armas, parte con `f₁`, el punto."""
    section: str = ""
    """La sección del tema en que parte, como `debug.start_section`. `""` es el comienzo."""
    orbs: tuple[tuple[float, float, float], ...] = ()
    """Puntos de experiencia al empezar, como `(x, y, valor)` relativos al jugador."""
    inverted: bool = False
    """Si se ve con los colores invertidos, como `accessibility.invert_colors`."""
    filter: str = ""
    """El filtro con que se ve, como `visual.filter`. `""` usa el de la configuración."""
    hand_moves: tuple[tuple[float, HandCommand], ...] = ()
    """Órdenes que la demo da en cada mano, a los segundos indicados desde que se abre.
    Si ninguna elige, la demo elige al azar después de la última."""
    cards: tuple[tuple[str, str, float], ...] = ()
    """Tarjetas puestas al empezar, como `(tarjeta, arma, valor)`, en orden. Una de arma
    nueva suma esa `fₖ`."""


ORB_ROW = tuple((-120.0 + 60.0 * k, 90.0, 1.0 + 0.5 * k) for k in range(5))
"""Una fila de puntos que valen de 1 a 3, sobre el jugador: alcanzan para un nivel y un
poco más."""


CURVES: dict[str, tuple[tuple[str, str, float], ...]] = {
    "punto": (),
    "onda": (("wave_normal", "f1", 16.0), ("wave_wider", "f1", 1.25)),
    "espiral": (("spin", "f1", 3.0),),
    "rulos": (("loop", "f1", 20.0),),
    "flor": (
        ("spread_rotated", "f1", 4.0),
        ("copy_mirror", "f1", 0.0),
        ("spin", "f1", 3.0),
    ),
    "compuesta": (
        ("spread_rotated", "f1", 3.0),
        ("spin", "f1", 2.0),
        ("wave_normal", "f1", 16.0),
    ),
}
"""Las tarjetas de cada curva del README, puestas en `f₁`."""


SCENARIOS: dict[str, Scenario] = {
    scenario.name: scenario
    for scenario in [
        Scenario(
            "jugador-moviendose",
            "El piloto da una vuelta completa cada 4 s.",
            pilot=True,
        ),
        Scenario(
            "enemigo-persigue",
            "El jugador quieto, y un hexágono que aparece fuera de la vista y lo alcanza.",
            pilot=False,
        ),
        Scenario(
            "punto-quita-lineas",
            "El piloto se mueve, y cada bala le quita al hexágono la línea que golpea"
            " hasta que desaparece.",
            pilot=True,
        ),
        Scenario(
            "oleadas",
            "El piloto se mueve, y los hexágonos llegan con la forma del tema"
            " (ADR 0025). La consola anota cada sección. Al morir, la partida se"
            " reinicia sola.",
            pilot=True,
        ),
        Scenario(
            "cuadrantes",
            "El piloto se mueve, armado y sin morir, por el tema entero. Lo comprado"
            " nace en el cuadrante más vacío, solo o en formación, y la ráfaga de un"
            " drop entra por los cuatro lados.",
            pilot=True,
            lethal=False,
        ),
        Scenario(
            "panal",
            "40 hexágonos alrededor del jugador quieto, sin contacto ni arma: se"
            " ordenan como imanes (ADR 0021).",
            pilot=False,
            crowd=40,
            lethal=False,
            armed=False,
        ),
        Scenario(
            "cuadrado-gira",
            "6 cuadrados que giran alrededor del jugador quieto, que no muere y les"
            " dispara: cada bala quita la línea que de verdad golpea (ADR 0027).",
            pilot=False,
            crowd=6,
            crowd_enemy="square",
            lethal=False,
        ),
        Scenario(
            "cuadrado-herido",
            "Un cuadrado que gira y llega al jugador quieto, que no muere y le dispara:"
            " con cada línea que pierde, gira en torno a su nuevo centro de masa"
            " (ADR 0027).",
            pilot=False,
            crowd=1,
            crowd_enemy="square",
            lethal=False,
        ),
        Scenario(
            "triangulo-embiste",
            "Un triángulo junto al piloto, que no muere ni dispara. El triángulo lo mira"
            " con una punta, avisa retrocediendo como un resorte, se suelta hacia donde"
            " está y el piloto lo esquiva al seguir su vuelta. Después se recupera,"
            " vuelve a su distancia y repite.",
            pilot=True,
            crowd=1,
            crowd_enemy="triangle",
            lethal=False,
            armed=False,
        ),
        Scenario(
            "pentagono-dispara",
            "3 pentágonos junto al piloto, que no muere ni dispara. Se alejan a su"
            " distancia, avisan dejando de girar y disparan una ráfaga: cada punta deja"
            " un brazo de espiral, con el color de acento.",
            pilot=True,
            crowd=3,
            crowd_enemy="pentagon",
            lethal=False,
            armed=False,
        ),
        Scenario(
            "estrella",
            "Una estrella quieta junto al jugador quieto, que no muere y le dispara:"
            " cada bala le quita primero un lado, y después la diagonal que quedó"
            " expuesta.",
            pilot=False,
            crowd=1,
            crowd_enemy="star",
            lethal=False,
        ),
        Scenario(
            "estrella-rodeada",
            "Una estrella quieta junto al jugador quieto, que no muere ni dispara: los"
            " hexágonos y cuadrados que trae el tema la rodean sin encimarse, y no la"
            " mueven.",
            pilot=False,
            crowd=1,
            crowd_enemy="star",
            lethal=False,
            armed=False,
        ),
        Scenario(
            "gran-estrella",
            "5 estrellas alrededor del piloto, que no muere y dispara: se juntan, el aviso"
            " titila tres pulsos encima de él, y la gran estrella roja lo encierra"
            " mientras el enjambre la atraviesa. Al salir, se apaga.",
            pilot=True,
            crowd=5,
            crowd_enemy="star",
            lethal=False,
        ),
        Scenario(
            "circulo-dispersa",
            "7 hexágonos juntos a un lado del jugador quieto, que no muere ni dispara,"
            " y un círculo que nace bajo ellos: los atrae al cruzarlos, se los lleva en"
            " media vuelta alrededor del jugador, los suelta y sigue en espiral.",
            pilot=False,
            crowd=7,
            crowd_center=(250.0, 0.0),
            crowd_spacing=50.0,
            guest="circle",
            guest_at=(250.0, -160.0),
            lethal=False,
            armed=False,
        ),
        Scenario(
            "persecucion",
            "El piloto da vueltas, sin armas y sin morir, con un círculo que lo persigue"
            " en espiral: mira solo dónde está el piloto, no cómo se mueve, así que"
            " queda atrás cuando corre y se cierra cuando frena.",
            pilot=True,
            guest="circle",
            guest_at=(400.0, 0.0),
            lethal=False,
            armed=False,
        ),
        Scenario(
            "octagono-cerco",
            "10 octágonos alrededor del piloto, que no muere y dispara: se reparten por"
            " su anillo, giran antihorario y viajan con él sin tocarlo, porque su roce"
            " se mide desde el piloto. Las balas les van quitando líneas.",
            pilot=True,
            crowd=10,
            crowd_enemy="octagon",
            lethal=False,
        ),
        Scenario(
            "iman-junta",
            "El piloto da vueltas, sin armas y sin morir, con 16 hexágonos y un imán"
            " inverso detrás: el imán alcanza al grupo, lo junta a su alrededor y viaja"
            " con su escudo, mientras los demás hexágonos siguen al piloto en fila.",
            pilot=True,
            crowd=16,
            crowd_center=(-300.0, 0.0),
            crowd_spacing=70.0,
            guest="magnet",
            guest_at=(-520.0, 0.0),
            lethal=False,
            armed=False,
        ),
        Scenario(
            "regenerador-se-cura",
            "El jugador quieto, sin armas y sin morir, y un regenerador al que le faltan"
            " tres líneas: recupera una cada 2 s, cada una con su fundido, hasta quedar"
            " entero.",
            pilot=False,
            guest="regenerator",
            guest_at=(250.0, 0.0),
            guest_wounded=(0, 2, 3),
            lethal=False,
            armed=False,
        ),
        Scenario(
            "regenerador-dona",
            "El jugador quieto, sin armas y sin morir, seis hexágonos a los que les falta"
            " una línea y un regenerador entero: suelta su línea más cercana al herido"
            " más cercano, que viaja, encaja con su fundido, y la vuelve a recuperar.",
            pilot=False,
            crowd=6,
            crowd_center=(-200.0, 0.0),
            crowd_spacing=70.0,
            crowd_wounded=(0,),
            guest="regenerator",
            guest_at=(-40.0, 160.0),
            lethal=False,
            armed=False,
        ),
        Scenario(
            "divisor",
            "El piloto se mueve, armado y sin morir, y un divisor entero lo persigue:"
            " cada bala le quita una línea, y la última lo parte en cinco fragmentos"
            " dentro de su figura, que avisan y embisten.",
            pilot=True,
            guest="divider",
            guest_at=(350.0, 0.0),
            lethal=False,
        ),
        Scenario(
            "masa-critica",
            "30 hexágonos juntos a un lado del jugador quieto, que no muere ni dispara:"
            " la masa crítica trae un círculo, que nace fuera de la vista detrás del"
            " grupo, lo cruza, se lleva a parte al otro lado y los suelta.",
            pilot=False,
            crowd=30,
            crowd_center=(320.0, 0.0),
            crowd_spacing=55.0,
            lethal=False,
            armed=False,
        ),
        Scenario(
            "anillos",
            "El jugador quieto, sin armas, con tres anillos y la tarjeta del reventón, y"
            " un anillo de hexágonos que llega: cada golpe rompe el anillo de afuera, que"
            " crece y se los lleva, y el jugador parpadea mientras nada lo toca.",
            pilot=False,
            crowd=12,
            crowd_spacing=150.0,
            armed=False,
            cards=(
                ("ring", "", 1.0),
                ("ring", "", 1.0),
                ("ring", "", 1.0),
                ("ring_burst", "", 1.0),
            ),
        ),
        Scenario(
            "jefe",
            "El piloto se mueve, sin morir y con un arma mejorada, y la partida parte en"
            " el jefe: avisa en sus bocas, dispara al ritmo, y cada capa que pierde sus"
            " líneas se quiebra, suelta su cría y cambia su ataque (ADR 0036).",
            pilot=True,
            lethal=False,
            section="jefe",
            cards=(
                ("spread_rotated", "f1", 3.0),
                ("point_cooldown", "f1", 0.6),
                ("pierce", "f1", 1.0),
            ),
        ),
        Scenario(
            "portada",
            "El piloto se mueve, sin morir, con `f₁` en tres espirales y dos anillos, y la"
            " partida parte en el modo infinito. Es la foto que abre el README.",
            pilot=True,
            lethal=False,
            section="infinito",
            cards=(
                ("ring", "", 1.0),
                ("ring", "", 1.0),
                ("spread_rotated", "f1", 3.0),
                ("spin", "f1", 2.0),
            ),
        ),
        Scenario(
            "infinito",
            "El piloto se mueve, armado, y la partida parte en el modo infinito: el"
            " presupuesto crece hasta llenar el tope de cuerpos, y después sube el"
            " peligro. Al morir, la pantalla muestra el tiempo total y el del infinito.",
            pilot=True,
            section="infinito",
        ),
        Scenario(
            "experiencia",
            "El jugador quieto, sin arma, y cinco puntos de experiencia que valen de 1 a"
            " 3: la luz va de verde azulado a azul y crece con el valor. Su carga los"
            " atrae, y el borde se carga con una transición suave hasta dar la vuelta.",
            pilot=False,
            lethal=False,
            armed=False,
            orbs=ORB_ROW,
        ),
        Scenario(
            "experiencia-invertida",
            "Lo mismo que `experiencia`, con los colores invertidos: la luz pasa a su"
            " versión para el fondo blanco (ADR 0031).",
            pilot=False,
            lethal=False,
            armed=False,
            orbs=ORB_ROW,
            inverted=True,
        ),
        Scenario(
            "nace",
            "El jugador quieto, sin morir, rodeado por un anillo de hexágonos. `f₁`"
            " reparte `C₄` por sectores, `f₂` riega con el ángulo áureo y `f₃` abre un"
            " abanico de 5 con dos rieles en paralelo.",
            pilot=False,
            lethal=False,
            crowd=19,
            crowd_spacing=120.0,
            cards=(
                ("spread_sectors", "f1", 4.0),
                ("new_weapon", "f2", 0.0),
                ("aim_step", "f2", 2.399963229728653),
                ("new_weapon", "f3", 0.0),
                ("spread_fan", "f3", 5.0),
                ("copy_parallel", "f3", 12.0),
            ),
        ),
        Scenario(
            "viaja",
            "El jugador quieto, sin morir, frente a un grupo de hexágonos. `f₁` es una"
            " espiral que ondula, `f₂` va y vuelve, `f₃` persigue y `f₄` deja un rastro.",
            pilot=False,
            lethal=False,
            crowd=12,
            crowd_center=(260.0, 0.0),
            crowd_spacing=70.0,
            cards=(
                ("spin", "f1", 3.0),
                ("wave_normal", "f1", 12.0),
                ("new_weapon", "f2", 0.0),
                ("boomerang", "f2", -90.0),
                ("new_weapon", "f3", 0.0),
                ("pursuit", "f3", 3.0),
                ("new_weapon", "f4", 0.0),
                ("trail", "f4", 0.15),
            ),
        ),
        Scenario(
            "pega",
            "El jugador quieto, sin morir, frente a un grupo denso de hexágonos. `f₁` se"
            " divide en 3, `f₂` rebota dos veces y `f₃` se queda orbitando.",
            pilot=False,
            lethal=False,
            crowd=19,
            crowd_center=(240.0, 0.0),
            crowd_spacing=60.0,
            cards=(
                ("split", "f1", 3.0),
                ("new_weapon", "f2", 0.0),
                ("bounce", "f2", 2.0),
                ("new_weapon", "f3", 0.0),
                ("orbit", "f3", 3.0),
            ),
        ),
        Scenario(
            "fundido",
            "El jugador quieto, sin morir, frente a una estrella anclada a 1000, más"
            " lejos que el alcance (700): las balas del punto se apagan en su último"
            " tramo, de 560 a 700, en vez de borrarse de golpe (#123).",
            pilot=False,
            lethal=False,
            guest="star",
            guest_at=(1000.0, 0.0),
        ),
        Scenario(
            "termina",
            "El jugador quieto, sin morir, frente a una estrella anclada a 1000, más"
            " lejos que el alcance (700). `f₁` se apaga al final (#123), `f₂` estalla,"
            " `f₃` vuelve y `f₄` reaparece por el otro lado.",
            pilot=False,
            lethal=False,
            guest="star",
            guest_at=(1000.0, 0.0),
            cards=(
                ("new_weapon", "f2", 0.0),
                ("end_burst", "f2", 5.0),
                ("new_weapon", "f3", 0.0),
                ("end_return", "f3", 0.0),
                ("new_weapon", "f4", 0.0),
                ("end_wrap", "f4", 1.0),
            ),
        ),
        Scenario(
            "reverso",
            "Como `mano`, con `f₁` ya en espiral que ondula y nace en `C₃`: la demo da"
            " vuelta la primera tarjeta para ver su fórmula.",
            pilot=False,
            lethal=False,
            orbs=ORB_ROW,
            cards=(
                ("spin", "f1", 3.0),
                ("wave_normal", "f1", 12.0),
                ("spread_rotated", "f1", 3.0),
            ),
            hand_moves=((0.6, "flip_up"), (2.4, "flip_down"), (2.8, "choose")),
        ),
        Scenario(
            "mano",
            "El jugador quieto, armado y sin morir, junta los cinco puntos y sube de"
            " nivel: el juego frena, se oscurece y suben tres tarjetas. La demo pasa"
            " a la segunda, la da vuelta hacia arriba para ver su fórmula, la vuelve"
            " hacia abajo y la elige.",
            pilot=False,
            lethal=False,
            orbs=ORB_ROW,
            hand_moves=(
                (0.6, "right"),
                (1.0, "flip_up"),
                (2.2, "flip_down"),
                (2.8, "choose"),
            ),
        ),
        Scenario(
            "arranque",
            "El piloto da vueltas entre hexágonos, sin morir, y sube de nivel: el mundo"
            " frena, la demo elige, y el mundo vuelve de a poco a su velocidad (#124).",
            pilot=True,
            lethal=False,
            crowd=12,
            crowd_spacing=150.0,
            # Vale un nivel entero, y está a un paso: la mano se abre al tiro.
            orbs=((70.0, 0.0, 10.0),),
            hand_moves=((0.5, "choose"),),
        ),
        *(
            Scenario(
                f"filtro-{name}",
                "El piloto se mueve, armado y sin morir, entre pentágonos que le"
                f" disparan y puntos de experiencia, con el filtro `{name}` (#78).",
                pilot=True,
                lethal=False,
                crowd=7,
                crowd_enemy="pentagon",
                crowd_spacing=170.0,
                orbs=ORB_ROW[:3],
                filter=name,
            )
            for name in ("none", "neon", "pixel", "crt")
        ),
        *(
            Scenario(
                f"curva-{name}",
                "El jugador quieto, sin morir, le dispara a una estrella fuera de la"
                " vista: en pantalla queda solo el camino del punto. Es la foto del"
                " README (ADR 0013).",
                pilot=False,
                lethal=False,
                guest="star",
                guest_at=(1000.0, 0.0),
                cards=cards,
            )
            for name, cards in CURVES.items()
        ),
    ]
}
