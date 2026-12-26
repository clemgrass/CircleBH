---
estado: propuesto
fecha: 2026-12-26
---

# El jefe es un polígono de capas que se quiebran y dispara al ritmo

Amplía el ADR 0025 (el jefe es una sección `wave`) y el 0027 (las figuras).

## Contexto y problema

El diseño pide un jefe al terminar el drop 2: un polígono enorme de unos 100 lados con otros adentro, que se rompe de a poco. Al romper una capa queda expuesta la siguiente, y los números tienen que ser fáciles de cambiar. Falta decidir cómo se describe, cuándo se rompe una capa y cómo ataca.

## Factores de decisión

- Que use lo que ya existe: líneas como vida, balas que pasan por los huecos, giro.
- Que no se convierta en perseguir la última línea de un polígono de 40.
- Que todo ataque se avise (diseño, "todos son justos").
- Que el jefe hable el mismo idioma matemático que tus armas.

## Opciones consideradas

Cuándo cae una capa:
- A: cuando pierde todas sus líneas
- B: cuando le quedan pocas, y el resto se quiebra
- C: vida aparte de las líneas (no discutida)

Cómo ataca:
- D: con los operadores de las armas, sobre el ritmo del compás
- E: con patrones escritos a mano, uno por fase

## Resultado de la decisión

**B y D.**

- **La figura `nested`** es una lista de capas, de afuera hacia adentro. Cada una trae sus lados, su escala y `holds`, la fracción de líneas con que ya no se sostiene.
- **Al llegar a `holds · lados`, la capa se quiebra:** caen sus demás líneas y salen los enemigos que diga la capa. Nada protege a las de adentro: una bala que pasa por un hueco les pega.
- **Una capa quebrada no vuelve.** Un regenerador cura solo las que siguen en pie.
- **El ataque `barrage`** tiene una fase por capa quebrada. Cada fase dispara `Cₙ` puntos en los golpes de `E(k, 16)`, gira entre un golpe y otro y puede reflejarse. Calla unos compases entre rondas, y cada fase nueva parte callada: ese silencio es el aviso.
- **Se queda cerca.** Orbita al jugador en vez de perseguirlo. Cuando perseguía, bastaba correr en línea recta para que no disparara nunca: en 126 peleas medidas no ganó ninguna (ADR 0041).
- **Sus balas son apenas más lentas que el jugador.** Correr siempre sirve de último recurso, pero no de plan.

### Consecuencias

- Bueno: el jefe se describe entero en el balance, y otro jefe es otro dato.
- Bueno: el ataque cae en el golpe de la música sin que `world/` conozca la música.
- Malo: quebrar regala las últimas líneas de cada capa.
- Malo: con 300 líneas, cada bala dentro de su envolvente cuesta más (ADR 0020).

### Confirmación

- Un test quita líneas hasta `holds` y comprueba que caen las demás de esa capa y ninguna de otra.
- Un test comprueba que una bala pasa por un hueco de la capa de afuera y golpea la de adentro.
- Un test comprueba que los disparos caen solo en los golpes de `E(k, 16)`, y nunca en el silencio.
- Un test comprueba que una línea suelta no revive una capa quebrada.
- `poe benchmark` mide al jefe real, y un test lo comprueba.

## Pros y contras de las opciones

### A: todas sus líneas
- Bueno: es la regla de todos los enemigos.
- Malo: el final de cada capa es lento y aburrido.

### C: vida aparte
- Bueno: es el modelo común del género.
- Malo: rompe "sus líneas son su vida".

### E: patrones a mano
- Bueno: control fino.
- Malo: código por jefe, y no datos.
