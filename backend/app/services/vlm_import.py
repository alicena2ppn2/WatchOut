"""맥(학교 서버)에서 일괄 추론한 VLM 결과 가져오기

흐름: VLM 입력(vlm_inputs_400.json) + VLM 출력 기록 → videos·analysis_jobs·events·evidence_frames·execution_logs
웹 업로드 분석과 같은 검사(parse_vlm_output → normalize_items → save_vlm_results)를 그대로 거친다.

VLM 입력 1건 (vlm/README.md 3.1)
    {"video_id": "...", "source_class": "smoking", "dataset_group": "abnormal",
     "frames": [{"frame_id": "f_0000", "timestamp_sec": 0, "frame_path": "..."}],
     "segments": [{"segment_id": "...", "start_sec": 12, "end_sec": 31}]}   ← 선택 (XML 후보 구간 실험)

VLM 출력 기록 1건 — 아래 중 하나 (JSON 배열 또는 JSONL)
    1) VLM 출력 객체 그대로: {"video_id": ..., "segment_id": ..., "event_type": ..., ...}
    2) 감싼 형식: {"video_id": ..., "segment_id": ...(선택), "raw_text": "<모델 원문>" 또는 "output": <객체|배열>,
                   "usage": {"input_tokens", "output_tokens", "cost", "currency"}(선택), "latency_sec"(선택)}
    영상에 기록이 없으면 '실행 안 됨'으로 건너뛴다 (empty_if_missing=True면 '이상 없음'으로 저장).
"""
import json
import shutil
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.interfaces import EventForVerification, Usage
from app.models import AnalysisJob, Video
from app.schemas import Preprocessing, PreprocessingFrame, PreprocessingSegment
from app.services import storage
from app.services.logs import finish_log, start_log
from app.services.results import ResultValidationError, check_results, save_vlm_results, validate_preprocessing
from app.services.verification import aggregate
from app.services.video_probe import VideoProbeError, probe_duration_sec
from app.services.vlm_output import NormalizationError, normalize_items, parse_vlm_output
from app.utils import dumps, loads, utc_now

IMPORT_PROVIDER = "import"
WRAPPER_KEYS = {"raw_text", "output"}
TEAM_FINAL_EXPERIMENT = "team_B5_then_B4_if_no_concrete_v1"


class VlmInputError(ValueError):
    pass


def team_final_output(record: dict) -> dict:
    """Convert a saved, completed team result to the existing import format."""
    video_id = record["video_id"]
    parsed = record.get("parsed_output")
    events = parsed.get("events") if isinstance(parsed, dict) else None
    if (record.get("status") != "completed" or record.get("abstained")
            or record.get("decision_source") not in {"B4", "B5"}
            or not isinstance(events, list) or any(not isinstance(event, dict) for event in events)):
        raise VlmInputError(f"{video_id}: invalid or incomplete B5→B4 final result")
    labels = {"theft": "unpaid_exit", "damage": "vandalism", "dumping": "abandonment"}
    return {"events": [
        {**event, "video_id": video_id, "segment_id": f"{video_id}_full",
         "event_type": labels.get(event.get("event_type"), event.get("event_type"))}
        for event in events
    ]}


# ── 입력 변환 ─────────────────────────────────────────────
def load_records(path: str | Path) -> list[dict]:
    """JSON 배열·{"inputs"|"videos"|"results": [...]}·JSONL 모두 받는다."""
    text = Path(path).read_text(encoding="utf-8").strip()
    if not text:
        return []
    if text[0] in "[{":
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            data = None
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            for key in ("inputs", "videos", "vlm_inputs", "results", "data"):
                if isinstance(data.get(key), list):
                    return data[key]
            return [data]
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def _storage_key(frame_path: str, video_id: str, frames_root: str | None) -> str:
    """원본 프레임 경로 → 저장소 키. frames_root 아래면 상대 경로를 dataset/ 밑에 둔다."""
    p = Path(frame_path)
    if frames_root:
        try:
            rel = PurePosixPath(*p.relative_to(frames_root).parts)
            return f"dataset/{rel}"
        except ValueError:
            pass
    return f"dataset/{video_id}/{p.name}"


