"""분석·리포트 파이프라인

AI 모듈은 app/ai/interfaces.py 인터페이스로만 호출한다. mock, mock+rag, mlx+rag를 지원한다.

분석: PREPROCESSING → ANALYZING → VERIFYING(반박 시 재분석, 상한 MAX_REANALYSIS_ATTEMPTS)
리포트: 최신 APPROVED 결정 확인 → RETRIEVAL → REPORT → 완료 시점 재확인
"""
from typing import Any

from app import db as dbmod
from app.ai.interfaces import EventForVerification, RetrievalError, RetrievalQuery, Usage, VideoContext
from app.ai.registry import TEAM_FINAL_PROVIDER, get_providers
from app.config import settings
from app.models import AnalysisJob, Event, Report, ReportSource
from app.schemas import Preprocessing
from app.services import storage
from app.services.logs import finish_log, start_log
from app.services.results import (
    ResultValidationError,
    load_preprocessing,
    replace_event_result,
    save_vlm_results,
    validate_preprocessing,
)
from app.services.review import ReportNotAllowed, ensure_report_allowed
from app.services.verification import aggregate
from app.services.vlm_output import NormalizationError, normalize_items, parse_vlm_output
from app.utils import dumps, loads, utc_now

DEFAULT_JOB_CONFIG = {"provider": settings.ai_provider}


class StageError(RuntimeError):
    """단계 실패 — 사유와 상세(result_json에 기록)를 함께 가진다."""

    def __init__(self, message: str, detail: Any = None):
        super().__init__(message)
        self.detail = detail


def _sum_usage(usages: list[Usage]) -> Usage:
    def total(attr):
        values = [getattr(u, attr) for u in usages]
        return None if any(v is None for v in values) or not values else sum(values)

    currencies = {u.currency for u in usages}
    return Usage(
        input_tokens=total("input_tokens"),
        output_tokens=total("output_tokens"),
        cost=total("cost"),
        currency=currencies.pop() if len(currencies) == 1 else None,
    )


def _video_ctx(job: AnalysisJob) -> VideoContext:
    v = job.video
    return VideoContext(
        video_id=v.id,
        path=storage.resolve(v.storage_key),
        duration_sec=v.duration_sec,
        recorded_at=v.recorded_at,
        job_id=job.id,
        original_name=v.original_name,
    )


def _event_for_verification(event: Event, pre: Preprocessing) -> EventForVerification:
    used = {f.frame_id for f in event.evidence_frames}
    return EventForVerification(
        event_id=event.id,
        event_type=event.event_type,
        summary=event.summary,
        start_sec=event.start_sec,
        end_sec=event.end_sec,
        claims=loads(event.claims_json, []),
        uncertain_points=loads(event.uncertain_points_json, []),
        frames=[f for f in pre.frames if f.frame_id in used],
    )


def _parse_and_normalize(raw: str, ctx: VideoContext, segment) -> tuple[str, list]:
    parsed = parse_vlm_output(raw)
    if parsed.status in ("PARSE_ERROR", "SCHEMA_ERROR"):
        raise StageError(
            f"VLM 출력 {parsed.status} (구간 {segment.segment_id})",
            {"segment_id": segment.segment_id, "status": parsed.status, "errors": parsed.errors, "raw": raw[:2000]},
        )
    if parsed.status == "EMPTY":
        return "EMPTY", []
    try:
        results = normalize_items(
            parsed.items,
            video_id=ctx.video_id,
            segment=segment,
            basis=settings.vlm_time_basis,
            recorded_at=ctx.recorded_at,
        )
    except NormalizationError as e:
        raise StageError(
            f"VLM 출력 정규화 실패 (구간 {segment.segment_id})",
            {"segment_id": segment.segment_id, "errors": e.errors, "time_basis": settings.vlm_time_basis},
        ) from e
    return "OK", results


