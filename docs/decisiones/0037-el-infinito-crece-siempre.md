---
estado: propuesto
fecha: 2026-12-26
---

# El infinito crece siempre, y sus enemigos sienten el peligro en vivo

Reemplaza las decisiones 20 y 74 de la spec de la 0.2.0 (los topes de los tres multiplicadores y el peligro de nacimiento). Amplía el ADR 0025.

## Contexto y problema

El ADR 0030 decidió que el infinito tiene que crecer siempre, y midió que queda plano desde los 70 s: se llenan el tope de cuerpos y los tres multiplicadores. Además, un enemigo guarda el peligro con que nació. Con el tope lleno, los que ya están no se vuelven más peligrosos.

## Factores de decisión

- Que el riesgo suba en todo momento.
- Que siga siendo justo: un perseguidor no puede ser siempre más rápido que tú.
- Que no dependa del computador: `max_alive` queda como regla de juego.

## Opciones consideradas

- A: la velocidad se acerca a su tope sin llegar, y la cadencia y los lados crecen sin tope
- B: subir los topes
- C: que `max_alive` crezca con el tiempo (no discutida)

Y para quién vale: D, los que nacen, o E, todos, en vivo.

## Resultado de la decisión

**A y E.** Con `ℓ = log₂(1 + E/B₀)`, el nivel de siempre:

- **Velocidad:** `1 + (tope − 1)·(1 − 2^(−step·ℓ))`. Crece siempre y nunca llega al tope.
- **Cadencia y lados:** `1 + step·ℓ`, sin tope.
- **En vivo:** el peligro del mundo es el del infinito por el de los precios (ADR 0029), y todos los enemigos lo leen en cada paso.

### Consecuencias

- Bueno: en cualquier momento, el infinito es más difícil que antes.
- Bueno: hay una sola regla para el peligro, la misma de los precios.
- Malo: con cadencia muy alta, lo que manda son las balas. Alguien puede preferir un final por velocidad.

### Confirmación

- Un test de Hypothesis comprueba que, con más excedente, los tres multiplicadores son mayores, y que la velocidad queda bajo su tope.
- Un test comprueba que un enemigo ya vivo acelera cuando sube el peligro.
- `tools/medir_balance.py` reporta el riesgo del infinito por tramo.

## Pros y contras de las opciones

### B: subir los topes
- Bueno: solo cambia un número.
- Malo: vuelve a quedar plano, más tarde.

### C: más cuerpos
- Bueno: se ve más.
- Malo: el costo por paso crece con los cuerpos, y el juego dependería del computador.
