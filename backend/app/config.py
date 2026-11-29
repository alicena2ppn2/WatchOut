from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "sqlite:///./watchout.db"
    storage_dir: str = "./storage"
    max_upload_mb: int = 500
    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:3000"]

    # ── AI 모듈 연결 ─────────────────────────────────────
    # mock | mock+rag | mlx+rag (Apple Silicon 실제 분석)
    ai_provider: str = "mock"
    vlm_model: str = ""
    vlm_max_tokens: int = 2048
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3-vl:2b-instruct"
    ollama_num_ctx: int = 8192
    ollama_timeout_sec: int = 900
    # VLM 출력 start_time/end_time의 기준. VLM 담당 README는 영상 기준 초를 쓰므로 기본값 source_seconds.
    # (VLM이 start_sec/end_sec로 보내면 이 설정과 상관없이 원본 기준 초로 저장)
    #   segment_seconds: 입력 구간 시작 기준 초 → 구간 시작 초를 더해 원본 기준으로 변환
    #   source_seconds : 원본 영상 기준 초 (변환 없음)
    #   wall_clock     : 타임존 포함 실제 시각 → videos.recorded_at이 있을 때만 변환
    vlm_time_basis: Literal["segment_seconds", "source_seconds", "wall_clock"] = "source_seconds"
    # 검증에서 반박(CONTRADICTED)되면 재분석할 최대 횟수
    max_reanalysis_attempts: int = 1
    # mock 전처리가 영상을 나눌 구간 수
    mock_segment_count: int = 3
    # RAG 모듈 폴더 (rag/). mock+rag, mlx+rag가 rag/src/rag_service.py를 불러온다.
    rag_dir: str = "../rag"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = Settings()
