---
estado: propuesto
fecha: 2026-12-26
---

# Cada feature se revisa con BrainHex

## Contexto y problema

El autor pidió usar BrainHex cada vez que se agrega una feature, para que el juego entretenga a sus distintos tipos de jugador (2026-12-26). Hay que decidir cómo se usa sin que sea un trámite.

BrainHex propone siete arquetipos: Seeker, Survivor, Daredevil, Mastermind, Conqueror, Socialiser y Achiever.

## Factores de decisión

- Que cambie decisiones, y no solo las etiquete.
- Que no agregue contenido fuera del MVP.
- Que sea honesto con lo que el modelo puede decir.

## Opciones consideradas

- A: una tabla viva, con la pregunta de cada tipo y qué cambió en la feature por hacerla
- B: elegir dos o tres tipos y diseñar solo para ellos
- C: el modelo de cinco rasgos que propusieron después Tondello y otros (no discutida)

## Resultado de la decisión

**A.** La tabla vive en `docs/brainhex.md`. Cada feature que cambia cómo se juega suma una fila con a quién sirve, qué se ajustó por eso y cómo se comprueba.

- **Es una lente, no una medida.** Dice qué preguntar, no si el juego entretiene. Eso lo dicen las partidas y la ficha del ADR 0030.
- **Ninguna feature tiene que servir a los siete.** El juego completo sí tiene que darle algo a cada uno.
- **El Socialiser queda parcial a propósito:** el juego es de una persona y no guarda nada en línea. Lo suyo es compartir la semilla.

### Consecuencias

- Bueno: obliga a mirar a quien no juega como el autor.
- Malo: el modelo tiene una validación débil. Dos estudios independientes encontraron problemas en sus propiedades psicométricas.
- Malo: es una tabla más que mantener.

### Confirmación

- `docs/brainhex.md` tiene al menos una feature para cada tipo.
- Un PR que cambia cómo se juega toca esa tabla.

## Más información

Consultado el 2026-12-26:
- Nacke, Bateman y Mandryk, "BrainHex: A neurobiological gamer typology survey", *Entertainment Computing* 5(1), 2014: https://www.sciencedirect.com/science/article/abs/pii/S1875952113000086. **Solo se leyó el resumen.** Las definiciones de `docs/brainhex.md` salen de resúmenes de buscador, no del texto completo: Springer respondió 503 y CORE, 403.
- Busch et al., "Player Type Models: Towards Empirical Validation", CHI 2016: https://pure.fh-ooe.at/en/publications/player-type-models-towards-empirical-validation/ (n = 592 y n = 243; solo el resumen).
