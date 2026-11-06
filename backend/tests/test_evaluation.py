"""독립 정답 라벨 기준 평가: XML 후보와 모델 판정 구분, 모듈·시스템 성능 분리, 판단 보류, 시나리오별 집계"""
import pytest

from app.models import AnalysisJob, Event
from app.scripts import seed_mock_documents
from app.services.evaluation import iou
from tests.conftest import upload
from tests.helpers import SUSPICIOUS, seed_results

SMOKING = SUSPICIOUS | {"segment_id": "seg-2", "start_sec": 1.6, "end_sec": 2.9, "event_type": "smoking",
                        "claims": [{"claim_id": "c1", "text": "담배를 피움", "frame_ids": ["f-3"]}],
                        "frame_descriptions": {}}


def _video(client, sample_video, dataset_id: str) -> str:
    vid = upload(client, sample_video).json()["id"]
    assert client.patch(f"/videos/{vid}", json={"dataset_video_id": dataset_id}).status_code == 200
    return vid


def _job(client, video_id: str, **config) -> str:
    r = client.post("/analysis-jobs", json={"video_id": video_id, "config": {"mock": {"vlm": "empty"}, **config}})
    assert r.status_code == 202, r.text
    return r.json()["id"]


def _seed(db, job_id, results, statuses):
    ids = seed_results(db, job_id, results)
    for eid, st in zip(ids, statuses, strict=True):
        db.get(Event, eid).verification_status = st
    db.commit()
    return ids


def _labels(client, videos, annotator="subin", guideline="v1"):
    body = {"annotator": annotator, "guideline_version": guideline, "videos": videos}
    return client.post("/labels/import", json=body)


@pytest.fixture
def labeled(client, sample_video, db):
    """정답: A1 절도(가림), N1 정상(정상 영업), A2 흡연(저조도), D1 절도(dev 분할)"""
    vids = {k: _video(client, sample_video, k) for k in ("A1", "N1", "A2", "D1")}
    r = _labels(client, [
        {"dataset_video_id": "A1", "split": "test", "scenario_tags": ["occlusion"],
         "source": "AI-Hub 실내 이상행동", "events": [{"event_type": "theft", "start_sec": 0.3, "end_sec": 1.3}]},
        {"dataset_video_id": "N1", "split": "test", "scenario_tags": ["normal_business"], "events": []},
        {"dataset_video_id": "A2", "split": "test", "scenario_tags": ["low_light"],
         "events": [{"event_type": "smoking", "start_sec": 1.5, "end_sec": 3.0}]},
        {"dataset_video_id": "D1", "split": "dev",
         "events": [{"event_type": "unpaid_exit", "start_sec": 0, "end_sec": 1}]},
    ])
    assert r.status_code == 200, r.text
    assert r.json() == {"videos": 4, "labels": 3, "normal_videos": 1}

    # B0: A1 정답 탐지(지지), N1 오탐(지지), A2 흡연은 근거 부족으로 판단 보류
    jobs = {k: _job(client, vids[k], experiment_id="B0") for k in ("A1", "N1", "A2")}
    _seed(db, jobs["A1"], [SUSPICIOUS], ["SUPPORTED"])
    _seed(db, jobs["N1"], [SUSPICIOUS], ["SUPPORTED"])
    _seed(db, jobs["A2"], [SMOKING], ["INSUFFICIENT"])
    return vids, jobs


def test_iou():
    assert iou((0, 2), (1, 3)) == pytest.approx(1 / 3)
    assert iou((0, 1), (2, 3)) == 0
    assert iou((1, 1), (1, 1)) == 1


