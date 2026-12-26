"""Tests de las huellas: dicen si algo guardado vale para este código y este balance."""

from dataclasses import replace

from circlebh.balance import BALANCE
from circlebh.fingerprint import balance_hash, code_hash


def test_la_huella_del_balance_es_estable() -> None:
    assert balance_hash(BALANCE) == balance_hash(replace(BALANCE))


def test_un_numero_distinto_cambia_la_huella() -> None:
    other = replace(BALANCE, player=replace(BALANCE.player, speed=241.0))
    assert balance_hash(other) != balance_hash(BALANCE)


def test_la_huella_del_codigo_es_corta_y_estable() -> None:
    assert code_hash() == code_hash()
    assert len(code_hash()) == 12