# ── 분석 ─────────────────────────────────────────────────
def run_analysis(job_id: str) -> None:
    db = dbmod.SessionLocal()
    try:
        job = db.get(AnalysisJob, job_id)
        if job is None:
            return
        options = loads(job.config_json, {})
        job.status = "RUNNING"
        job.started_at = utc_now()
        db.commit()

        stage = "PREPROCESSING"
        try:
            providers = get_providers(options.get("provider", settings.ai_provider))
            ctx = _video_ctx(job)

            # 1) 구간 선정·체류 계산 (BE-03)
            job.stage = stage
            info = providers.preprocessor.info
            log = start_log(db, stage=stage, analysis_job_id=job.id, model_version=info.model_version)
            pre = providers.preprocessor.run(ctx, options)
            errors = validate_preprocessing(pre, ctx.duration_sec)
            if errors:
                raise StageError("전처리 결과 형식 오류", {"errors": errors})
            job.preprocessing_json = dumps(pre.model_dump())
            finish_log(log, status="SUCCEEDED", result={
                "module": info.name, "is_mock": info.is_mock,
                "segments": len(pre.segments), "frames": len(pre.frames),
            })
            db.commit()

            # 2) VLM 분석 (BE-04)
            stage = "ANALYZING"
            job.stage = stage
            info = providers.vlm.info
            log = start_log(db, stage=stage, analysis_job_id=job.id,
                            model_version=info.model_version,
                            prompt_version=(info.prompt_version if providers.name == TEAM_FINAL_PROVIDER
                                            else options.get("prompt_version") or info.prompt_version))
            collected, per_segment, usages = [], [], []
            for seg in pre.segments:
                frames = [f for f in pre.frames if f.segment_id == seg.segment_id]
                resp = providers.vlm.analyze(ctx, seg, frames, options)
                usages.append(resp.usage)
                status, results = _parse_and_normalize(resp.raw_text, ctx, seg)
                per_segment.append({"segment_id": seg.segment_id, "status": status, "results": len(results),
                                    **resp.metadata})
                collected.extend(results)
            try:
                save_vlm_results(db, job, collected)
            except ResultValidationError as e:
                raise StageError("VLM 결과 검증 실패", {"errors": e.errors}) from e
            finish_log(log, status="SUCCEEDED", usage=_sum_usage(usages),
                       result={"module": info.name, "is_mock": info.is_mock,
                               "time_basis": settings.vlm_time_basis, "segments": per_segment,
                               "experiment_id": options.get("experiment_id"),
                               "frame_strategy": ("uniform8-motion8" if providers.name == TEAM_FINAL_PROVIDER
                                                  else options.get("frame_strategy", "uniform")),
                               "num_frames": len(pre.frames) if providers.name == TEAM_FINAL_PROVIDER
                               else options.get("num_frames")})
            db.commit()

            # 3) 근거 검증·재분석 (BE-05)
            stage = "VERIFYING"
            job.stage = stage
            db.commit()
            for event in list(job.events):
                _verify_event(db, job, event, pre, ctx, providers, options)
                db.commit()

            # 의심 사건이 0건이어도 분석 작업은 SUCCEEDED가 될 수 있다.
            job.status = "SUCCEEDED"
        except Exception as e:  # noqa: BLE001
            db.rollback()
            job = db.get(AnalysisJob, job_id)
            job.status = "FAILED"
            job.stage = stage
            job.error_message = str(e)
            failed = start_log(db, stage=stage, analysis_job_id=job_id)
            detail = e.detail if isinstance(e, StageError) else None
            finish_log(failed, status="FAILED", result={"error": str(e), "detail": detail})
        finally:
            job.finished_at = utc_now()
            db.commit()
    finally:
        db.close()


def _verify_event(db, job, event: Event, pre: Preprocessing, ctx, providers, options) -> None:
    if event.event_type == "normal":
        # TODO(팀 합의): normal 결과를 검증할지. 현재는 검증하지 않고 PENDING으로 둔다.
        event.verification_reason = "normal 결과 — 검증 대상 아님 (기준 팀 합의 필요)"
        return

    vinfo = providers.verifier.info
    max_re = 0 if providers.name == TEAM_FINAL_PROVIDER else max(0, settings.max_reanalysis_attempts)
    attempt = 1
    while True:
        payload = _event_for_verification(event, pre)
        log = start_log(db, stage="VERIFYING", analysis_job_id=job.id, event_id=event.id,
                        model_version=vinfo.model_version)
        vr = providers.verifier.verify(payload, attempt, options)
        status, reason = aggregate(vr.verdicts)
        # 주장별 결과는 로그(result_json)에 event_id·claim_id와 함께 남긴다.
        finish_log(log, status="SUCCEEDED", usage=vr.usage, result={
            "event_id": event.id, "attempt": attempt, "status": status, "is_mock": vinfo.is_mock,
            "claims": [{"claim_id": v.claim_id, "verdict": v.verdict, "reason": v.reason} for v in vr.verdicts],
        })

        if status == "CONTRADICTED" and attempt <= max_re:
            _reanalyze(db, job, event, pre, ctx, providers, options, payload, vr, attempt)
            attempt += 1
            continue

        if status == "CONTRADICTED" and max_re > 0:
            reason = f"{reason} (재분석 {attempt - 1}회 후에도 반박)"
        event.verification_status = status
        event.verification_reason = reason
        return


def _reanalyze(db, job, event, pre, ctx, providers, options, payload, vr, attempt) -> None:
    info = providers.vlm.info
    segment = next(s for s in pre.segments if s.segment_id == event.segment_id)
    frames = [f for f in pre.frames if f.segment_id == segment.segment_id]
    log = start_log(db, stage="REANALYZING", analysis_job_id=job.id, event_id=event.id,
                    model_version=info.model_version,
                    prompt_version=options.get("prompt_version") or info.prompt_version)
    resp = providers.vlm.reanalyze(ctx, segment, frames, payload, vr, options)
    status, results = _parse_and_normalize(resp.raw_text, ctx, segment)
    if status == "EMPTY" or len(results) != 1:
        raise StageError("재분석 결과는 사건 1건이어야 합니다", {"event_id": event.id, "results": len(results)})
    try:
        replace_event_result(db, job, event, results[0])
    except ResultValidationError as e:
        raise StageError("재분석 결과 검증 실패", {"event_id": event.id, "errors": e.errors}) from e
    finish_log(log, status="SUCCEEDED", usage=resp.usage, result={
        "event_id": event.id, "attempt": attempt, "summary": event.summary, "is_mock": info.is_mock,
    })