def test_labels_import_alias_meta_and_replace(client, sample_video, labeled):
    vids, _ = labeled
    a1 = client.get(f"/videos/{vids['A1']}").json()
    assert a1["label_status"] == "LABELED" and a1["split"] == "test" and a1["scenario_tags"] == ["occlusion"]
    assert a1["source"] == "AI-Hub 실내 이상행동"
    [label] = client.get(f"/videos/{vids['A1']}/labels").json()
    assert label["event_type"] == "unpaid_exit"  # 데이터셋 클래스명 theft → 백엔드 코드
    assert label["annotator"] == "subin" and label["guideline_version"] == "v1"

    # 같은 영상 재업로드는 교체 (중복 없음)
    events = [{"event_type": "unpaid_exit", "start_sec": 0.2, "end_sec": 1.4},
              {"event_type": "damage", "start_sec": 2, "end_sec": 2.5}]
    r = _labels(client, [{"video_id": vids["A1"], "events": events}], guideline="v2")
    assert r.json()["labels"] == 2
    labels = client.get(f"/videos/{vids['A1']}/labels").json()
    assert [(x["event_type"], x["guideline_version"]) for x in labels] == [("unpaid_exit", "v2"), ("vandalism", "v2")]


def test_labels_import_is_all_or_nothing(client, sample_video):
    vid = _video(client, sample_video, "X1")
    r = _labels(client, [
        {"video_id": vid, "events": [{"event_type": "smoking", "start_sec": 0, "end_sec": 1}]},
        {"dataset_video_id": "없음", "events": []},
        {"video_id": vid, "events": []},
    ])
    assert r.status_code == 422
    assert len(r.json()["detail"]["errors"]) == 2
    assert client.get(f"/videos/{vid}/labels").json() == []
    assert client.get(f"/videos/{vid}").json()["label_status"] == "UNLABELED"

    bad = [
        {"videos": [{"video_id": vid, "events": [{"event_type": "normal", "start_sec": 0, "end_sec": 1}]}]},
        {"videos": [{"video_id": vid, "events": [{"event_type": "smoking", "start_sec": 2, "end_sec": 1}]}]},
        {"videos": [{"video_id": vid, "dataset_video_id": "X1"}]},
        {"videos": [{"video_id": vid, "scenario_tags": ["Low Light"]}]},
    ]
    for body in bad:
        r = client.post("/labels/import", json={"annotator": "a", "guideline_version": "v1", **body})
        assert r.status_code == 422
    r = _labels(client, [{"video_id": vid, "events": [{"event_type": "smoking", "start_sec": 0, "end_sec": 99}]}])
    assert r.status_code == 422 and "영상 길이" in r.json()["detail"]["errors"][0]


def test_dataset_id_unique(client, sample_video):
    _video(client, sample_video, "U1")
    other = upload(client, sample_video).json()["id"]
    assert client.patch(f"/videos/{other}", json={"dataset_video_id": "U1"}).status_code == 409


def test_module_vs_system_and_per_type(client, labeled):
    ev = client.get("/evaluation?experiment_id=B0").json()
    assert ev["label_source"] == "independent" and ev["is_mock"] is True
    assert ev["runs"]["videos_labeled"] == 3 and ev["runs"]["videos_evaluated"] == 3  # dev 분할 제외
    assert ev["runs"]["uses_xml_candidates"] is False

    # VLM 모듈: 판정 3건 중 2건 정답(흡연 포함), 1건 오탐
    vlm = ev["vlm"]["overall"]
    assert (vlm["gt"], vlm["tp"], vlm["fp"], vlm["recall"]) == (2, 2, 1, 1.0)
    # 시스템: 근거 부족으로 보류한 흡연은 탐지로 세지 않음
    sys = ev["system"]["overall"]
    assert (sys["tp"], sys["fn"], sys["fp"], sys["recall"], sys["precision"]) == (1, 1, 1, 0.5, 0.5)
    assert sys["normal_videos"] == 1 and sys["normal_video_false_positive_rate"] == 1.0

    per = ev["system"]["per_type"]
    assert per["unpaid_exit"]["recall"] == 1.0
    assert per["unpaid_exit"]["false_alarm_rate"] == 0.5  # 절도 정답 없는 영상 2개 중 1개에서 오탐
    assert per["smoking"]["recall"] == 0.0 and per["smoking"]["fn"] == 1
    assert per["abandonment"]["gt"] == 0 and per["abandonment"]["recall"] is None

    # 근거 프레임(f-1 0.5초, f-2 1.0초)이 정답 구간 0.3~1.3초 안
    assert ev["system"]["evidence"]["frame_accuracy"] == 1.0
    assert ev["ungrounded_claims"]["without_frames"] == 0


