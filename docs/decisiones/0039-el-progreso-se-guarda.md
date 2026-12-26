---
estado: propuesto
fecha: 2026-12-26
---

# El progreso se guarda en un archivo local, y solo cuenta lo que pasó

## Contexto y problema

Al cerrar el juego se perdía todo: no había récord que batir ni nada que completar. La revisión con BrainHex (ADR 0035) mostró que Achiever, Conqueror y Seeker quedaban sin nada fuera de una partida.

## Opciones consideradas

- A: un JSON local con récords, lo visto y los hitos
- B: mejoras permanentes que se compran entre partidas
- C: no guardar nada

## Resultado de la decisión

**A.**

- Vive en la carpeta que da `pygame.system.get_pref_path`, no en el paquete.
- **No cambia las reglas.** Nada de lo guardado hace más fuerte al jugador, así que una semilla sigue dando la misma partida.
- Se llena leyendo los eventos del mundo, como la medición (ADR 0030).
- Un archivo roto o de otra versión no impide jugar: se empieza de cero y el viejo queda como `.roto`.
- Si el archivo no se puede leer ni apartar, o no hay carpeta, se juega sin guardar. Así nunca se pisa lo que no se pudo leer.
- La demo y las capturas no leen ni escriben.

### Consecuencias

- Bueno: hay algo que completar sin tocar el balance.
- Malo: el juego escribe fuera de su carpeta por primera vez.

### Confirmación

- Tests con una carpeta temporal: guardar y leer, un archivo roto, uno sin permiso de lectura y la demo que no escribe.

## Pros y contras de las opciones

### B: mejoras permanentes
- Bueno: es común en el género.
- Malo: el balance por tema (ADR 0030) dejaría de poder medirse, y la misma semilla ya no sería la misma partida.