def preprocessing_from_vlm_input(
    item: dict, *, frames_root: str | None = None, duration_sec: float | None = None,
) -> tuple[Preprocessing, float]:
    """VLM 입력 1건 → 백엔드 전처리 형식(구간·프레임)과 영상 길이.

    영상 길이: duration_sec 인자 > 입력의 duration_sec > 마지막 프레임 + 1초(추정).
    추정값보다 긴 사건·라벨은 거부되므로 실제 길이를 넣는 것이 좋다.
    """
    vid = item.get("video_id")
    frames_in = item.get("frames") or []
    if not vid or not frames_in:
        raise VlmInputError(f"video_id와 frames가 필요합니다: {vid!r}")
    ids = [f.get("frame_id") for f in frames_in]
    if None in ids or len(ids) != len(set(ids)):
        raise VlmInputError(f"{vid}: frame_id가 없거나 중복됩니다")
    times = [float(f["timestamp_sec"]) for f in frames_in]
    duration = float(duration_sec or item.get("duration_sec") or (max(times) + 1.0))

    if item.get("segments"):
        segments = [
            PreprocessingSegment(
                segment_id=str(s["segment_id"]), start_sec=float(s["start_sec"]),
                end_sec=min(float(s["end_sec"]), duration), source=s.get("source", "xml"),
            )
            for s in item["segments"]
        ]
    else:
        segments = [PreprocessingSegment(segment_id=f"{vid}_full", start_sec=0.0, end_sec=duration)]

    frames = []
    for f in frames_in:
        ts = float(f["timestamp_sec"])
        seg = f.get("segment_id") or next(
            (s.segment_id for s in segments if s.start_sec <= ts <= s.end_sec), None
        )
        if seg is None:
            continue  # 어떤 후보 구간에도 속하지 않는 프레임은 VLM에 넘기지 않은 것으로 본다
        frames.append(PreprocessingFrame(
            frame_id=f["frame_id"], segment_id=seg, timestamp_sec=ts,
            storage_key=_storage_key(f["frame_path"], vid, frames_root),
        ))
    pre = Preprocessing(generator="vlm-input-import", segments=segments, frames=frames,
                        dwell_sec_by_track=item.get("dwell_sec_by_track") or {})
    errors = validate_preprocessing(pre, duration)
    if errors:
        raise VlmInputError(f"{vid}: " + "; ".join(errors))
    return pre, duration


# ── 출력 정리 ─────────────────────────────────────────────
@dataclass
class _VideoOutputs:
    raws: list[tuple[str | None, str]] = field(default_factory=list)  # (segment_id, 원문)
    usages: list[Usage] = field(default_factory=list)
    latency_sec: float = 0.0
    model_version: str | None = None


def group_outputs(records: Iterable[dict]) -> dict[str, _VideoOutputs]:
    out: dict[str, _VideoOutputs] = defaultdict(_VideoOutputs)
    for i, r in enumerate(records):
        vid = r.get("video_id")
        if not vid:
            raise VlmInputError(f"출력 기록 [{i}]에 video_id가 없습니다")
        g = out[vid]
        if r.get("experiment_id") == TEAM_FINAL_EXPERIMENT and r.get("prompt_id") == "final":
            if g.raws:
                raise VlmInputError(f"{vid}: duplicate B5→B4 final result")
            g.raws.append((None, json.dumps(team_final_output(r), ensure_ascii=False)))
            g.model_version = r.get("model_name")
        elif WRAPPER_KEYS & set(r):
            raw = r["raw_text"] if "raw_text" in r else json.dumps(r["output"], ensure_ascii=False)
            g.raws.append((r.get("segment_id"), raw))
            u = r.get("usage") or {}
            g.usages.append(Usage(u.get("input_tokens"), u.get("output_tokens"), u.get("cost"), u.get("currency")))
            g.latency_sec += float(r.get("latency_sec") or 0)
            g.model_version = r.get("model_version") or g.model_version
        else:
            g.raws.append((r.get("segment_id"), json.dumps(r, ensure_ascii=False)))
            g.usages.append(Usage())
    return out


def _sum(usages: list[Usage]) -> Usage:
    def total(attr):
        values = [getattr(u, attr) for u in usages]
        return sum(values) if values and None not in values else None

    cur = {u.currency for u in usages}
    return Usage(total("input_tokens"), total("output_tokens"), total("cost"), cur.pop() if len(cur) == 1 else None)


