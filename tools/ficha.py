"""Crea la ficha de una partida de prueba en `docs/sensacion/` (ADR 0030, S1 y S2).

Uso: `uv run python tools/ficha.py SEMILLA`

Llena `docs/sensacion/plantilla.md` con la semilla, la fecha, el commit y las secciones del
balance. No pisa una ficha que ya existe: agrega un número al nombre.
"""

import argparse
import itertools
import subprocess
from datetime import date
from pathlib import Path

from circlebh.balance import BALANCE
from circlebh.fingerprint import balance_hash

FOLDER = Path("docs/sensacion")


def commit() -> str:
    """El commit en que está el juego, con un aviso si hay cambios sin guardar."""
    result = subprocess.run(
        ["git", "describe", "--always", "--dirty=, con cambios sin commit"],
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


def main() -> None:
    parser = argparse.ArgumentParser(description="Crea la ficha de una partida.")
    parser.add_argument("semilla", type=int)
    seed: int = parser.parse_args().semilla
    today = date.today().isoformat()
    values = {
        "semilla": str(seed),
        "fecha": today,
        "commit": commit(),
        "balance": balance_hash(BALANCE),
        "secciones": "\n".join(f"| {s.name} | |" for s in BALANCE.director.sections),
    }
    text = (FOLDER / "plantilla.md").read_text(encoding="utf-8")
    for name, value in values.items():
        text = text.replace(f"{{{name}}}", value)
    names = (f"-{n}" if n > 1 else "" for n in itertools.count(1))
    paths = (FOLDER / f"{today}-semilla-{seed}{suffix}.md" for suffix in names)
    path = next(path for path in paths if not path.exists())
    path.write_text(text, encoding="utf-8")
    print(path)


if __name__ == "__main__":
    main()
