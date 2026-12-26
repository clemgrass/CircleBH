"""Tests del secuenciador: avanza con los pasos de la escena y entrega bloques (ADR 0022).

Para mirar adentro sin escuchar, el secuenciador anota en `decisions` lo que decidió en
cada semicorchea: la capa, las notas de los enemigos, los golpes del arma y los acentos.
"""

import random
from dataclasses import replace

import pytest
from pygame.math import Vector2

from circlebh.audio import sounds
from circlebh.audio.harmony import A3, chord_at, hz, variation_for
from circlebh.audio.rhythm import SIXTEENTHS
from circlebh.audio.sequencer import SAMPLES_PER_STEP, Sequencer
from circlebh.audio.voices import weapon_note
from circlebh.balance import BALANCE, EnemySpec, SectionSpec, StarPolygonShape
from circlebh.pilot import pilot_intent
from circlebh.world.director import PHRASE_BARS
from circlebh.world.enemy import Enemy
from circlebh.world.events import Death, Hit, LayerBroken, RingBroken
from circlebh.world.game import World

# Sin apariciones: los tests ponen a los enemigos a mano. Un director sin mazo no compra.
SIN_APARICIONES = replace(
    BALANCE,
    director=replace(
        BALANCE.director,
        sections=(replace(BALANCE.director.sections[0], deck=()),),
    ),
)
# Sin patrones ni carga: el enemigo se queda donde lo ponen.
QUIETO = EnemySpec(
    shape=StarPolygonShape(vertices=6, steps=(1,)),
    radius=24.0,
    speed=120.0,
    friction=0.0,
    spin=0.0,
    anchored=False,
    phantom=False,
    solitary=False,
    charge_per_line=0.0,
    mass_per_line=1.0,
    patterns=(),
    threat=1.0,
    actions=(),
    split_into="",
)


def mundo(*enemigos: Enemy, armed: bool = True, lethal: bool = True) -> World:
    world = World(SIN_APARICIONES, random.Random(1), armed=armed, lethal=lethal)
    world.enemies = list(enemigos)
    return world


def tocar(
    sequencer: Sequencer, world: World, pasos: int, *, piloto: bool = False
) -> list[list]:
    """Avanza el mundo y el secuenciador `pasos` veces, como la escena: con la partida
    perdida, el mundo ya no se actualiza, pero el secuenciador sigue. Devuelve los
    eventos de cada paso."""
    eventos = []
    for _ in range(pasos):
        if not world.game_over:
            world.update(pilot_intent(world.steps) if piloto else Vector2())
        sequencer.step(world)
        eventos.append(list(world.events))
    return eventos


def demo(segundos: float) -> bytes:
    """Unos segundos de la demo con la semilla 1, como bytes de audio."""
    sequencer = Sequencer(1)
    tocar(
        sequencer, World(BALANCE, random.Random(1)), round(segundos * 60), piloto=True
    )
    return b"".join(sequencer.ready)


# --- Determinismo y bloques ---


def test_los_mismos_pasos_dan_los_mismos_bytes() -> None:
    a, b = demo(3), demo(3)
    assert len(a) > 0
    assert a == b


def test_cada_bloque_listo_mide_su_semicorchea() -> None:
    sequencer = Sequencer(1)
    pasos = 100
    tocar(sequencer, mundo(armed=False), pasos)
    grid = sequencer.grid
    # Un bloque queda listo cuando empieza el siguiente.
    ultimo_paso = (pasos - 1) * SAMPLES_PER_STEP
    listos = [g for g in range(1000) if grid.start(g + 1) <= ultimo_paso]
    assert len(sequencer.ready) == len(listos)
    for g, block in zip(listos, sequencer.ready, strict=True):
        assert len(block) == (grid.start(g + 1) - grid.start(g)) * 4  # estéreo, 16 bits


def test_sin_enemigos_ni_disparos_la_capa_del_juego_calla() -> None:
    sequencer = Sequencer(1)
    tocar(sequencer, mundo(), 120)
    assert sequencer.decisions
    for decision in sequencer.decisions:
        assert decision.level == 0
        assert decision.notes == ()
        assert decision.weapon_hits == 0
        assert decision.rims == 0
    # La base sigue sonando: el pad de la capa 0.
    assert any(any(block) for block in sequencer.ready)


