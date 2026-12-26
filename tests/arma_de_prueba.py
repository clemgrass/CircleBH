"""El arma de los tests de fórmulas: el punto, con números redondos y propios.

No sale del balance a propósito. Si saliera, afinar un número rompería tests que
comprueban matemática, y no el balance.
"""

from dataclasses import replace

from circlebh.balance import BALANCE, AdvanceTerm, CooldownCadence

POINT = replace(
    BALANCE.weapon,
    birth=replace(
        BALANCE.weapon.birth, cadence=CooldownCadence(kind="cooldown", seconds=0.6)
    ),
    path=(AdvanceTerm(kind="advance", axis="along", coefficients=(0.0, 300.0)),),
    payload=replace(BALANCE.weapon.payload, size=0.0),
    reach=700.0,
    tau=0.5,
)
"""Un punto sin tamaño que avanza derecho a 300, cada 0,6 s, hasta 700 de distancia."""
