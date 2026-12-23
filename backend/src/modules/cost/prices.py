from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Price:
    """단가(달러). 숫자는 Decimal("0.30")처럼 글자로 적어요."""

    per: int  # 단가의 기준 수량. 100만 토큰당 요금이면 1_000_000
    input: Decimal
    cached_input: Decimal
    output: Decimal  # 출력에 요금이 없으면 Decimal(0)
    checked_on: str  # 요금을 확인한 날
    source: str  # 공식 요금 주소


# (provider, model, unit) → 단가. 모델이 정해지면 여기에만 더해요.
PRICES: dict[tuple[str, str, str], Price] = {}


def cost_of(
    provider: str,
    model: str,
    unit: str,
    input_amount: int | None,
    cached_input_amount: int,
    output_amount: int | None,
) -> Decimal | None:
    """금액을 계산해요. 단가나 사용량을 모르면 0이 아니라 None이에요."""
    if provider == "self":
        return Decimal(0)
    price = PRICES.get((provider, model, unit))
    if price is None or input_amount is None:
        return None
    if output_amount is None and price.output:
        return None
    total = (
        (input_amount - cached_input_amount) * price.input
        + cached_input_amount * price.cached_input
        + (output_amount or 0) * price.output
    )
    return total / price.per