def check_output(item: dict, raw_texts: list[str], *, duration_sec: float | None = None,
                 segment_ids: list[str | None] | None = None) -> list[str]:
    """VLM 입력 1건과 출력 원문 → 오류 목록 (비어 있으면 가져오기 통과).

    import_vlm_results와 같은 규칙이다. 맥 배치 스크립트가 저장 직후 검사·재시도에 쓴다.
    """
    try:
        pre, duration = preprocessing_from_vlm_input(item, duration_sec=duration_sec)
        by_seg, errors = _segment_raws(pre, list(zip(segment_ids or [None] * len(raw_texts), raw_texts, strict=True)))
        if errors:
            return errors
        results = []
        for seg in pre.segments:
            results += _parse_segment(by_seg[seg.segment_id], item["video_id"], seg, _whole_video(pre))[0]
        return check_results(pre, duration, results)
    except VlmInputError as e:
        return [str(e)]
    except ResultValidationError as e:
        return e.errors


# ── 가져오기 ─────────────────────────────────────────────
@dataclass
class ImportOptions:
    experiment_id: str
    frame_strategy: str = "uniform"
    prompt_version: str | None = None
    model_version: str | None = None
    report_provider: str | None = None
    frames_root: str | None = None
    source: str | None = None  # 영상 출처 (예: "AI-Hub 238-2")
    empty_if_missing: bool = False
    verifier: Any = None  # app.ai.interfaces.Verifier. None이면 검증하지 않음(PENDING)
    durations: dict[str, float] | None = None  # {video_id: 영상 길이(초)}
    videos_root: str | None = None  # 원본 MP4 폴더. 길이를 읽고, copy_videos면 저장소로 복사
    copy_frames: bool = False  # 프레임 JPG를 저장소로 복사 (근거 이미지 표시용)
    copy_videos: bool = False  # 원본 MP4를 저장소로 복사 (영상 재생용)


def load_durations(path: str | Path) -> dict[str, float]:
    """영상 길이 파일: JSON {video_id: 초} / [{video_id, duration_sec}] 또는 CSV(video_id,duration_sec)."""
    p = Path(path)
    text = p.read_text(encoding="utf-8-sig")
    if p.suffix.lower() == ".csv":
        import csv

        return {r["video_id"]: float(r["duration_sec"]) for r in csv.DictReader(text.splitlines())}
    data = json.loads(text)
    if isinstance(data, dict):
        return {k: float(v) for k, v in data.items()}
    return {r["video_id"]: float(r["duration_sec"]) for r in data}


def _find_video_file(root: str, vid: str) -> Path | None:
    for ext in (".mp4", ".MP4", ".avi", ".mov", ".mkv"):
        hits = list(Path(root).rglob(f"{vid}{ext}"))
        if hits:
            return hits[0]
    return None


def _resolve_duration(item: dict, opts: ImportOptions) -> tuple[float | None, str, Path | None]:
    """(길이, 출처, 원본 파일) — 출처: input / durations / video / estimated"""
    vid = item["video_id"]
    video_file = _find_video_file(opts.videos_root, vid) if opts.videos_root else None
    if item.get("duration_sec"):
        return float(item["duration_sec"]), "input", video_file
    if opts.durations and vid in opts.durations:
        return opts.durations[vid], "durations", video_file
    if video_file is not None:
        try:
            return probe_duration_sec(video_file), "video", video_file
        except VideoProbeError:
            pass
    return None, "estimated", video_file


