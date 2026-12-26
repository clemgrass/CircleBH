---
estado: propuesto
fecha: 2026-12-26
---

# El dibujo va con vsync e interpola entre dos pasos

Reemplaza la parte "Tiempo" del ADR 0005 en cómo se mide y se dibuja. La lógica sigue igual, en pasos fijos de 1/60 s.

## Contexto y problema

Al moverse rápido, los ejes se ven repetidos (#35). El diagnóstico del issue midió la causa: `clock.tick(60)` espera 16 ms enteros, así que dibuja a 62,5 fps contra 60 pasos por segundo. Cerca del 3,5 % de los cuadros repite la posición anterior.

## Opciones consideradas

- A: vsync, tiempo real con `perf_counter` e interpolación
- B: solo vsync
- C: dejarlo como está

## Resultado de la decisión

**A.**

- `set_mode(..., vsync=1)`, y si falla, sin vsync.
- El tiempo real sale de `time.perf_counter()`, no de los milisegundos enteros de `Clock.tick`.
- El dibujo usa `p = anterior + α·(actual − anterior)`, con `α` lo que sobra en el acumulador. El giro va igual, `θ = θ₋ + α·(θ₊ − θ₋)`.
- **Mientras el mundo frena o arranca** por la mano, `α` sale de lo que lleva recorrido la rampa, no del reloj: la cámara lenta también se ve continua, y nada retrocede.
- Con el jugador muerto y en las capturas, cada cosa va donde está (`α = 1`).
- `clock.tick(MAX_FPS)` queda como freno, por si un driver acepta vsync y no lo cumple.

### Consecuencias

- Bueno: el movimiento es continuo a cualquier frecuencia de monitor. Medido con el jugador a velocidad constante y el tiempo de cada cuadro con ±2 % de ruido (2026-12-26):

  | Ritmo de los cuadros | Repetidos antes | Repetidos ahora |
  |---|---|---|
  | 62,5 fps, el `tick(60)` de antes | 4,0 % | 0 % |
  | 59,98 Hz | 1,4 % | 0 % |
  | 144 Hz | 58,3 % | 0 % |

- Malo: se ve hasta un paso (16,7 ms) más tarde.
- Malo: todo lo que se mueve en `world/` tiene que guardar dónde estaba antes del paso.

### Confirmación

- Tests del reloj: `α` queda siempre en `[0, 1)`, y lo dibujado nunca retrocede en el frenado ni en el arranque.
- `test_previous_es_donde_estaba_antes_del_paso` recorre dos secciones y revisa el `previous` de todo lo que se mueve.
- Las capturas se dibujan con `α = 1`, así que no cambian.
- **Sin verificar:** cómo se ve en un monitor real. Lo dice la prueba manual.

## Más información

- El script y las mediciones están en el #35.
