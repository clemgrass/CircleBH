# Lo que se siente al jugar

Aquí queda anotado qué se sintió en cada partida de prueba, para compararlo entre versiones ([ADR 0030](../decisiones/0030-balance-medido-por-tema.md)). La ficha dice **qué** sentiste. El **porqué** sale de las medidas, con `tools/medir_balance.py`.

## Una partida (S1 y S2)

1. Juega con `uv run circlebh --record`: así tu partida también se puede medir.
2. Al terminar, crea la ficha con la semilla de la pantalla final: `uv run python tools/ficha.py SEMILLA`.
3. Complétala al tiro. Toma un minuto, y lo que se recuerda después ya es otra cosa.

La ficha queda en esta carpeta, con la fecha y la semilla en el nombre. Las secciones salen del balance, así que calzan con el tema que jugaste.

## Un cambio de balance (S3)

Si un PR cambia el balance, su prueba manual lleva un A/B: juegas **la misma semilla** antes y después, y dices cuál se sintió mejor y por qué. Una ficha por cada una.

## Las seis preguntas

Son seis de las catorce de la versión *in-game* del Game Experience Questionnaire: las dos de flow, las dos de tensión y las dos de desafío. El puntaje de cada una es el promedio de sus dos preguntas.

| | Nº | Original | Traducción |
|---|---|---|---|
| Flow | 5 | I forgot everything around me | Me olvidé de todo lo que me rodeaba |
| Flow | 10 | I felt completely absorbed | El juego me absorbió por completo |
| Tensión | 6 | I felt frustrated | Sentí frustración |
| Tensión | 8 | I felt irritable | Sentí irritación |
| Desafío | 12 | I felt challenged | Sentí un desafío |
| Desafío | 13 | I had to put a lot of effort into it | Tuve que esforzarme mucho |

La escala es la del cuestionario: 0 nada (*not at all*), 1 un poco (*slightly*), 2 más o menos (*moderately*), 3 bastante (*fairly*) y 4 muchísimo (*extremely*).

- **La traducción no es oficial**, así que estos puntajes no se comparan con los de otros estudios. Sirven para comparar una versión del juego con otra.
- **Son citas de una obra con derechos de sus autores.** Se copian solo estas seis, con su fuente. El cuestionario entero está en el enlace.

**Fuente:** IJsselsteijn, W. A., de Kort, Y. A. W. y Poels, K. (2013). *The Game Experience Questionnaire*. Technische Universiteit Eindhoven, páginas 6 y 9. <https://pure.tue.nl/ws/files/21666907/Game_Experience_Questionnaire_English.pdf> (leído el 2026-12-26).
