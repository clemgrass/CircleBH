"""El camino del punto en modo fórmula, y sus operadores (ADR 0029 y 0034).

En modo fórmula, la posición de lo que dispara un arma es una función pura de su `spec`
y del tiempo `t` desde el disparo, escrita como su fórmula:

    p(t) = origen(t) + R(Ω·t)·Σ términos(s(t))

Aquí va el desplazamiento, `R(Ω·t)·Σ términos(s(t))`, en el marco local del disparo, con
`û = (1, 0)` y `n̂ = (0, 1)`: quien lo usa lo lleva al plano. Así lo usan igual el arma,
los tests y la miniatura de la tarjeta.
"""

from collections.abc import Callable, Sequence
from dataclasses import replace

from pygame.math import Vector2

from circlebh.balance import AdvanceTerm, PathTerm, WeaponSpec


def advance_at(coefficients: Sequence[float], t: float) -> float:
    """`a(t) = Σ cᵢ·tⁱ`. Sin coeficientes, 0."""
    total = 0.0
    for c in reversed(coefficients):
        # Horner: `c₀ + t·(c₁ + t·(c₂ + …))`.
        total = total * t + c
    return total


def path_time(spec: WeaponSpec, t: float) -> float:
    """`s(t)`, el tiempo del camino: sin roce, `t`."""
    del spec
    return t


def turning(spec: WeaponSpec) -> float:
    """`Ω`, la suma de los giros, en radianes por segundo. Sin giro, 0."""
    del spec
    return 0.0


def _term_at(term: PathTerm, s: float) -> Vector2:
    """Lo que suma un término en el tiempo del camino `s`, por su eje."""
    value = advance_at(term.coefficients, s)
    return Vector2(value, 0) if term.axis == "along" else Vector2(0, value)


def offset_at(spec: WeaponSpec, t: float) -> Vector2:
    """Dónde está el punto `t` segundos después del disparo, en el marco local:
    `R(Ω·t)·Σ términos(s(t))`."""
    s = path_time(spec, t)
    total = Vector2()
    for term in spec.path:
        total += _term_at(term, s)
    return total.rotate_rad(turning(spec) * t)


def has_advance(spec: WeaponSpec) -> bool:
    """Si algún avance tiene un coeficiente distinto de 0."""
    return any(any(term.coefficients) for term in spec.path)


def has_normal_part(spec: WeaponSpec) -> bool:
    """Si el camino se aparta de `û`: algún término por la normal, o un giro. Sin eso,
    una copia reflejada coincide con la original (N5)."""
    normal = any(term.axis == "normal" and any(term.coefficients) for term in spec.path)
    return normal or turning(spec) != 0


def derive(spec: WeaponSpec) -> WeaponSpec:
    """`d/dt` sobre cada avance, por `τ` para que siga siendo un largo:
    `c'ᵢ₋₁ = τ·i·cᵢ`. `c₀` se pierde (ADR 0029, M3)."""
    tau = spec.tau
    return _on_advances(spec, lambda c: tuple(tau * i * c[i] for i in range(1, len(c))))


def integrate(spec: WeaponSpec) -> WeaponSpec:
    """`∫dt` sobre cada avance, dividido por `τ`: `c'ᵢ₊₁ = cᵢ/(τ·(i + 1))`, con
    `c'₀ = 0`. `d/dt` lo deshace."""
    tau = spec.tau
    return _on_advances(
        spec, lambda c: (0.0, *(c[i] / (tau * (i + 1)) for i in range(len(c))))
    )


def _on_advances(
    spec: WeaponSpec, change: Callable[[tuple[float, ...]], tuple[float, ...]]
) -> WeaponSpec:
    """Una copia de `spec` con `change` aplicado a los coeficientes de cada avance, sin
    ceros finales: `[0, 0]` queda `[]`, "sin avance"."""
    path = tuple(
        replace(term, coefficients=_trim(change(term.coefficients)))
        if isinstance(term, AdvanceTerm)
        else term
        for term in spec.path
    )
    return replace(spec, path=path)


def _trim(coefficients: tuple[float, ...]) -> tuple[float, ...]:
    """Sin los ceros del final: `[0, 300, 0]` es `[0, 300]`."""
    end = len(coefficients)
    while end and coefficients[end - 1] == 0:
        end -= 1
    return coefficients[:end]
