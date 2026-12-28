---
estado: propuesto
fecha: 2026-12-26
---

# El balance del tema: un piloto que rodea, un drop que se apura y siempre un arma que apunta

Amplía los ADR 0025, 0029 y 0030. Aplica el 0030 por primera vez al tema completo (#113).

## Contexto y problema

El ADR 0030 decidió cómo se mide el balance y dejó abiertos los números. Al medir el tema entero aparecieron tres problemas que no eran números:

- **El piloto P1 no jugaba como alguien que conoce el juego.** Mantenía a todos en el borde de la pantalla, corría delante de las balas del jefe sin fin y huía en línea recta. Un herido que no gira solo recibe golpes desde ciertos ángulos (decisión 18 de la 0.1.0), así que nunca lo terminaba.
- **Un drop podía no terminar nunca.** Un perseguidor va a la mitad de tu rapidez. Con un arma floja, ni él te alcanza ni tú lo matas.
- **Una tarjeta podía arruinar la partida.** Con "Girar cada disparo" en tu única arma, ya nada apunta.

## Factores de decisión

- La meta del ADR 0030: la mayoría de las partidas bien jugadas llega al jefe, y el riesgo sube en las subidas, tiene su pico en los drops y baja en el respiro.
- No tocar la decisión 18: buscarle el ángulo a un herido es la mecánica.
- Que ningún momento del tema sea esperar.

## Opciones consideradas

Para el drop que no termina:
- A: el peligro sube cuando la oleada se alarga
- B: el tema sigue aunque queden enemigos
- C: el arma apunta a las líneas que quedan, y no al centro
- D: nada, y confiar en los números (no discutida)

Para la tarjeta que deja sin puntería:
- E: ofrecerla solo si otra arma sigue apuntando
- F: compensarla con un regalo más grande

## Resultado de la decisión

**A y E, y P1 aprende a rodear.**

- **El apuro:** una oleada tiene `overtime.patience` compases. Después, el peligro sube un nivel cada `overtime.rise`, con la misma escala del infinito (ADR 0037). Al limpiarla vuelve a lo normal. Vale también para el jefe.
- **Siempre queda un arma que apunta:** una tarjeta que deja a un arma sin apuntar no se ofrece si es la única que apunta.
- **P1 da un paso al lado.** Cada peligro lo empuja desde el punto de su camino que pasa más cerca, y la bala que no alcanza a llegar no lo empuja.
- **P1 rodea.** Con el peligro a raya da la vuelta al enemigo más cercano, y con aire huye en curva. Sin eso quedaba en un mínimo local: la experiencia detrás de los perseguidores lo hacía ir y volver por la misma línea.
- **P1 deja acercarse más** (`REACH`, 170 en vez de 250), porque a 250 las armas curvas no llegaban a nadie.

Los números están en el balance. Los que más cambiaron:

| | Antes | Ahora | Por qué |
|---|---|---|---|
| Espera entre disparos | 0,6 s | 0,35 s | El arma quitaba menos líneas de las que entraban |
| Rapidez del punto | 300 | 450 | Acertarle a un blanco que se mueve |
| Radio del punto | 0 | 6 | Un tercio de los tiros iba a heridos de una línea |
| Experiencia del nivel `n` | `6·n^1,5` | `1,5·n^1,1` | Mejoras seguidas al inicio |
| Drop 1 y drop 2 | 30 y 50 | 13 y 24 | Pocas partidas pasaban del drop 1 |
| El jefe | 4 capas, 90 líneas | 5 capas, 300 líneas | Las mejores armas lo botaban en 3 compases |

### Lo medido

126 semillas por σ, hasta 300 s cada una, el 2026-12-26 (balance `340c7dd7f8ad`, código `8a764d864cbe`). `h` son las muertes por minuto.

| Sección | Llega, σ 0,2 | `h`, σ 0,2 | Llega, σ 0,5 | `h`, σ 0,5 |
|---|---|---|---|---|
| intro | 100 % | 0,00 | 100 % | 0,00 |
| subida | 100 % | 0,06 | 100 % | 0,02 |
| drop 1 | 95 % | 0,18 | 98 % | 0,39 |
| respiro | 86 % | 0,00 | 80 % | 0,01 |
| subida 2 | 86 % | 0,05 | 79 % | 0,10 |
| drop 2 | 83 % | 0,64 | 75 % | 0,59 |
| jefe | **60 %** | 0,76 | **57 %** | 0,58 |

- **Se cumple la meta:** la mayoría llega al jefe, y el drop 2 es más peligroso que el drop 1.
- **El jefe no es claramente más peligroso que el drop 2.** Con σ 0,2 lo es, y con σ 0,5 empatan.
- **42 partidas no alcanzaban para decidir.** Las primeras 42 dieron 48 % y 55 %, con un error de unos 8 puntos. Se agrandó la muestra, con la regla fijada antes de mirar: publicar lo que diera, y ajustar si σ 0,2 quedaba bajo 50 %. Con 126, el error es de unos 4 puntos.
- **La habilidad se nota recién con mucho error.** Con σ 1,2 llegó al jefe el 7 %, medido con el drop 2 en 28. Entre 0,2 y 0,5 no hay diferencia clara.
- **Quedan partidas largas.** En 2 de 126, con σ 0,2, el drop 1 seguía sin limpiar a los 300 s. Las que se identificaron tenían tarjetas que se anulan entre sí, como cargar el punto y anclarlo al jugador. Alguien que elige sus tarjetas lo evita; P1 no.

- **El apuro es una garantía, no lo que arregló los drops.** Con el arma del inicio y 12 semillas, los drops se limpian casi igual con él y sin él (20 y 44 compases el peor, contra 20 y 32). Los arregló que el piloto rodee. Donde sí pesa es en el jefe: con el arma del inicio mueren los 12, y sin apuro, 8.

### Consecuencias

- Bueno: ninguna oleada se puede alargar sin riesgo.
- Bueno: el jefe gana un apuro final sin una regla aparte.
- Malo: es una regla más, y el piloto casi no la necesita en los drops. Si jugando tampoco se nota, sale.
- Malo: la meta se afinó contra un bot. Falta calibrar σ con partidas grabadas (ADR 0030), y ahí los números pueden cambiar.
- Malo: P1 elige las tarjetas al azar. Alguien que las elige bien llega más lejos.
- Malo: tres constantes más en el piloto (`AIR`, `SIGHT`, `AROUND_WEIGHT`), afinadas a ojo.

### Confirmación

- Tests del director: el peligro sube con el atraso, no sube antes de la paciencia y vuelve a lo normal al limpiar.
- Tests de las tarjetas: con una sola arma que apunta, no se ofrece dejar de apuntar.
- `test_ninguna_oleada_queda_pegada`, de `simulacion`: con el arma del inicio, cada oleada se limpia o termina la partida antes de 64 compases.
- Tests del piloto: no corre delante de una bala, rodea y da la vuelta al que le tapa la experiencia.
- `uv run python tools/medir_balance.py --semillas 126 --sigmas 0.2 0.5 --segundos 300` repite la medición. Tarda unos 20 minutos; con 42 semillas son 6, pero solo sirve para cambios grandes.

## Pros y contras de las opciones

### B: el tema sigue
- Bueno: es lo más simple.
- Malo: contradice el ADR 0025. El drop se termina limpiándolo, y la música espera eso.

### C: apuntar a lo que queda
- Bueno: todo tiro daría en el blanco.
- Malo: quita la decisión 18. No habría que moverse para encontrar el ángulo.

### D: nada
- Bueno: ninguna regla nueva.
- Malo: con cualquier número queda alguna combinación que no termina.

### F: un regalo más grande
- Bueno: la tarjeta sigue disponible siempre.
- Malo: ningún regalo compensa no acertar. Probado con 30 % menos enemigos: el primer drop seguía sin terminar.
