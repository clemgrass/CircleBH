---
estado: propuesto
fecha: 2026-12-26
---

# Sin topes de rendimiento: `max_alive` es una regla del juego

Amplía los ADR 0006 y 0025. Reemplaza el criterio de la decisión 73 de la spec de la 0.2.0, que elegía `max_alive` con un benchmark.

## Contexto y problema

El tope de cuerpos del infinito salía de lo que aguantaba un computador. El autor decidió que la experiencia no puede depender de eso (#42, 2026-11-24), y el ADR 0029 ya dice que las mejoras no tienen tope. Falta decir qué pasa con los topes que quedan y con qué criterio se eligen.

## Factores de decisión

- La misma semilla y las mismas elecciones dan la misma partida en cualquier computador.
- Que un número del balance se pueda discutir jugando, sin un benchmark al lado.
- Que siga cabiendo en 16,6 ms por paso.

## Opciones consideradas

- A: `max_alive` queda como regla del juego, y el rendimiento se resuelve optimizando
- B: quitar `max_alive`
- C: un tope según el computador (no discutida)

## Resultado de la decisión

**A.** Ningún número del balance se elige por rendimiento. `max_alive` se elige por lo que hace interesante al infinito: que haya siempre por dónde escapar. Si una combinación no cabe en el cuadro, el arreglo es optimizar.

Si un paso no cabe, el acumulador (ADR 0005) hace que la partida corra más lenta, pero igual. No se saltan pasos.

### Consecuencias

- Bueno: el balance se discute jugando.
- Bueno: la partida es la misma en todos lados.
- Malo: en un computador muy lento, una partida larga puede ir en cámara lenta.

### Confirmación

- `uv run poe benchmark` mide el peor caso del mazo del infinito, con el peligro de una partida larga (`infinito-tarde`), y falla si la media pasa de 16,6 ms.
- `GOLPES_DE_LA_DEMO` comprueba que optimizar no cambia la partida.

## Pros y contras de las opciones

### B: quitar `max_alive`
- Bueno: una regla menos.
- Malo: con el plano lleno no hay por dónde pasar. La partida deja de ser difícil y pasa a ser imposible.

### C: un tope según el computador
- Bueno: siempre fluido.
- Malo: dos personas con la misma semilla juegan partidas distintas, y los récords no se pueden comparar.
