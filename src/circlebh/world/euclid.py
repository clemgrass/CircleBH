"""El ritmo euclidiano: `k` golpes repartidos lo más parejo posible en `n` pasos.

Lo usan la música (ADR 0022) y el arma que dispara al ritmo (N12), así que vive en
`world/`, que la música puede importar y no al revés.
"""

SIXTEENTHS = 16
"""Semicorcheas por compás."""


def euclid(k: int, n: int) -> list[bool]:
    """E(k, n): k golpes repartidos lo más parejo posible en n pasos (Toussaint 2005).

    El paso `i` es golpe si `(i·k) mod n < k`: el golpe cae cada vez que `i·k/n` cruza
    un entero, como una recta de pendiente `k/n` dibujada en una grilla. El primer
    golpe está en el paso 0. E(3, 8) es el tresillo: `x . . x . . x .`.
    """
    if not 0 < k <= n:
        raise ValueError(f"E(k, n) pide 0 < k ≤ n, llegó k={k}, n={n}")
    return [(i * k) % n < k for i in range(n)]