def test_con_enemigos_cerca_la_base_sube_hasta_la_capa_3() -> None:
    # Diez hexágonos quietos a 150 unidades llevan la intensidad cerca de 0,9: en dos
    # frases sube hasta la capa 3, con su riser, y suenan el bombo, el bajo y el sidechain.
    enemigos = [Enemy(QUIETO, Vector2(150, 0).rotate(36 * i)) for i in range(10)]
    sequencer = Sequencer(1)
    tocar(sequencer, mundo(*enemigos, armed=False, lethal=False), 620)
    niveles = [d.level for d in sequencer.decisions]
    assert max(niveles) == 3
    assert any("riser" in d.cues for d in sequencer.decisions)
    # Con la base completa, el audio pesa más que en la calma del principio.
    calma, fuerte = sequencer.ready[2], sequencer.ready[-1]
    assert sum(map(abs, memoryview(fuerte).cast("h"))) > sum(
        map(abs, memoryview(calma).cast("h"))
    )


def test_volumen_cero_en_las_dos_capas_es_silencio() -> None:
    sequencer = Sequencer(1, base_volume=0.0, game_volume=0.0)
    tocar(sequencer, mundo(Enemy(QUIETO, Vector2(100, 0))), 120)
    assert sequencer.ready
    assert not any(any(block) for block in sequencer.ready)


def bloques_con_enemigo_en(posicion: Vector2, game_volume: float) -> Sequencer:
    sequencer = Sequencer(1, game_volume=game_volume)
    tocar(sequencer, mundo(Enemy(QUIETO, posicion), armed=False), 120)
    return sequencer


def test_game_volume_cero_calla_solo_las_notas_del_juego() -> None:
    # A la misma distancia, la intensidad (y con ella la base) es la misma; el ángulo
    # solo rota el loop del enemigo, que es la capa del juego.
    este, norte = Vector2(300, 0), Vector2(0, 300)
    mudo_este = bloques_con_enemigo_en(este, 0.0)
    mudo_norte = bloques_con_enemigo_en(norte, 0.0)
    assert [d.notes for d in mudo_este.decisions] != [
        d.notes for d in mudo_norte.decisions
    ]
    assert list(mudo_este.ready) == list(mudo_norte.ready)
    assert list(bloques_con_enemigo_en(este, 1.0).ready) != list(
        bloques_con_enemigo_en(norte, 1.0).ready
    )


def test_al_crearse_deja_lista_la_bateria() -> None:
    # Generar un sonido la primera vez cuesta hasta 70 ms: no puede pasar a mitad de
    # partida, donde se notaría como un tirón.
    for sonido in (sounds.kick, sounds.clap, sounds.impact, sounds.riser):
        sonido.cache_clear()
    sequencer = Sequencer(1)
    for sonido in (sounds.kick, sounds.closed_hat, sounds.open_hat, sounds.clap):
        assert sonido.cache_info().currsize == 1
    assert sounds.impact.cache_info().currsize == 1
    assert sounds.rim.cache_info().currsize == 1
    # El de un compás y el de la subida de una frase (ADR 0026).
    assert sounds.riser.cache_info().currsize == 2
    sounds.riser(sequencer.grid.bar_seconds)
    sounds.riser(PHRASE_BARS * sequencer.grid.bar_seconds)
    assert sounds.riser.cache_info().hits >= 2


# --- Ningún tirón a mitad de partida (#67) ---

# Se cuentan síntesis y no milisegundos: un test de tiempo sería inestable en la CI.
SINTESIS = (sounds.stab_note, sounds.stab, sounds.blip, sounds.poly_note)


def sintetizados() -> int:
    """Cuántos sonidos con altura se calcularon hasta ahora."""
    return sum(sonido.cache_info().misses for sonido in SINTESIS)


@pytest.fixture
def cache_vacia() -> None:
    for sonido in SINTESIS:
        sonido.cache_clear()


