from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "sqlite:///./watchout.db"
    storage_dir: str = "./storage"
    max_upload_mb: int = 500

    # ── AI 모듈 연결 ─────────────────────────────────────
    # 지금은 "mock"만 있다. 실제 모듈이 준비되면 app/ai/registry.py에 등록한다.
    ai_provider: str = "mock"
    # VLM 출력 시간의 기준 (팀 합의 전 — README '합의 필요' 참고)
    #   segment_seconds: 입력 구간 시작 기준 초 → 구간 시작 초를 더해 원본 기준으로 변환
    #   source_seconds : 원본 영상 기준 초 (변환 없음)
    #   wall_clock     : 타임존 포함 실제 시각 → videos.recorded_at이 있을 때만 변환
    vlm_time_basis: Literal["segment_seconds", "source_seconds", "wall_clock"] = "segment_seconds"
    # 검증에서 반박(CONTRADICTED)되면 재분석할 최대 횟수
    max_reanalysis_attempts: int = 1
    # mock 전처리가 영상을 나눌 구간 수
    mock_segment_count: int = 3

    model_config = SettingsConfigDict(env_file=".env")


settings = Settings()
