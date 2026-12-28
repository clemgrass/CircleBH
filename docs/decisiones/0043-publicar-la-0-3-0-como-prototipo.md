---
estado: aceptado
fecha: 2026-12-28
---

# Publicar la 0.3.0 como prototipo

Reemplaza el ADR 0024. El empaquetado, el workflow y el resto del ADR 0009 siguen vigentes.

## Contexto y problema

El ADR 0024 dejó el primer Release para la 1.0.0, el MVP completo. El PR #132 llevó a `main` un juego que se juega de principio a fin y subió la versión a 1.0.0. Pero el autor lo integró como prototipo de la idea, y por ahora no planea seguir desarrollándolo. ¿Con qué versión se publica?

## Factores de decisión

- Que el número diga lo mismo que el README e itch: esto es un prototipo.
- Que cualquiera pueda jugarlo sin instalar uv.
- Que se decida antes del primer tag. Los Releases del repo son inmutables, así que un número publicado no se corrige.

## Opciones consideradas

- Bajar la versión a 0.3.0 y publicarla como prototipo
- Publicar la 1.0.0
- No publicar un Release y seguir jugando desde el código (no discutida)

## Resultado de la decisión

Elegimos **bajar la versión a 0.3.0 y publicarla como prototipo** (decisión del autor, 2026-12-28):

- La 0.3.0 es la que seguía a la 0.2.0, y su milestone ya tiene todos sus issues cerrados.
- Es el primer Release. El tag `v0.3.0` en `main` dispara `release.yml`, que no cambia.
- El README dice arriba que es un prototipo.
- La 1.0.0 queda reservada para un juego terminado. No hay fecha ni compromiso.

### Consecuencias

- Bueno: el número, el README e itch cuentan lo mismo.
- Bueno: se puede jugar sin uv.
- Malo: la versión baja en `main`. Nunca hubo un tag ni un Release 1.0.0, así que nadie tiene instalada una versión mayor.
- Malo: el PR #132, su spec y su plan hablan de la 1.0.0. Quedan como registro y no se reescriben.

### Confirmación

- `uv version --short` da `0.3.0`, y `release.yml` falla si el tag no calza con ese número.
- El Release v0.3.0 existe, con los zips de Windows y Linux. El de macOS no se pudo armar: GitHub no tuvo máquinas disponibles (2026-12-28). `release.yml` lo sigue armando para la próxima versión.
- `README.md` y `README.en.md` dicen que es un prototipo.

## Pros y contras de las opciones

### Bajar a 0.3.0
- Bueno: en SemVer, 0.x es desarrollo inicial, que es lo que esto es.
- Malo: pide un PR más antes de publicar.

### Publicar la 1.0.0
- Bueno: no hay que cambiar nada.
- Malo: 1.0.0 se lee como un juego terminado, y habría que explicar por qué es un prototipo.

### No publicar un Release
- Bueno: no hay zips que probar.
- Malo: quien no tiene uv no puede jugar.

## Más información

- PR #132: el juego completo, integrado como prototipo.
- https://semver.org/lang/es/ (punto 4: la versión mayor cero es para el desarrollo inicial).