@pytest.mark.usefixtures("cache_vacia")
def test_los_acordes_de_la_partida_se_preparan_de_a_un_sonido_por_paso() -> None:
    # La primera síntesis de un acorde costaba 38 ms, más de dos pasos: era el corte.
    sequencer = Sequencer(1)
    sequencer.start_game(5)
    vacio = mundo(armed=False)
    por_paso = []
    for _ in range(round(sequencer.grid.bar_seconds * 60)):
        antes = sintetizados()
        tocar(sequencer, vacio, 1)
        por_paso.append(sintetizados() - antes)
    assert max(por_paso) == 1
    # Antes de que entre la tonalidad, sus cuatro acordes ya están listos.
    antes = sintetizados()
    for compas in range(0, 8, 2):
        _, voicing = chord_at(compas, variation_for(5))
        sounds.stab(voicing)
        for s in range(SIXTEENTHS):
            sounds.blip(hz(weapon_note(s, voicing), A3))
    assert sintetizados() == antes


@pytest.mark.usefixtures("cache_vacia")
def test_la_nota_de_un_enemigo_esta_lista_antes_de_sonar() -> None:
    sequencer = Sequencer(1)
    quieto = mundo(Enemy(QUIETO, Vector2(300, 0)), armed=False, lethal=False)
    # Los acordes primero, y el enemigo ya a la vista.
    tocar(sequencer, quieto, 60)
    for _ in range(120):
        antes, decididas = sounds.poly_note.cache_info().misses, sequencer.decisions[-1]
        tocar(sequencer, quieto, 1)
        ultima = sequencer.decisions[-1]
        if ultima is not decididas and ultima.notes:
            # En el paso en que suena se prepara, a lo más, la de la semicorchea próxima.
            assert sounds.poly_note.cache_info().misses - antes <= 1


@pytest.mark.usefixtures("cache_vacia")
def test_un_enemigo_que_aparece_de_golpe_suena_igual() -> None:
    # Negativo: sin tiempo para prepararla, la nota se calcula en el momento. Un hexágono
    # tiene seis golpes por compás: alguno cae en estas cuatro semicorcheas.
    sequencer = Sequencer(1)
    tocar(sequencer, mundo(Enemy(QUIETO, Vector2(300, 0)), armed=False), 32)
    assert any(d.notes for d in sequencer.decisions)


# --- Las rupturas ---


def test_romper_una_capa_o_un_anillo_suena_en_la_corchea() -> None:
    # Dos momentos que hay que notar sin mirar: la capa del jefe que cae y tu anillo.
    jefe = Enemy(BALANCE.enemies["boss"], Vector2(600, 0))
    for evento in (LayerBroken(jefe, 0, ()), RingBroken(1, jefe)):
        sequencer, vacio = Sequencer(1), mundo(armed=False)
        tocar(sequencer, vacio, 5)
        vacio.update(Vector2())
        vacio.events.append(evento)
        sequencer.step(vacio)
        tocar(sequencer, vacio, 30)
        [decision] = [d for d in sequencer.decisions if d.broken]
        assert decision.g % 2 == 0


def test_sin_rupturas_no_suena_ninguna() -> None:
    sequencer = Sequencer(1)
    tocar(sequencer, mundo(Enemy(QUIETO, Vector2(100, 0))), 60)
    assert not any(d.broken for d in sequencer.decisions)


# --- La cuantización ---


def primer_paso_con(eventos: list[list], tipo: type) -> int:
    return next(
        n for n, paso in enumerate(eventos) if any(isinstance(e, tipo) for e in paso)
    )


def test_un_golpe_suena_en_la_primera_semicorchea_despues_de_su_paso() -> None:
    sequencer = Sequencer(1)
    eventos = tocar(sequencer, mundo(Enemy(QUIETO, Vector2(100, 0))), 60)
    n = primer_paso_con(eventos, Hit)
    decision = next(d for d in sequencer.decisions if d.rims)
    grid = sequencer.grid
    assert grid.start(decision.g) > n * SAMPLES_PER_STEP
    assert grid.start(decision.g - 1) <= n * SAMPLES_PER_STEP