# ── 리포트 ───────────────────────────────────────────────
def build_report_content(report: Report, guidance: list[dict], is_mock: bool) -> dict:
    event = report.decision.event
    return {
        "is_mock": is_mock,
        "summary": event.summary,
        "event_type": event.event_type,
        "start_sec": event.start_sec,
        "end_sec": event.end_sec,
        "observations": loads(event.claims_json, []),
        "evidence_frame_ids": [f.frame_id for f in event.evidence_frames],
        # 확인 불가 내용은 승인·리포트에서도 유지한다.
        "uncertain_points": loads(event.uncertain_points_json, []),
        "verification_status": event.verification_status,
        "verification_reason": event.verification_reason,
        # 안내 항목별 citation_ids는 report_sources.id
        "guidance": guidance,
    }


def run_report(report_id: str) -> None:
    db = dbmod.SessionLocal()
    try:
        report = db.get(Report, report_id)
        if report is None:
            return
        event = report.decision.event
        job = event.job
        options = loads(job.config_json, {})
        report.status = "RUNNING"
        db.commit()

        stage = "REPORT"
        try:
            ensure_report_allowed(db, report.decision)  # 미승인·지난 결정이면 진행하지 않음
            provider = options.get("report_provider", options.get("provider", settings.ai_provider))
            providers = get_providers(provider)
            payload = _event_for_verification(event, load_preprocessing(job))

            # 1) 대응 문서 검색 (BE-08)
            rinfo = providers.retriever.info
            stage = "RETRIEVAL"
            log = start_log(db, stage="RETRIEVAL", report_id=report.id, event_id=event.id,
                            model_version=rinfo.model_version)
            query = RetrievalQuery(
                event_type=event.event_type,
                summary=event.summary,
                claims=[c["text"] for c in payload.claims],
                uncertain_points=payload.uncertain_points,
                event_id=event.id,
                segment_id=event.segment_id,
                video_id=job.video.dataset_video_id or job.video_id,
                confidence=event.confidence,
            )
            # 검색 모듈이 문서 조각을 별도 세션으로 저장할 수 있게 여기서 쓰기 잠금을 풀어 둔다 (SQLite).
            db.commit()
            hits = providers.retriever.search(query, options)  # 장애는 RetrievalError
            sources = {}
            for h in hits:
                src = ReportSource(report_id=report.id, chunk_id=h.chunk_id, rank=h.rank, score=h.score, cited=0)
                db.add(src)
                sources[h.chunk_id] = src
            db.flush()
            finish_log(log, status="SUCCEEDED", result={"hits": len(hits), "is_mock": rinfo.is_mock})

            # 2) 리포트 생성 (BE-09) — 검색 근거가 없으면 안내를 만들지 않는다.
            ginfo = providers.report_generator.info
            stage = "REPORT"
            log = start_log(db, stage="REPORT", report_id=report.id, event_id=event.id,
                            model_version=ginfo.model_version, prompt_version=ginfo.prompt_version)
            draft = providers.report_generator.generate(payload, hits, options)
            guidance = []
            for g in draft.guidance:
                cited = [sources[cid] for cid in g.chunk_ids if cid in sources]
                if not cited:
                    continue  # 검색 결과로 뒷받침되지 않는 안내는 버린다
                for s in cited:
                    s.cited = 1
                guidance.append({"text": g.text, "citation_ids": [s.id for s in cited]})

            # 완료 시점에도 해당 결정이 최신 승인인지 다시 확인한다.
            ensure_report_allowed(db, report.decision)

            report.guidance_status = "AVAILABLE" if guidance else "NOT_FOUND"
            content = build_report_content(report, guidance, providers.is_mock)
            content["warnings"] = draft.warnings
            report.content_json = dumps(content)
            report.status = "SUCCEEDED"
            finish_log(log, status="SUCCEEDED", usage=draft.usage,
                       result={"guidance": len(guidance), "is_mock": ginfo.is_mock})
        except Exception as e:  # noqa: BLE001 — 검색 장애(RetrievalError)·승인 조건 위반 포함
            db.rollback()
            report = db.get(Report, report_id)
            report.status = "FAILED"
            report.error_message = str(e)
            failed = start_log(db, stage=stage, report_id=report_id)
            finish_log(failed, status="FAILED", result={
                "error": str(e),
                "kind": "retrieval_error" if isinstance(e, RetrievalError)
                else "not_allowed" if isinstance(e, ReportNotAllowed) else "error",
            })
        finally:
            report.finished_at = utc_now()
            db.commit()
    finally:
        db.close()

