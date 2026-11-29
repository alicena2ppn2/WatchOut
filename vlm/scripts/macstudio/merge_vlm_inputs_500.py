
# merge_vlm_inputs_500.py

import argparse
import json
import os
import unicodedata
from collections import Counter
from pathlib import Path


def norm(value):
    return unicodedata.normalize("NFC", str(value))


def load_json(path):
    with path.open(encoding="utf-8-sig") as f:
        data = json.load(f)

    if not isinstance(data, list):
        raise ValueError(f"JSON 리스트 아님: {path}")

    return data


def resolve_frame(original, dataset_root):
    path = Path(original).expanduser()

    # 기존 절대경로가 현재 컴퓨터에서 유효한 경우
    if path.is_file():
        return path.resolve()

    parts = [norm(part) for part in path.parts]

    if "WatchOut_dataset" in parts:
        index = parts.index("WatchOut_dataset")
        relative = Path(*path.parts[index + 1:])
        candidate = dataset_root / relative

    elif not path.is_absolute():
        candidate = dataset_root / path

    else:
        raise FileNotFoundError(
            f"이미지 경로 변환 불가: {original}"
        )

    if not candidate.is_file():
        raise FileNotFoundError(
            f"이미지 없음: {candidate}"
        )

    return candidate.resolve()


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--existing-json", type=Path, required=True
    )
    parser.add_argument(
        "--new-json", type=Path, required=True
    )
    parser.add_argument(
        "--dataset-root", type=Path, required=True
    )

    args = parser.parse_args()

    root = args.dataset_root.expanduser().resolve()

    old = load_json(args.existing_json)
    new = load_json(args.new_json)

    if len(old) != 426 or len(new) != 74:
        raise RuntimeError(
            f"수량 불일치: 기존 {len(old)}, 신규 {len(new)}"
        )

    merged = old + new
    ids = [norm(x["video_id"]) for x in merged]

    if len(ids) != len(set(ids)):
        raise RuntimeError("영상 ID 중복 발견")

    total_frames = 0

    for item in merged:
        frames = item.get("frames", [])

        if len(frames) != 16:
            raise RuntimeError(
                f"16프레임 아님: {item['video_id']}"
            )

        frame_ids = [
            frame["frame_id"] for frame in frames
        ]

        if len(frame_ids) != len(set(frame_ids)):
            raise RuntimeError(
                f"frame_id 중복: {item['video_id']}"
            )

        for frame in frames:
            image = resolve_frame(
                frame["frame_path"], root
            )

            if image.stat().st_size == 0:
                raise RuntimeError(
                    f"빈 이미지: {image}"
                )

            frame["frame_path"] = str(image)
            total_frames += 1

    groups = Counter(
        x["dataset_group"] for x in merged
    )

    classes = Counter(
        x.get("class", x.get("source_class", "UNKNOWN"))
        for x in merged
    )

    expected = {
        "theft": 100,
        "damage": 100,
        "smoking": 100,
        "dumping": 100,
        "normal_purchase": 100,
    }

    if len(merged) != 500:
        raise RuntimeError("총 500개가 아닙니다.")

    if groups != {"normal": 100, "abnormal": 400}:
        raise RuntimeError(
            f"정상/이상행동 수량 오류: {groups}"
        )

    for category, count in expected.items():
        if classes[category] != count:
            raise RuntimeError(
                f"{category}: {classes[category]}개 "
                f"(기대 {count}개)"
            )

    output = (
        root / "inference_ready_500"
        / "vlm_inputs_500.json"
    )
    output.parent.mkdir(parents=True, exist_ok=True)

    temp = output.with_name(output.name + ".tmp")

    with temp.open("w", encoding="utf-8") as f:
        json.dump(merged, f, ensure_ascii=False, indent=2)

    os.replace(temp, output)

    print("\n========== 최종 검증 ==========")
    print("영상:", len(merged))
    print("정상/이상행동:", dict(groups))
    print("유형별:", dict(classes))
    print("입력 이미지:", total_frames)
    print("중복 ID:", 0)
    print("누락 이미지:", 0)
    print("\n✅ 500개 통합 완료!")
    print("저장:", output)


if __name__ == "__main__":
    main()