def test_una_muerte_cae_en_la_corchea_siguiente() -> None:
    enemy = Enemy(QUIETO, Vector2(100, 0))
    enemy.edges = [1]
    sequencer = Sequencer(1)
    eventos = tocar(sequencer, mundo(enemy), 60)
    n = primer_paso_con(eventos, Death)
    [decision] = [d for d in sequencer.decisions if d.death]
    assert decision.g % 2 == 0
    assert sequencer.grid.start(decision.g) > n * SAMPLES_PER_STEP


def test_el_arma_calla_si_no_disparo() -> None:
    # Armada, pero sin enemigos no tiene a quién disparar: su loop no suena.
    sequencer = Sequencer(1)
    tocar(sequencer, mundo(), 120)
    assert all(d.weapon_hits == 0 for d in sequencer.decisions)


def test_el_arma_suena_en_su_loop_cuando_dispara() -> None:
    sequencer = Sequencer(1)
    # Dispara cada 0,6 s (36 pasos): en 160 pasos alcanza a sonar al menos dos veces.
    tocar(sequencer, mundo(Enemy(QUIETO, Vector2(600, 0))), 160)
    assert sum(d.weapon_hits for d in sequencer.decisions) >= 2


# --- La variación y las partidas ---


def test_start_game_cambia_la_tonalidad_en_el_compas_siguiente() -> None:
    sequencer = Sequencer(1)
    world = mundo(armed=False)
    tocar(sequencer, world, 20)  # a mitad del primer compás
    sequencer.start_game(7)
    # A 124 BPM, el segundo compás empieza en el paso 117.
    tocar(sequencer, world, 140)
    assert any(d.g >= SIXTEENTHS for d in sequencer.decisions)
    nueva = variation_for(7)
    for decision in sequencer.decisions:
        if decision.g < SIXTEENTHS:
            assert decision.variation == variation_for(1)
        else:
            assert decision.variation == nueva
    # Al reiniciar, el tempo no cambia.
    assert sequencer.grid.bpm == BALANCE.director.bpm


def test_musica_toma_el_tempo_del_balance() -> None:
    # ADR 0025: el tempo es del tema, no de la semilla.
    tempos = {Sequencer(seed).grid.bpm for seed in range(8)}
    assert tempos == {BALANCE.director.bpm}


def test_al_reiniciar_tonalidad_acorde_inicial_e_impacto_caen_juntos() -> None:
    # Como `GameScene.restart`: mundo nuevo y `start_game` a mitad del compás 0. En el
    # compás 1 entran juntos el impacto, la tonalidad nueva y su acorde inicial, que dura
    # sus dos compases completos (1 y 2); en el 3 sigue el acorde siguiente.
    sequencer = Sequencer(1)
    tocar(sequencer, mundo(armed=False), 20)
    sequencer.start_game(7)
    tocar(sequencer, mundo(armed=False), 480)
    nueva = variation_for(7)
    por_g = {d.g: d for d in sequencer.decisions}
    [impacto] = [d.g for d in sequencer.decisions if "impact" in d.cues]
    assert impacto == SIXTEENTHS
    assert por_g[SIXTEENTHS].variation == nueva
    for g in range(SIXTEENTHS, 3 * SIXTEENTHS):
        assert por_g[g].chord == chord_at(0, nueva)
    assert por_g[3 * SIXTEENTHS].chord == chord_at(2, nueva)


# --- El drop (ADR 0026) ---


def seccion_vacia(name: str, layers: tuple[int, int]) -> SectionSpec:
    """Una sección de 4 compases que no compra: solo importan sus capas."""
    return replace(
        BALANCE.director.sections[0],
        name=name,
        bars=4.0,
        deck=(),
        burst=0.0,
        layers=layers,
    )


TEMA_CORTO = replace(
    BALANCE,
    director=replace(
        BALANCE.director,
        sections=(seccion_vacia("intro", (0, 3)), seccion_vacia("drop", (3, 3))),
    ),
)
"""Una frase de intro y un drop en el compás 4 de la partida."""


