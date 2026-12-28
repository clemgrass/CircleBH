"""Lo que cobran las tarjetas (ADR 0029, M8).

Un precio de presupuesto vive en el director. Los que cambian a los enemigos viven aquí:
los de toda la partida se multiplican en uno, y los que duran se guardan con el compás
en que terminan.
"""

from circlebh.balance import (
    Balance,
    BudgetPrice,
    EnemyPrice,
    NoPrice,
    PriceSpec,
    TimedPrice,
)
from circlebh.world.danger import NEUTRAL, Danger


class PriceTab:
    """La cuenta de una partida: los precios sobre los enemigos que siguen en curso."""

    def __init__(self) -> None:
        self._lasting = NEUTRAL
        """El producto de los que duran toda la partida."""
        self._timed: list[tuple[float, Danger]] = []
        """Los que terminan, como `(compás en que terminan, peligro)`."""

    def add(self, price: PriceSpec, bar: float) -> None:
        """Suma lo que cobra una tarjeta tomada en el compás `bar`."""
        match price:
            case EnemyPrice():
                self._lasting *= Danger(price.speed, price.cadence, price.sides)
            case TimedPrice(bars=bars):
                danger = Danger(price.speed, price.cadence, price.sides)
                self._timed.append((bar + bars, danger))

    def danger(self, bar: float) -> Danger:
        """El peligro de los precios en el compás `bar`: el producto de los que siguen
        en curso. Uno que dura termina justo en su compás."""
        if not self._timed:
            return self._lasting
        self._timed = [(end, d) for end, d in self._timed if bar < end]
        total = self._lasting
        for _, danger in self._timed:
            total *= danger
        return total


def check_prices(balance: Balance) -> None:
    """Rechaza al crear el mundo un multiplicador o una duración que no sea positivo,
    nombrando el campo: con 0, los enemigos se congelarían para siempre."""
    for name, card in balance.cards.items():
        price = card.price
        match price:
            case NoPrice():
                continue
            case BudgetPrice():
                fields = {"factor": price.factor}
            case EnemyPrice() | TimedPrice():
                fields = {
                    "speed": price.speed,
                    "cadence": price.cadence,
                    "sides": price.sides,
                }
                if isinstance(price, TimedPrice):
                    fields["bars"] = price.bars
        for field, value in fields.items():
            if value <= 0:
                raise ValueError(
                    f"cards.{name}.price.{field}: tiene que ser mayor que 0"
                )


def price_text(price: PriceSpec) -> str:
    """Lo que cobra, en una línea, para el reverso de la tarjeta. Si solo frena a los
    enemigos, es un regalo."""
    match price:
        case NoPrice():
            return "precio: ninguno"
        case BudgetPrice(factor=factor):
            word = "precio" if factor >= 1 else "regalo"
            return f"{word}: enemigos × {_decimal(factor)}"
    named = {
        "su rapidez": price.speed,
        "sus ataques": price.cadence,
        "sus lados": price.sides,
    }
    parts = [f"{n} × {_decimal(v)}" for n, v in named.items() if v != 1]
    if isinstance(price, TimedPrice):
        parts.append(f"por {_decimal(price.bars)} compases")
    word = "precio" if max(named.values()) > 1 else "regalo"
    return f"{word}: " + " · ".join(parts)


def _decimal(value: float) -> str:
    """Con coma decimal y sin ceros de más: `1,12` y `8`."""
    return f"{value:.3g}".replace(".", ",")