def test_abstention_scenarios_and_error_lists(client, labeled):
    ev = client.get("/evaluation?experiment_id=B0").json()
    ab = ev["abstention"]
    assert ab == {"abstained_events": 1, "on_true_event": 1, "on_normal": 0,
                  "missed_but_abstained": 1, "rejected_by_verification": 0}

    sc = ev["scenarios"]
    assert sc["occlusion"]["recall"] == 1.0
    assert sc["normal_business"]["normal_video_false_positive_rate"] == 1.0
    assert sc["low_light"]["recall"] == 0.0 and sc["low_light"]["fn"] == 1

    [missed] = ev["errors"]["missed"]
    assert missed["dataset_video_id"] == "A2" and missed["abstained"] is True
    [fp] = ev["errors"]["false_positives"]
    assert fp["dataset_video_id"] == "N1" and fp["candidate_source"] == "uniform"


def test_evidence_outside_window_and_iou_threshold(client, labeled, db):
    vids, jobs = labeled
    # A1 사건의 근거 프레임 하나를 정답 구간 밖으로 옮긴다
    event = db.query(Event).filter_by(analysis_job_id=jobs["A1"]).one()
    event.evidence_frames[1].timestamp_sec = 2.9
    db.commit()
    ev = client.get("/evaluation?experiment_id=B0").json()
    assert ev["system"]["evidence"]["frame_accuracy"] == 0.5
    assert ev["system"]["evidence"]["event_accuracy"] == 0.0
    # IoU 기준을 매우 높이면 일치하지 않는다 (0.2~1.4 vs 0.3~1.3 → 0.83)
    strict = client.get("/evaluation?experiment_id=B0&iou=0.9").json()
    assert strict["system"]["overall"]["tp"] == 0


def test_xml_candidates_are_input_not_answer(client, sample_video, labeled):
    vids, _ = labeled
    bad = [
        {"frame_strategy": "candidate"},
        {"frame_strategy": "candidate", "candidates": [{"start_sec": 1, "end_sec": 99}]},
        {"frame_strategy": "candidate", "candidates": [{"start_sec": 2, "end_sec": 1}]},
        {"candidates": [{"start_sec": 0, "end_sec": 1}]},
        {"frame_strategy": "event"},
        {"num_frames": 0},
    ]
    for cfg in bad:
        r = client.post("/analysis-jobs", json={"video_id": vids["A1"], "config": cfg})
        assert r.status_code == 400, cfg

    # B2: XML 후보 구간 + mock 기본 VLM (구간 1번째에서 unpaid_exit 판정)
    r = client.post("/analysis-jobs", json={"video_id": vids["A1"], "config": {
        "experiment_id": "B2", "frame_strategy": "candidate", "num_frames": 4, "prompt_version": "basic",
        "candidates": [{"start_sec": 0.2, "end_sec": 1.6}],
    }})
    job = client.get(f"/analysis-jobs/{r.json()['id']}").json()
    assert job["status"] == "SUCCEEDED", job
    seg = job["preprocessing"]["segments"]
    assert seg == [{"segment_id": "seg_01", "start_sec": 0.2, "end_sec": 1.6, "source": "xml"}]
    assert len(job["preprocessing"]["frames"]) == 4

    [event] = client.get(f"/analysis-jobs/{job['id']}/events").json()
    # 후보(입력)와 판정(출력)이 따로 보인다
    assert event["candidate_source"] == "xml"
    assert (event["candidate_start_sec"], event["candidate_end_sec"]) == (0.2, 1.6)
    assert event["event_type"] == "unpaid_exit" and event["start_sec"] > 0.2

    logs = client.get(f"/analysis-jobs/{job['id']}/logs").json()
    analyzing = next(log for log in logs if log["stage"] == "ANALYZING")
    assert analyzing["prompt_version"] == "basic"
    assert analyzing["result"]["frame_strategy"] == "candidate" and analyzing["result"]["experiment_id"] == "B2"

    ev = client.get("/evaluation?experiment_id=B2").json()
    assert ev["runs"]["uses_xml_candidates"] is True and "조건부" in ev["runs"]["note"]
    assert ev["runs"]["videos_evaluated"] == 1
    assert len(ev["runs"]["videos_without_run"]) == 2


