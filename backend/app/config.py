from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "sqlite:///./watchout.db"
    storage_dir: str = "./storage"
    max_upload_mb: int = 500

    # ── AI 모듈 연결 ─────────────────────────────────────
    # 지금은 "mock"만 있다. 실제 모듈이 준비되면 app/ai/registry.py에 등록한다.
    ai_provider: str = "mock"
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
    # 솔은님 RAG 모듈 폴더 (rag/). provider "mock+rag"가 rag/src/rag_service.py를 불러온다.
    rag_dir: str = "../rag"
    # 맥에서 가져온 VLM 결과(provider "import")를 승인했을 때 검색·리포트에 쓸 provider.
    # 실제 법령 검색을 쓰려면 "mock+rag" (rag 의존성·chroma_db 필요). 분석 결과는 가져온 실제 값 그대로다.
    report_provider: str = "mock"

    model_config = SettingsConfigDict(env_file=".env")


settings = Settings()
