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
- El dibujo usa `p = anterior + α·(actual − anterior)`, con `α` lo que sobra en el acumulador. Un mundo detenido se dibuja con `α = 1`.
- `clock.tick(MAX_FPS)` queda como freno, por si un driver acepta vsync y no lo cumple.

### Consecuencias

- Bueno: el movimiento es continuo a cualquier frecuencia de monitor.
- Malo: se ve hasta un paso (16,7 ms) más tarde.
- Malo: el giro no se interpola. El error es de a lo más `ω/60`, unos 1,4° en el cuadrado.

### Confirmación

- Tests del reloj: `α` queda siempre en `[0, 1)`.
- Las capturas se dibujan con `α = 1`, así que no cambian.
- **Sin verificar:** cómo se ve en un monitor real. Lo dice la prueba manual.

## Más información

- El script y las mediciones están en el #35.
