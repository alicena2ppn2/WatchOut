"""DB 레벨 제약(CHECK·UNIQUE·FK)이 실제로 걸리는지 확인"""
import pytest
from sqlalchemy.exc import IntegrityError

from app.models import (
    Document,
    DocumentChunk,
    Event,
    EventDecision,
    EvidenceFrame,
    ExecutionLog,
    Report,
    ReportSource,
)
from app.services.logs import start_log
from tests.helpers import SUSPICIOUS, make_job, seed_results


def _event(job_id, **over):
    data = dict(
        analysis_job_id=job_id, segment_id="seg-1", event_type="unclear", start_sec=0.0,
        end_sec=1.0, summary="s", confidence="low", verification_status="PENDING",
    )
    data.update(over)
    return Event(**data)


@pytest.fixture
def job_id(client, sample_video):
    return make_job(client, sample_video)


@pytest.mark.parametrize(
    "over",
    [
        {"event_type": "theft"},
        {"confidence": "very_high"},
        {"people_count": -1},
        {"verification_status": "DONE"},
        {"start_sec": 2.0, "end_sec": 1.0},
        {"start_sec": -1.0},
    ],
)
def test_event_check_constraints(db, job_id, over):
    db.add(_event(job_id, **over))
    with pytest.raises(IntegrityError):
        db.commit()


def test_foreign_keys_enforced(db):
    db.add(_event("no-such-job"))
    with pytest.raises(IntegrityError):
        db.commit()


def test_decision_check(db, job_id):
    [event_id] = seed_results(db, job_id, [SUSPICIOUS])
    db.add(EventDecision(event_id=event_id, decision="MAYBE"))
    with pytest.raises(IntegrityError):
        db.commit()


def test_evidence_frame_unique_per_event(db, job_id):
    [event_id] = seed_results(db, job_id, [SUSPICIOUS])
    db.add(EvidenceFrame(event_id=event_id, frame_id="f-1", storage_key="k", timestamp_sec=0.5))
    with pytest.raises(IntegrityError):
        db.commit()


def test_execution_log_needs_exactly_one_parent(db, job_id):
    db.add(ExecutionLog(stage="X", status="RUNNING"))  # 부모 없음
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()

    [event_id] = seed_results(db, job_id, [SUSPICIOUS])
    decision = EventDecision(event_id=event_id, decision="APPROVED")
    db.add(decision)
    db.flush()
    report = Report(decision_id=decision.id)
    db.add(report)
    db.flush()
    db.add(ExecutionLog(stage="X", status="RUNNING", analysis_job_id=job_id, report_id=report.id))
    with pytest.raises(IntegrityError):
        db.commit()


def test_start_log_validates_event_belongs_to_parent(db, client, sample_video, job_id):
    other_job = make_job(client, sample_video)
    [event_id] = seed_results(db, job_id, [SUSPICIOUS])
    with pytest.raises(ValueError):
        start_log(db, stage="VERIFYING", analysis_job_id=other_job, event_id=event_id)
    with pytest.raises(ValueError):
        start_log(db, stage="VERIFYING")


def test_rag_tables_unique_and_cited_check(db, job_id):
    doc = Document(title="무인점포 대응 가이드", publisher="기관", source_url="https://example.org", version="2026-01")
    doc.chunks.append(DocumentChunk(chunk_index=0, content="본문", vector_id="v-1"))
    db.add(doc)
    db.commit()

    db.add(DocumentChunk(document_id=doc.id, chunk_index=0, content="중복 순서"))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()

    db.add(DocumentChunk(document_id=doc.id, chunk_index=1, content="x", vector_id="v-1"))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()

    [event_id] = seed_results(db, job_id, [SUSPICIOUS])
    decision = EventDecision(event_id=event_id, decision="APPROVED")
    db.add(decision)
    db.flush()
    report = Report(decision_id=decision.id)
    db.add(report)
    db.commit()
    report_id = report.id
    chunk_id = doc.chunks[0].id

    db.add(ReportSource(report_id=report_id, chunk_id=chunk_id, rank=1, cited=2))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()

    # 같은 리포트에 같은 문서 조각을 두 번 연결할 수 없다
    db.add(ReportSource(report_id=report_id, chunk_id=chunk_id, rank=1, cited=1))
    db.add(ReportSource(report_id=report_id, chunk_id=chunk_id, rank=2, cited=0))
    with pytest.raises(IntegrityError):
        db.commit()