def _copy_frames(pre: Preprocessing, item: dict) -> int:
    """프레임 JPG를 저장소(storage_key 위치)로 복사. 원본이 없으면 건너뛴다. 복사한 수 반환."""
    paths = {f["frame_id"]: f.get("frame_path") for f in item.get("frames", [])}
    copied = 0
    for f in pre.frames:
        src = paths.get(f.frame_id)
        if not src or not Path(src).is_file():
            continue
        dest = storage.resolve(f.storage_key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            shutil.copy2(src, dest)
        copied += 1
    return copied


def _get_or_create_video(db: Session, vid: str, duration: float, opts: ImportOptions,
                         video_file: Path | None = None) -> Video:
    video = db.scalar(select(Video).where(Video.dataset_video_id == vid))
    if video is None:
        # 원본 MP4를 복사하지 않으면 파일 없이 등록한다 (영상 재생은 404).
        video = Video(original_name=vid, storage_key=f"external/{vid}", duration_sec=duration,
                      dataset_video_id=vid, source=opts.source)
        db.add(video)
        db.flush()
    elif video.storage_key.startswith("external/") and duration > video.duration_sec:
        video.duration_sec = duration  # 처음에 추정했던 길이를 실제 길이로 갱신
    if opts.copy_videos and video_file is not None and video.storage_key.startswith("external/"):
        key = f"videos/{video.id}{video_file.suffix.lower()}"
        dest = storage.resolve(key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(video_file, dest)
        video.storage_key, video.original_name = key, video_file.name
    return video


def _whole_video(pre: Preprocessing) -> bool:
    return len(pre.segments) == 1 and pre.segments[0].source == "uniform"


def _segment_raws(pre: Preprocessing, raws: list[tuple[str | None, str]]) -> tuple[dict[str, list[str]], list[str]]:
    """출력 원문을 구간별로 나눈다.

    영상 전체 1구간(uniform)이면 VLM이 사건마다 붙인 segment_id와 상관없이 그 구간으로 본다.
    후보 구간(xml 등)을 준 경우에는 segment_id가 입력 구간과 같아야 한다.
    """
    seg_ids = [s.segment_id for s in pre.segments]
    by_seg: dict[str, list[str]] = {s: [] for s in seg_ids}
    errors = []
    whole = _whole_video(pre)
    for seg, raw in raws:
        if whole:
            by_seg[seg_ids[0]].append(raw)
        elif seg in by_seg:
            by_seg[seg].append(raw)
        else:
            errors.append(f"출력의 segment_id '{seg}'가 입력 구간에 없습니다")
    return by_seg, errors


def _parse_segment(raws: list[str], vid: str, segment: PreprocessingSegment, single: bool):
    """구간의 원문들 → 정규화 결과. 구간이 하나면 출력 segment_id를 입력 구간 ID로 맞춘다."""
    results, statuses, original_ids = [], [], []
    for raw in raws:
        parsed = parse_vlm_output(raw)
        statuses.append(parsed.status)
        if parsed.status in ("PARSE_ERROR", "SCHEMA_ERROR"):
            raise ResultValidationError([f"{parsed.status}: {e}" for e in parsed.errors] or [parsed.status])
        if single:
            for it in parsed.items:
                original_ids.append(it.segment_id)
                it.segment_id = segment.segment_id
        try:
            results += normalize_items(parsed.items, video_id=vid, segment=segment,
                                       basis="source_seconds", recorded_at=None)
        except NormalizationError as e:
            raise ResultValidationError(e.errors) from e
    return results, statuses, original_ids


def import_video(db: Session, item: dict, outputs: _VideoOutputs | None, opts: ImportOptions) -> dict:
    vid = item["video_id"]
    known, duration_source, video_file = _resolve_duration(item, opts)
    pre, duration = preprocessing_from_vlm_input(item, frames_root=opts.frames_root, duration_sec=known)
    video = _get_or_create_video(db, vid, duration, opts, video_file)
    frames_copied = _copy_frames(pre, item) if opts.copy_frames else 0
    if opts.source and not video.source:
        video.source = opts.source

    config = {
        "provider": IMPORT_PROVIDER, "experiment_id": opts.experiment_id, "frame_strategy": opts.frame_strategy,
        "prompt_version": opts.prompt_version, "num_frames": len(pre.frames),
        "report_provider": opts.report_provider,
        "model_version": opts.model_version or (outputs.model_version if outputs else None),
        "source_class": item.get("source_class"), "dataset_group": item.get("dataset_group"),
    }
    finished = datetime.now(timezone.utc)
    started = finished - timedelta(seconds=outputs.latency_sec if outputs else 0)
    iso = lambda d: d.isoformat(timespec="milliseconds").replace("+00:00", "Z")  # noqa: E731
    job = AnalysisJob(video_id=video.id, status="RUNNING", stage="PREPROCESSING", experiment_id=opts.experiment_id,
                      config_json=dumps({k: v for k, v in config.items() if v is not None}),
                      preprocessing_json=dumps(pre.model_dump()), started_at=iso(started))
    db.add(job)
    db.flush()
    log = start_log(db, stage="PREPROCESSING", analysis_job_id=job.id)
    finish_log(log, status="SUCCEEDED", result={
        "module": "vlm-input-import", "segments": len(pre.segments), "frames": len(pre.frames), "is_mock": False,
        "duration_sec": duration, "duration_source": duration_source, "frames_copied": frames_copied,
    })

    job.stage = "ANALYZING"
    log = start_log(db, stage="ANALYZING", analysis_job_id=job.id,
                    model_version=config["model_version"], prompt_version=opts.prompt_version)
    log.started_at = iso(started)
    raws = outputs.raws if outputs else []
    try:
        by_seg, errors = _segment_raws(pre, raws)
        if errors:
            raise ResultValidationError(errors)
        collected, per_segment = [], []
        single = _whole_video(pre)
        for seg in pre.segments:
            results, statuses, original = _parse_segment(by_seg[seg.segment_id], vid, seg, single)
            per_segment.append({"segment_id": seg.segment_id, "statuses": statuses, "results": len(results),
                                "vlm_segment_ids": original})
            collected += results
        events = save_vlm_results(db, job, collected)
    except ResultValidationError as e:
        finish_log(log, status="FAILED", result={"error": "VLM 결과 검증 실패", "errors": e.errors[:50]})
        job.status, job.error_message, job.finished_at = "FAILED", "; ".join(e.errors)[:2000], iso(finished)
        db.flush()
        return {"video_id": vid, "status": "FAILED", "errors": e.errors[:5], "duration_source": duration_source}
    finish_log(log, status="SUCCEEDED", usage=_sum(outputs.usages) if outputs else None,
               result={"module": "vlm-import", "is_mock": False, "experiment_id": opts.experiment_id,
                       "frame_strategy": opts.frame_strategy, "segments": per_segment})
    log.finished_at = iso(finished)

    job.stage = "VERIFYING"
    for event in events:
        _verify(db, job, event, pre, opts)
    job.status, job.finished_at = "SUCCEEDED", iso(finished)
    db.flush()
    return {"video_id": vid, "status": "SUCCEEDED", "events": len(events), "duration_source": duration_source}


def _verify(db: Session, job: AnalysisJob, event, pre: Preprocessing, opts: ImportOptions) -> None:
    if event.event_type == "normal":
        event.verification_reason = "normal 결과 — 검증 대상 아님 (기준 팀 합의 필요)"
        return
    if opts.verifier is None:
        event.verification_reason = "가져온 결과 — 근거 검증 미실행"
        return
    used = {f.frame_id for f in event.evidence_frames}
    payload = EventForVerification(
        event_id=event.id, event_type=event.event_type, summary=event.summary,
        start_sec=event.start_sec, end_sec=event.end_sec, claims=loads(event.claims_json, []),
        uncertain_points=loads(event.uncertain_points_json, []),
        frames=[f for f in pre.frames if f.frame_id in used],
    )
    log = start_log(db, stage="VERIFYING", analysis_job_id=job.id, event_id=event.id,
                    model_version=opts.verifier.info.model_version)
    vr = opts.verifier.verify(payload, 1, {})
    status, reason = aggregate(vr.verdicts)
    finish_log(log, status="SUCCEEDED", usage=vr.usage, result={
        "event_id": event.id, "attempt": 1, "status": status, "is_mock": opts.verifier.info.is_mock,
        "claims": [{"claim_id": v.claim_id, "verdict": v.verdict, "reason": v.reason} for v in vr.verdicts],
    })
    event.verification_status, event.verification_reason = status, reason


def import_results(db: Session, inputs: list[dict], outputs: list[dict], opts: ImportOptions) -> dict:
    """영상마다 따로 저장한다 (한 영상이 실패해도 나머지는 저장). 결과 요약을 돌려준다."""
    grouped = group_outputs(outputs)
    known = {i.get("video_id") for i in inputs}
    summary = {"experiment_id": opts.experiment_id, "succeeded": 0, "failed": 0, "skipped_no_output": 0,
               "unknown_output_videos": sorted(v for v in grouped if v not in known)[:50], "failures": [],
               "duration_sources": {}}
    for item in inputs:
        vid = item.get("video_id")
        outs = grouped.get(vid)
        if outs is None and not opts.empty_if_missing:
            summary["skipped_no_output"] += 1
            continue
        try:
            r = import_video(db, item, outs, opts)
        except VlmInputError as e:
            db.rollback()
            summary["failed"] += 1
            summary["failures"].append({"video_id": vid, "errors": [str(e)]})
            continue
        db.commit()
        src = r.get("duration_source", "?")
        summary["duration_sources"][src] = summary["duration_sources"].get(src, 0) + 1
        if r["status"] == "SUCCEEDED":
            summary["succeeded"] += 1
        else:
            summary["failed"] += 1
            summary["failures"].append(r)
    summary["failures"] = summary["failures"][:50]
    if summary["duration_sources"].get("estimated"):
        summary["warning"] = ("영상 길이를 모르는 영상은 '마지막 프레임 + 1초'로 추정했습니다. "
                              "--durations 또는 --videos-root로 실제 길이를 주세요.")
    summary["imported_at"] = utc_now()
    return summary
