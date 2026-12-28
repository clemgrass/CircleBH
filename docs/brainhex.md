# A quién entretiene cada parte del juego

Una tabla viva ([ADR 0035](decisiones/0035-brainhex-como-lente.md)). Cada feature que cambia cómo se juega suma una fila: a quién sirve, qué se ajustó por preguntarlo y cómo se comprueba.

BrainHex es una lente: dice qué preguntar, no si el juego entretiene. Eso lo dicen tus partidas y la ficha de [`docs/sensacion/`](sensacion/README.md).

## Los siete tipos y su pregunta

Las definiciones salen de resúmenes, no del texto completo del estudio (consultado el 2026-12-26; las fuentes están en el ADR 0035).

| Tipo | Qué busca | La pregunta que le hago a una feature |
|---|---|---|
| **Seeker** | descubrir | ¿Hay algo aquí que todavía no vi? |
| **Survivor** | la tensión de escapar | ¿Siento que casi me alcanzan, y por qué me salvé? |
| **Daredevil** | el riesgo | ¿Puedo apostar más de lo necesario? |
| **Mastermind** | resolver y planear | ¿Mi decisión cambia lo que viene, y puedo preverlo? |
| **Conqueror** | vencer algo difícil | ¿Hay algo que me ganó y que quiero volver a enfrentar? |
| **Socialiser** | los demás | ¿Tengo algo que mostrarle a otra persona? |
| **Achiever** | completar | ¿Sé qué me falta y cuánto llevo? |

## La versión 1.0.0

| Feature | Para quién | Qué se ajustó por preguntarlo | Cómo se comprueba |
|---|---|---|---|
| Los anillos (#107) | Survivor | Un golpe quita un anillo y te da un respiro, en vez de terminar la partida. La tensión queda en el último. | `test_rings.py`; hito "Por un pelo" |
| El reventón (#108) | Survivor, Daredevil | Perder un anillo pasa a ser una salida: borra balas y empuja. | `test_rings.py` |
| Los precios (#110) | Daredevil, Mastermind | El reverso de la tarjeta dice el precio antes de elegir: es una apuesta, no una trampa. | `test_prices.py`; hitos "La apuesta" y "Doble o nada" |
| El catálogo de mejoras (#127) | Mastermind, Seeker | Ninguna tarjeta es solo mala: las que quitan daño traen un regalo. El arma es una función que se compone. | `test_cards.py`; hitos "Cuatro funciones" y "Función compuesta" |
| El jefe | Conqueror | Se pierde por no esquivar, no por quedarse sin tiempo. Cada capa cambia el ataque y avisa antes. | `test_boss.py`; hitos "Hasta el centro" y "Sin un rasguño" |
| El infinito que crece (#114) | Conqueror, Daredevil | Nunca se estabiliza: siempre hay un segundo más que ganar. | `test_danger.py`; hito "t → ∞" |
| El arranque suave (#124) | Survivor | Volver de una mano no te mata: alcanzas a leer el plano. | `test_game.py` |
| Las coordenadas y la cuadrícula | Seeker | El plano es infinito y se nota. Dos hitos ocultos premian alejarse y volver. | capturas; hitos "Lejos del origen" y "De vuelta en (0, 0)" |
| El cuaderno | Achiever, Seeker | Lo que falta se ve como un `?`, sin decir qué es. | `test_progress.py`; hitos de colección |
| La pantalla final | Achiever, Conqueror | Dice qué récord batiste y qué hitos ganaste en esta partida. | `test_progress.py` y capturas |
| La semilla en el menú | Socialiser | Se copia al terminar y se pega en el menú: "¿llegas más lejos que yo en esta?". | `tools/recorrido.py`; hito "La misma partida" |
| La partida grabada (#111) | Socialiser, Mastermind | Una derrota se puede volver a ver, paso a paso. | `test_replay.py` |
| El reverso que se lee | Mastermind | Una fórmula larga se parte en líneas, y lo que suma la tarjeta va subrayado: ves qué cambia antes de elegir. | capturas del escenario `reverso` |
| El balance del tema (#113) | todos | Mejoras más seguidas al inicio, y la mitad de las partidas bien jugadas llega al jefe. | [ADR 0041](decisiones/0041-el-balance-del-tema.md) |

## Lo que queda corto

- **Socialiser:** es de una persona y no guarda nada en línea. Lo suyo es compartir la semilla, a propósito.
- **Seeker:** hay un solo tema. Lo nuevo por descubrir se acaba en unas horas, hasta que haya más temas.
