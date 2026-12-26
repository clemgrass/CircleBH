---
estado: propuesto
fecha: 2026-12-26
---

# Seguir con releases por tag, sin release-please

Responde al #49. Si se acepta, confirma la parte de las versiones del ADR 0009 y no reemplaza nada.

## Contexto y problema

Hoy un release son dos pasos a mano: subir la versión con `uv version` en un PR y, después del merge, crear el tag `vX.Y.Z`, que dispara `release.yml`. Los commits ya siguen Conventional Commits, que es lo que leen herramientas como release-please. ¿Conviene que una herramienta suba la versión y cree el tag?

## Factores de decisión

- Que nada dependa de la cuenta de una persona (`AGENTS.md`).
- Que la versión quede igual en `pyproject.toml` y en `uv.lock`: la CI instala con `--locked`.
- Sin `CHANGELOG.md` (ADR 0009).
- Que sea simple. Los releases van a ser pocos: uno por versión terminada.

## Opciones consideradas

- Seguir a mano: `uv version` en el PR y un tag.
- release-please 17 (la acción, 5.0.4).
- Un `workflow_dispatch` que lee la versión, crea el tag y publica en la misma corrida (no discutida).

## Resultado de la decisión

Propongo **seguir a mano**. Son dos comandos por versión, y automatizarlos cuesta más de lo que ahorra:

- **El tag de release-please no dispara `release.yml`.** Lo que crea el `GITHUB_TOKEN` no inicia otros workflows. Las salidas son un token personal, que depende de una cuenta, una GitHub App propia, o unir los dos workflows.
- **`uv.lock` no se actualiza solo.** El pedido está abierto (googleapis/release-please#2561), y el camino manual con `extra-files` y un filtro de `jsonpath` también tiene un bug abierto (#2455). El PR de release llegaría con el lock viejo, y `uv sync --locked` fallaría.
- **Vivir sin `CHANGELOG.md` sí se puede,** con `skip-changelog`. No es el problema.

### Cuándo volver a mirarlo

Si salen más de dos releases en un mes, o si alguna vez el tag y la versión no calzan. La primera opción a probar sería el `workflow_dispatch`: resuelve lo del token sin sumar una dependencia.

### Consecuencias

- Bueno: no hay una dependencia ni un permiso de escritura nuevos.
- Bueno: `release.yml` ya compara el tag con la versión, así que un descuido falla antes de publicar.
- Malo: hay que acordarse de subir la versión en el PR.
- Malo: el número lo elige una persona, no los commits.

### Confirmación

- `release.yml` falla si `v$(uv version --short)` no es el tag.
- No hay un `CHANGELOG.md` ni un workflow que cree tags.

## Pros y contras de las opciones

### A mano
- Bueno: ya funciona y está probado en los tres sistemas (PR #47).
- Malo: son dos pasos manuales.

### release-please
- Bueno: la versión sale de los commits, y el PR de release muestra qué trae.
- Malo: el token, y `uv.lock`, como está arriba.
- Malo: necesita permitir que GitHub Actions cree PRs, un ajuste del repo.

### `workflow_dispatch` que publica
- Bueno: es un botón, y todo pasa en una corrida.
- Malo: un job más con permiso de escritura, para ahorrar un `git tag`.

## Más información

Consultado el 2026-12-26:

- https://github.com/googleapis/release-please-action (README, "GitHub Credentials": lo que crea no dispara otros workflows)
- https://docs.github.com/en/actions/concepts/security/github_token (la regla, y la excepción de `workflow_dispatch` y `repository_dispatch`)
- https://github.com/googleapis/release-please/blob/main/schemas/config.json (`skip-changelog`)
- https://github.com/googleapis/release-please/issues/2561 y https://github.com/googleapis/release-please/issues/2455 (abiertos)
- https://docs.astral.sh/uv/guides/package/ (`uv version` también actualiza el lock)