def test_reinicio_espera_el_compas_y_el_drop_cae_en_el_golpe() -> None:
    # Como `GameScene` con R1: el jugador reinicia a mitad del compás 0. El mundo nuevo
    # queda congelado mientras la música espera el compás, y parte con él.
    sequencer = Sequencer(1)
    tocar(sequencer, mundo(armed=False), 20)
    sequencer.start_game(7)
    world = World(TEMA_CORTO, random.Random(7), armed=False, lethal=False)
    entra_al_drop = golpe_decidido = None
    # La tonalidad entra en el compás 1, y el drop, 4 compases después.
    golpe = (1 + 4) * SIXTEENTHS
    for paso in range(800):
        if not sequencer.waiting_for_bar:
            world.update(Vector2())
            if entra_al_drop is None and world.director.section.name == "drop":
                entra_al_drop = paso
        sequencer.step(world)
        if golpe_decidido is None and sequencer.decisions[-1].g >= golpe:
            golpe_decidido = paso
    assert entra_al_drop is not None and golpe_decidido is not None
    # El director entra al drop en el mismo paso o en el siguiente, nunca antes.
    assert 0 <= entra_al_drop - golpe_decidido <= 1
    por_g = {d.g: d for d in sequencer.decisions}
    assert "build" in por_g[1 * SIXTEENTHS].cues
    assert [g for g, d in por_g.items() if d.silent] == list(range(golpe - 4, golpe))
    assert "impact" in por_g[golpe].cues
    assert por_g[golpe].level == 3


def test_reinicio_con_espera_es_la_misma_partida() -> None:
    # Negativo (ADR 0026): esperar el compás solo corre la partida en el tiempo. Con
    # los mismos pasos de mundo, queda igual a una que partió al tiro.
    intro = replace(BALANCE.director.sections[0], budget_start=8.0, budget_end=8.0)
    balance = replace(BALANCE, director=replace(BALANCE.director, sections=(intro,)))
    sequencer = Sequencer(1)
    tocar(sequencer, mundo(armed=False), 20)
    sequencer.start_game(7)
    congelado = World(balance, random.Random(7))
    for _ in range(300):
        if not sequencer.waiting_for_bar:
            congelado.update(pilot_intent(congelado.steps))
        sequencer.step(congelado)
    suelto = World(balance, random.Random(7))
    for _ in range(congelado.steps):
        suelto.update(pilot_intent(suelto.steps))
    assert congelado.steps < 300  # sí esperó
    assert len(congelado.enemies) > 2
    assert [e.position for e in congelado.enemies] == [
        e.position for e in suelto.enemies
    ]
    assert congelado.rng.getstate() == suelto.rng.getstate()


def test_mundo_con_otro_tempo_se_rechaza() -> None:
    # Negativo: la grilla de la música y el reloj del director tienen que ir al mismo
    # tempo, o los drops no caerían en el golpe.
    otro = replace(BALANCE, director=replace(BALANCE.director, bpm=120.0))
    with pytest.raises(ValueError, match="bpm"):
        Sequencer(1).step(World(otro, random.Random(1)))


def test_sin_reinicio_no_espera() -> None:
    # Negativo: sin `start_game` pendiente, la escena no frena al mundo.
    sequencer = Sequencer(1)
    tocar(sequencer, mundo(armed=False), 200)
    assert not sequencer.waiting_for_bar


def test_morir_en_la_subida_corta_su_riser() -> None:
    # El riser de la subida dura 4 compases (~7,7 s). Si el jugador muere a mitad, no
    # puede seguir subiendo hacia un drop que no llega, encima de la pantalla de muerte
    # y del inicio de la partida siguiente. Se mira la mezcla por dentro: sin escuchar,
    # es la única forma de saber qué sigue sonando.
    sequencer = Sequencer(1)
    world = World(TEMA_CORTO, random.Random(1))
    tocar(sequencer, world, 150)
    riser = sounds.riser(PHRASE_BARS * sequencer.grid.bar_seconds)
    assert any(voz.samples is riser for voz in sequencer._voices)
    world.enemies = [Enemy(QUIETO, Vector2(25, 0))]
    tocar(sequencer, world, 2)
    assert world.game_over
    assert not any(voz.samples is riser for voz in sequencer._voices)


