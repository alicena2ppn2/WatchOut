"""테스트 공통 설정

- 임시 SQLite DB·저장소를 쓰고, 스키마는 실제와 같이 `alembic upgrade head`로 만든다.
- 실제 AI API는 호출하지 않는다.
"""
import os
import shutil
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="watchout-test-"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_TMP / 'test.db').as_posix()}"
os.environ["STORAGE_DIR"] = str(_TMP / "storage")
os.environ["AI_PROVIDER"] = "mock"  # Local .env may select a real inference service.

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session", autouse=True)
def _migrate():
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    command.upgrade(cfg, "head")
    yield
    engine.dispose()
    shutil.rmtree(_TMP, ignore_errors=True)


@pytest.fixture(autouse=True)
def _clean_db():
    yield
    with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(text(f"DELETE FROM {table.name}"))


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def db():
    s = SessionLocal()
    try:
        yield s
    finally:
        s.close()


@pytest.fixture(scope="session")
def sample_video(tmp_path_factory) -> Path:
    """3초(30프레임, 10fps) 테스트 영상"""
    path = tmp_path_factory.mktemp("media") / "sample.mp4"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10.0, (64, 48))
    assert writer.isOpened(), "테스트 영상 생성 실패"
    for i in range(30):
        frame = np.full((48, 64, 3), i * 8 % 255, dtype=np.uint8)
        writer.write(frame)
    writer.release()
    return path


def upload(client, path: Path, **form):
    with path.open("rb") as f:
        return client.post("/videos", files={"file": (path.name, f, "video/mp4")}, data=form)
