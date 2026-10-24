"""AI 모듈 등록소

실제 모듈이 준비되면 여기에 provider를 추가한다. 예:

    def build_local_providers() -> Providers:
        return Providers(name="local", preprocessor=SubinPreprocessor(), vlm=QwenVlm(), ...)

    PROVIDERS["local"] = build_local_providers

모듈 일부만 실제로 바꾸는 것도 가능하다 (예: 전처리만 실제, 나머지는 mock).
"""
from collections.abc import Callable
from typing import Any

from app.ai.interfaces import Providers
from app.ai.mock import MOCK_SCENARIOS, build_mock_providers

PROVIDERS: dict[str, Callable[[], Providers]] = {
    "mock": build_mock_providers,
}


class UnknownProvider(ValueError):
    pass


def get_providers(name: str) -> Providers:
    try:
        return PROVIDERS[name]()
    except KeyError as e:
        raise UnknownProvider(f"등록되지 않은 AI provider입니다: {name} (사용 가능: {', '.join(PROVIDERS)})") from e


def validate_job_config(config: dict[str, Any]) -> None:
    """작업 생성 시 설정 검사. 문제가 있으면 ValueError."""
    provider = config.get("provider")
    if provider not in PROVIDERS:
        raise UnknownProvider(f"등록되지 않은 AI provider입니다: {provider} (사용 가능: {', '.join(PROVIDERS)})")
    mock = config.get("mock") or {}
    if mock and provider != "mock":
        raise ValueError("mock 시나리오는 provider가 mock일 때만 쓸 수 있습니다")
    if not isinstance(mock, dict):
        raise ValueError("mock 설정은 객체여야 합니다")
    for key, value in mock.items():
        if key not in MOCK_SCENARIOS:
            raise ValueError(f"알 수 없는 mock 항목: {key} (가능: {', '.join(MOCK_SCENARIOS)})")
        if value not in MOCK_SCENARIOS[key]:
            raise ValueError(f"mock.{key}='{value}'는 지원하지 않습니다 (가능: {', '.join(MOCK_SCENARIOS[key])})")
    seg = config.get("segment_count")
    if seg is not None and (not isinstance(seg, int) or not 1 <= seg <= 50):
        raise ValueError("segment_count는 1~50 사이 정수여야 합니다")