def test_musica_apagada_misma_partida() -> None:
    # Negativo (ADR 0022 y 0025): la música lee al mundo, pero no lo cambia. Con una
    # intro que compra rápido, en 200 pasos ya aparecieron varios enemigos.
    intro = replace(BALANCE.director.sections[0], budget_start=8.0, budget_end=8.0)
    balance = replace(BALANCE, director=replace(BALANCE.director, sections=(intro,)))
    con, sin = World(balance, random.Random(3)), World(balance, random.Random(3))
    sequencer = Sequencer(3)
    for _ in range(200):
        con.update(pilot_intent(con.steps))
        sequencer.step(con)
        sin.update(pilot_intent(sin.steps))
        assert [e.position for e in con.enemies] == [e.position for e in sin.enemies]
    assert len(con.enemies) > 2
    assert con.rng.getstate() == sin.rng.getstate()


def test_mundo_muerto_sigue_sonando_con_un_solo_impacto() -> None:
    # La arista 1 queda dentro del radio del jugador: muere en el primer paso.
    sequencer = Sequencer(1)
    world = mundo(Enemy(QUIETO, Vector2(25, 0)))
    tocar(sequencer, world, 1)
    assert world.game_over
    listos = len(sequencer.ready)
    tocar(sequencer, world, 90)
    assert len(sequencer.ready) > listos
    impactos = [d for d in sequencer.decisions if "impact" in d.cues]
    assert len(impactos) == 1


def test_los_eventos_del_paso_fatal_suenan_una_sola_vez() -> None:
    # Con la partida perdida, la escena no vuelve a llamar a `update`, así que
    # `world.events` se queda con los eventos del paso fatal. Si en ese paso una bala
    # golpeó, el rim tiene que sonar una vez, no en cada paso de la pantalla de muerte.
    enemy = Enemy(QUIETO, Vector2(25, 0))
    world = mundo(enemy)
    sequencer = Sequencer(1)
    world.update(Vector2())
    assert world.game_over
    world.events += [Hit(enemy, 1), Death(enemy)]  # como si el paso fatal los dejara
    sequencer.step(world)
    tocar(sequencer, world, 120)
    assert sum(d.rims for d in sequencer.decisions) == 1
    assert sum(d.death for d in sequencer.decisions) == 1


def test_un_golpe_de_la_partida_anterior_no_suena_en_la_nueva() -> None:
    # El golpe queda pendiente al final de un paso; si en el paso siguiente ya hay otro
    # mundo (el jugador reinició), es de la partida anterior y no suena.
    enemy = Enemy(QUIETO, Vector2(300, 0))
    viejo = mundo(enemy, armed=False)
    sequencer = Sequencer(1)
    viejo.update(Vector2())
    viejo.events += [Hit(enemy, 1), Death(enemy)]
    sequencer.step(viejo)
    tocar(sequencer, mundo(armed=False), 60)
    assert sum(d.rims for d in sequencer.decisions) == 0
    assert not any(d.death for d in sequencer.decisions)


def test_un_mundo_nuevo_vuelve_a_la_calma_con_un_impacto() -> None:
    sequencer = Sequencer(1)
    tocar(sequencer, mundo(armed=False), 30)
    tocar(sequencer, mundo(armed=False), 30)
    impactos = [d for d in sequencer.decisions if "impact" in d.cues]
    assert len(impactos) == 1


# --- La armonía que suena, para la música de la mano ---


@pytest.mark.parametrize("pasos", [1, 200, 700])
def test_la_armonia_es_la_del_acorde_que_suena(pasos: int) -> None:
    # 700 pasos son unos 6 compases: pasa por más de un acorde.
    sequencer = Sequencer(4)
    tocar(sequencer, mundo(armed=False), pasos)
    variation, bar = sequencer.harmony
    assert variation == variation_for(4)
    assert chord_at(bar, variation) == sequencer.decisions[-1].chord


def test_sin_tocar_la_armonia_parte_en_el_primer_compas() -> None:
    # Borde: antes del primer paso no hay acorde decidido.
    variation, bar = Sequencer(4).harmony
    assert (variation, bar) == (variation_for(4), 0)
