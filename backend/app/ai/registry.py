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
from app.ai.mock import MOCK_SCENARIOS, build_mock_providers, build_mock_rag_providers
from app.ai.local import build_local_providers
from app.ai.ollama import build_ollama_providers
from app.ai.team_final import PROVIDER as TEAM_FINAL_PROVIDER, build_team_final_providers

PROVIDERS: dict[str, Callable[[], Providers]] = {
    TEAM_FINAL_PROVIDER: build_team_final_providers,
    "mlx-web-v1+rag": build_local_providers,
    "ollama+rag": build_ollama_providers,
    "mock": build_mock_providers,
    # 분석은 mock, 법령 검색은 rag/ 모듈 (RAG_DIR, rag 의존성·인덱스 필요)
    "mock+rag": build_mock_rag_providers,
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
    if mock and not provider.startswith("mock"):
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
    validate_experiment_config(config)


FRAME_STRATEGIES = ("uniform", "candidate")


def validate_experiment_config(config: dict[str, Any], duration_sec: float | None = None) -> None:
    """비교 실험(B0~B3) 설정 검사.

    - experiment_id   : 실험 ID (예: "B0"). 평가 API에서 이 값으로 작업을 묶는다.
    - frame_strategy  : uniform(영상 전체를 나눠 프레임 선택) / candidate(주어진 후보 구간에서 선택)
    - candidates      : frame_strategy=candidate일 때 후보 구간 목록 [{start_sec, end_sec, source}]
                        source 기본값은 xml. XML 구간은 '어디를 볼지'에만 쓰고 정답으로 쓰지 않는다.
    - num_frames      : 구간당 VLM에 넘길 프레임 수 (1~64)
    - prompt_version  : 프롬프트 버전 이름 (예: "basic", "structured")
    """
    exp = config.get("experiment_id")
    if exp is not None and (not isinstance(exp, str) or not 1 <= len(exp) <= 32):
        raise ValueError("experiment_id는 1~32자 문자열이어야 합니다")
    pv = config.get("prompt_version")
    if pv is not None and (not isinstance(pv, str) or not 1 <= len(pv) <= 64):
        raise ValueError("prompt_version은 1~64자 문자열이어야 합니다")
    n = config.get("num_frames")
    if n is not None and (not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= 64):
        raise ValueError("num_frames는 1~64 사이 정수여야 합니다")
    strategy = config.get("frame_strategy", "uniform")
    if strategy not in FRAME_STRATEGIES:
        raise ValueError(f"frame_strategy는 {', '.join(FRAME_STRATEGIES)} 중 하나여야 합니다")
    candidates = config.get("candidates")
    if strategy == "uniform":
        if candidates:
            raise ValueError("candidates는 frame_strategy가 candidate일 때만 쓸 수 있습니다")
        return
    if not isinstance(candidates, list) or not candidates:
        raise ValueError("frame_strategy=candidate이면 candidates(후보 구간 목록)가 필요합니다")
    if len(candidates) > 50:
        raise ValueError("candidates는 50개까지 지정할 수 있습니다")
    for i, c in enumerate(candidates):
        if not isinstance(c, dict):
            raise ValueError(f"candidates[{i}]는 객체여야 합니다")
        start, end = c.get("start_sec"), c.get("end_sec")
        numeric = all(isinstance(v, int | float) and not isinstance(v, bool) for v in (start, end))
        if not numeric or not 0 <= start < end:
            raise ValueError(f"candidates[{i}]: 0 ≤ start_sec < end_sec 인 숫자여야 합니다")
        if duration_sec is not None and end > duration_sec + 1e-6:
            raise ValueError(f"candidates[{i}]: end_sec({end})가 영상 길이({duration_sec})를 넘습니다")
        if c.get("source", "xml") not in ("xml", "manual"):
            raise ValueError(f"candidates[{i}].source는 xml 또는 manual이어야 합니다")
