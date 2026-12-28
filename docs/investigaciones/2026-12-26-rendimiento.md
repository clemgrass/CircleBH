# Investigación: dónde se va el tiempo, y con qué mirarlo

Issues #42 (la optimización del juego), #84 (los profilers) y #67 (los cortes de la música). Fecha: 2026-12-26.

Cada fuente lleva su URL y la fecha de consulta. Lo marcado **(no verificado)** no se probó en este equipo.

## En corto

- El juego cabe en su cuadro de 16,6 ms (ADR 0006). El enjambre de 300 hexágonos no cabía: pasó de 17,3 a 13,0 ms de media.
- Los cortes de la música eran síntesis a mitad de partida: un acorde nuevo costaba de 38 a 50 ms. Ahora se prepara de a un sonido por paso.
- Para mirar adentro basta `cProfile`. No se propone ninguna dependencia nueva.
- La versión final no tiene topes de rendimiento ([ADR 0040](../decisiones/0040-sin-topes-de-rendimiento.md), propuesto).

## Cómo se midió

- **Equipo:** Linux, 8 núcleos, Python 3.14.10 y pygame-ce 2.5.8, sin ventana.
- **Milisegundos absolutos:** `uv run poe benchmark`, con la máquina casi libre.
- **Antes y después:** las dos versiones a la vez, con tiempo de CPU (`time.process_time`) y dos corridas, para que el ruido de la máquina les toque igual. Esas corridas fueron con la máquina cargada: valen las razones, no los números.

## Qué costaba, y qué se hizo

| Parte | Qué mostró el perfil | Cambio | Antes → después |
|---|---|---|---|
| El enjambre | cada par se calculaba dos veces, y el corte, en cada llamada | la tercera ley: cada par una vez, en `swarm.neighbor_forces`; el corte queda en caché | paso del infinito: −25 a −27 % |
| La grilla | cada par de celdas se miraba desde los dos lados | se revisa la mitad de las vecinas | incluido arriba |
| La red de seguridad | celdas de 150 para cuerpos de 48 | la celda mide el mayor diámetro | incluido arriba |
| El dibujo | un seno y un coseno por punto | uno por enemigo (`lines_to_world`) | −8 a −12 % |
| La música, el pico | `stab` sintetizaba el acorde entero en el paso en que sonaba | notas filtradas en caché, y `_prepare` adelanta un sonido por paso | 71 a 108 ms → 23 a 26 ms |
| La música, la media | los filtros se recalculaban en cada muestra | cada 16 muestras (0,36 ms) | −11 a −19 % |

Con `poe benchmark` (600 pasos), el enjambre pasó de 17,34 a 12,97 ms, y el infinito, de 5,97 a 4,65 ms.

**Nada de esto cambia la partida.** Los golpes de la demo grabados (`GOLPES_DE_LA_DEMO`) siguen idénticos, y un test compara las fuerzas con la suma de todos contra todos.

## Lo que se miró y no se hizo

- **La ley de cargas a 30 Hz, o listas de Verlet.** Cambian la partida o suman estado. No hacen falta: el paso ya cabe.
- **`numpy`.** `world/` usa solo `Vector2` (ADR 0003 y 0016), y sumaría peso al ejecutable. Con unos 90 cuerpos por paso, pasar los datos ida y vuelta se come buena parte de la ganancia **(no verificado)**.
- **Un paso que no cabe:** el acumulador (ADR 0005) hace que la partida corra más lenta, pero igual en todo computador. Basta.

## Profilers para este juego (#84)

| Herramienta | Python 3.14 | Qué muestra | Probada aquí |
|---|---|---|---|
| `cProfile` | viene incluida | cuántas llamadas y cuánto tarda cada función | sí: de aquí sale la tabla de arriba |
| `perf` + `python -X perf` | viene incluida (Linux) | muestreo, también dentro de SDL | no se pudo: `perf` 7.2 está instalado, pero la sesión donde se probó no deja abrir eventos (`Failure to open any events for recording`) |
| py-spy 0.4.4 (2026-11-19) | su README de la 0.4.2 lo lista | muestreo desde afuera, sin frenar la partida | **(no verificado)** |
| Scalene 2.4.0 (2026-10-23) | trae rueda para 3.14 | CPU y memoria por línea | **(no verificado)** |
| pyinstrument 5.1.4 (2026-11-27) | trae rueda para 3.14 | árbol de llamadas por muestreo | **(no verificado)** |
| line_profiler 5.1.0 (2026-10-18) | trae rueda para 3.14 | tiempo por línea de lo que marcas | **(no verificado)** |

Las externas no se probaron porque instalar paquetes lo decide y lo hace el autor (`AGENTS.md`). Por eso #84 queda abierto: pide cada candidato probado.

**Recomendación:**
- **Para el paso de `world`:** `cProfile`. Es exacto en cuántas llamadas hay, que es lo que mostró los tres problemas del enjambre. Exagera el costo de las funciones muy cortas, así que lo que diga se confirma con `poe benchmark`.
- **Para el cuadro completo, con ventana:** py-spy, si alguna vez hace falta. No toca el proceso, y mira también lo que pasa mientras `flip()` espera.

## Fuentes

- https://pypi.org/pypi/py-spy/json, https://pypi.org/pypi/scalene/json, https://pypi.org/pypi/pyinstrument/json y https://pypi.org/pypi/line-profiler/json (2026-12-26): versiones, fechas y ruedas.
- https://docs.rs/crate/py-spy/0.4.2/source/README.md (2026-12-26): las versiones de Python que perfila py-spy. Leído en el resultado de una búsqueda, no en la página.
