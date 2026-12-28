"""Huellas del código y del balance: una partida grabada o un mundo guardado vale solo para
los dos con que se hizo (ADR 0030).

La del código sale de los archivos que deciden una partida, y no del commit: un cambio sin
commit también la invalida, y uno que solo toca la documentación o el dibujo, no.
"""

import functools
import hashlib
import json
from importlib import resources

from circlebh.balance import Balance
from circlebh.datafile import dump

LENGTH = 12
"""Cuántas cifras hexadecimales se guardan: 48 bits sobran para no confundir dos."""


def balance_hash(balance: Balance) -> str:
    """La huella de `balance`: cambia con cualquier número."""
    text = json.dumps(dump(balance), sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()[:LENGTH]


@functools.cache
def code_hash() -> str:
    """La huella del código de `world/`, que es el que decide cada paso."""
    digest = hashlib.sha256()
    folder = resources.files("circlebh.world")
    for file in sorted(folder.iterdir(), key=lambda f: f.name):
        if file.name.endswith(".py"):
            digest.update(file.name.encode())
            digest.update(file.read_bytes())
    return digest.hexdigest()[:LENGTH]
