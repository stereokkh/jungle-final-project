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


# AWS가 공개한 요금 목록의 서울(ap-northeast-2) 부분
AWS = (
    "https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/{}"
    "/current/ap-northeast-2/index.json"
)

# (provider, model, unit) → 단가. 모델이 정해지면 여기에만 더해요.
PRICES: dict[tuple[str, str, str], Price] = {
    # 자막의 대사 받아쓰기(올린 영상). 1초에 0.0001달러
    ("aws", "amazon-transcribe", "audio_ms"): Price(
        per=1_000,
        input=Decimal("0.0001"),
        cached_input=Decimal("0.0001"),
        output=Decimal(0),
        checked_on="2027-01-02",
        source=AWS.format("transcribe"),
    ),
    # 같은 소리를 빨리 받아써 첫 자막으로만 쓰는 것. 1초에 0.000116667달러
    ("aws", "amazon-transcribe-sync", "audio_ms"): Price(
        per=1_000,
        input=Decimal("0.000116667"),
        cached_input=Decimal("0.000116667"),
        output=Decimal(0),
        checked_on="2027-01-02",
        source=AWS.format("transcribe"),
    ),
    # 자막의 이름표, 번역, 자리. 한 번에 10만 토큰까지의 요금이고, 자막은 늘 그 아래예요
    ("aws", "global.anthropic.claude-haiku-5-5", "token"): Price(
        per=1_000_000,
        input=Decimal("0.10"),
        cached_input=Decimal("0.01"),
        output=Decimal("0.50"),
        checked_on="2027-01-02",
        source=AWS.format("AmazonBedrockFoundationModels"),
    ),
}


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