def test_compare_experiments(client, labeled, db):
    vids, _ = labeled
    # B1: 정상 영상 오탐이 없는 실험
    for k, results, st in (("A1", [SUSPICIOUS], ["SUPPORTED"]), ("N1", [], []), ("A2", [SMOKING], ["SUPPORTED"])):
        _seed(db, _job(client, vids[k], experiment_id="B1", prompt_version="structured"), results, st)
    cmp = client.get("/evaluation/compare?experiments=B0,B1").json()
    b0, b1 = cmp["experiments"]
    assert (b0["system_recall"], b1["system_recall"]) == (0.5, 1.0)
    assert (b0["normal_video_false_positive_rate"], b1["normal_video_false_positive_rate"]) == (1.0, 0.0)
    assert b1["prompt_versions"] == ["structured"]
    assert b1["recall_by_type"]["smoking"] == 1.0
    assert client.get("/evaluation/compare?experiments=").status_code == 400


def test_citation_check(client, sample_video):
    seed_mock_documents.main()
    vid = _video(client, sample_video, "C1")
    _labels(client, [{"video_id": vid, "split": "test",
                      "events": [{"event_type": "unpaid_exit", "start_sec": 0, "end_sec": 1}]}])
    job_id = client.post("/analysis-jobs", json={"video_id": vid, "config": {"experiment_id": "R"}}).json()["id"]
    event = client.get(f"/analysis-jobs/{job_id}/events").json()[0]
    client.post(f"/events/{event['id']}/decisions", json={"decision": "APPROVED"})  # 승인 → 리포트 생성
    c = client.get("/evaluation?experiment_id=R").json()["citations"]
    assert c["reports"] == 1 and c["guidance_items"] > 0
    assert c["valid_citations"] > 0 and c["invalid_citations"] == 0 and c["guidance_without_citation"] == 0


def test_experiment_id_stored_on_job(client, sample_video, db):
    vid = upload(client, sample_video).json()["id"]
    job_id = _job(client, vid, experiment_id="B3")
    assert db.get(AnalysisJob, job_id).experiment_id == "B3"
    assert client.post("/analysis-jobs", json={"video_id": vid, "config": {"experiment_id": ""}}).status_code == 400


def test_export_script(client, labeled, tmp_path, monkeypatch, capsys):
    import csv
    import sys

    from app.scripts import export_evaluation

    out = tmp_path / "ev"
    monkeypatch.setattr(sys, "argv", ["x", "--experiments", "B0", "--out", str(out)])
    export_evaluation.main()
    assert "1개 실험" in capsys.readouterr().out
    with open(f"{out}_by_type.csv", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    total = next(r for r in rows if r["level"] == "system" and r["event_type"] == "ALL")
    assert total["recall"] == "0.5"
    with open(f"{out}_errors.csv", encoding="utf-8-sig") as f:
        kinds = sorted(r["kind"] for r in csv.DictReader(f))
    assert kinds == ["false_positive", "missed"]
