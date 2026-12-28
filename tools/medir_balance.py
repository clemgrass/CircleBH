"""Mide el balance con el piloto que esquiva (P1) y escribe un informe (ADR 0030).

Uso, desde la raíz del proyecto:

- `uv run python tools/medir_balance.py` juega 8 semillas con tres σ y deja el informe en
  `.capturas/balance-<huella>.md`, y sus números al lado, en `.json`.
- `--semillas 24 --sigmas 0.2 0.5 --segundos 420` cambia cuánto se mide.
- `--comparar ANTES.json` agrega el antes y el después de cada sección.
- `--desde SECCION` parte en esa sección, con el jugador como llegó. Guarda esas partidas
  en `.capturas/mundos/` y las reusa mientras no cambien el código ni el balance.
- `--sin TARJETA` y `--sin-precios` miden cuánto pesa una tarjeta, o lo que cobran.
- `--grabaciones` suma tus partidas (`uv run circlebh --record`) y dice a qué σ te
  pareces. Ahí conviene probar más σ: `--sigmas 0.1 0.2 0.4 0.6 0.9 1.2`.

Se corre a mano, no en la CI: un minuto de partida son unos 3 s de un núcleo. Usa todos
los núcleos menos uno.
"""

import argparse
import time
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

from circlebh.balance import BALANCE, Balance
from circlebh.fingerprint import balance_hash, code_hash
from circlebh.measure import (
    SIGMA_LABEL,
    Report,
    arrive,
    compare,
    load_report,
    measure,
    save_report,
    save_world,
    without_card,
    without_prices,
)
from circlebh.replay import RECORDINGS, closest_sigma, load_folder, measure_recordings

OUT = Path(".capturas")
SIGMAS = (0.2, 0.5, 1.2)
"""Tres habilidades: alguien que juega bien, uno que juega más o menos y uno que empieza.
Falta calibrarlas con partidas grabadas (`--grabaciones`)."""


def _arrive(job: tuple[Balance, int, float, str, float, Path]) -> Path | None:
    """Juega hasta la sección y guarda la partida, si no estaba guardada."""
    balance, seed, sigma, section, seconds, path = job
    if path.exists():
        return path
    world = arrive(balance, seed, sigma, section, seconds)
    if world is None:
        return None
    save_world(world, path)
    return path


def arrivals(
    balance: Balance, section: str, seeds: Sequence[int], sigma: float, seconds: float
) -> list[Path]:
    """Las partidas guardadas al empezar `section`, una por semilla que llegó."""
    folder = OUT / "mundos" / f"{code_hash()}-{balance_hash(balance)}"
    jobs = [
        (balance, s, sigma, section, seconds, folder / f"{section}-{sigma}-{s}.mundo")
        for s in seeds
    ]
    with ProcessPoolExecutor() as pool:
        return [path for path in pool.map(_arrive, jobs) if path is not None]


def with_recordings(report: Report, balance: Balance) -> Report:
    """El informe con tus partidas grabadas, y el σ al que se parecen en la consola."""
    recordings = [
        recording
        for recording in load_folder(RECORDINGS)
        if (recording.code, recording.balance) == (report.code, report.balance)
    ]
    if not recordings:
        raise SystemExit(
            f"no hay grabaciones de este código y este balance en {RECORDINGS}:"
            " juega con `uv run circlebh --record`"
        )
    tally = measure_recordings(recordings, balance)
    lives = {
        float(label.removeprefix(SIGMA_LABEL)): found.lifetimes
        for label, found in report.tallies.items()
    }
    sigma = closest_sigma(tally.lifetimes, lives)
    print(f"tus {tally.games} partidas se parecen a P1 con σ = {sigma}")
    return replace(report, tallies={"Tus partidas": tally, **report.tallies})


def main() -> None:
    parser = argparse.ArgumentParser(description="Mide el balance con P1 (ADR 0030).")
    parser.add_argument("--semillas", type=int, default=8)
    parser.add_argument("--sigmas", type=float, nargs="+", default=list(SIGMAS))
    parser.add_argument("--segundos", type=float, default=420.0)
    parser.add_argument("--comparar", type=Path)
    parser.add_argument(
        "--desde", choices=[section.name for section in BALANCE.director.sections]
    )
    parser.add_argument("--sin", choices=sorted(BALANCE.cards))
    parser.add_argument("--sin-precios", action="store_true")
    parser.add_argument("--grabaciones", action="store_true")
    parser.add_argument("--salida", type=Path, help="el informe, sin extensión")
    args = parser.parse_args()
    if args.grabaciones and (args.sin or args.sin_precios or args.desde):
        parser.error("--grabaciones mide el balance entero, desde el principio")

    balance = BALANCE
    if args.sin:
        balance = without_card(balance, args.sin)
    if args.sin_precios:
        balance = without_prices(balance)
    seeds = range(1, args.semillas + 1)
    start = time.perf_counter()
    worlds: list[Path] = []
    if args.desde:
        # Llegan los que juegan mejor; el σ de cada fila sigue desde ahí.
        best = min(args.sigmas)
        worlds = arrivals(balance, args.desde, seeds, best, args.segundos)
        print(f"{len(worlds)} de {len(seeds)} llegaron a {args.desde}")
        if not worlds:
            raise SystemExit("nadie llegó: prueba con más semillas o con menos σ")
    report: Report = measure(balance, seeds, args.sigmas, args.segundos, worlds=worlds)
    if args.grabaciones:
        report = with_recordings(report, balance)

    OUT.mkdir(exist_ok=True)
    base: Path = args.salida or OUT / f"balance-{report.balance}"
    text = report.to_markdown()
    if args.comparar:
        text += "\n" + compare(load_report(args.comparar), report)
    base.with_suffix(".md").write_text(text, encoding="utf-8")
    save_report(report, base.with_suffix(".json"))
    print(text)
    print(f"{base.with_suffix('.md')} · {time.perf_counter() - start:.0f} s")


if __name__ == "__main__":
    main()
