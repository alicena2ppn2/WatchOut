# B2·B3 프레임 추출 (균등 8장 + 변화량 8장)

영상마다 16장을 **한 번만** 뽑고, B2·B3 모두 같은 입력 JSON(`inputs_B2_B3.json`)으로 `run_vlm_batch.py`를 돌린다. `run_vlm_batch.py`는 수정하지 않는다.

현재 실험 기준은 `selection_750` v2의 750개 영상(Dev 500개, Test 250개)이며, 이 문서의 B2·B3 프레임 추출은 해당 분할의 입력을 만드는 절차입니다. 초기 400개 입력 패키지와 별도 실행 결과는 최종 데이터 수에 포함하지 않습니다.

## 선택 방식
1. 원본 MP4에서 처음·끝을 포함한 **균등 8장**
2. 영상 전체를 순서대로 읽으며 약 0.5초마다 160×90 회색조로 줄이고, 직전 분석 화면과의 **평균 절대 픽셀 차이** 계산
3. 차이가 큰 순서로 **추가 8장** (이미 고른 프레임과 0.5초 이상 떨어진 것만)
4. 후보가 부족한 짧은 영상은 가장 긴 빈 구간의 가운데로 채우고 `gap_fill`로 기록. 원본이 16프레임 미만이면 `errors.csv`에 기록
5. 16장을 원본 시간순으로 정렬해 960×540, JPEG 품질 85로 저장

XML 사건 구간이나 행동 정답은 읽지 않는다.

## 파일
| 파일 | 용도 |
|---|---|
| `select_frames_b2b3.py` | 추출 + 입력 JSON 생성 |
| `check_b2b3.py` | 16장 열림·시간순·중복·선택 기록·해시 검사 |

필요 패키지: `pip install opencv-python pillow`

## 출력 (`--out` 폴더)
```
inputs_B2_B3.json                       ← run_vlm_batch.py --input (B2·B3 공통)
frames/<video_id>/frame_<원본프레임번호6자리>.jpg   영상당 16장
selection/<video_id>.json               ← 원본 프레임 번호·시간·선택 이유(uniform/motion/gap_fill)·변화량·해시
errors.csv, SUMMARY.json, READY.json(오류 0건일 때만 생성)
```
입력 JSON은 기존 균등 16장 입력과 같은 형식이다. 최상위는 리스트이고, 프레임마다 `frame_id`(`f_` + 원본 프레임 번호 6자리), `timestamp_sec`, `frame_path`가 들어간다.
`duration_sec`는 기본으로 넣지 않는다. 넣으면 `run_vlm_batch.py`가 프롬프트에 영상 길이를 추가해서 B0·B1과 조건이 달라진다.
B0·B1 입력에 `duration_sec`가 있었다면 `--with-duration`을 붙인다.

**`--out`은 SSD의 `WatchOut_dataset` 폴더 안에 둔다.** 그래야 SSD 이름이나 마운트 위치가 바뀌어도 `run_vlm_batch.py`가 `--dataset-root` 기준으로 사진을 찾는다.
`--out`은 새 폴더여야 한다(기존 결과 보존). 중간에 끊겼으면 같은 명령에 `--resume`을 붙인다.

## 맥 실행 순서
```bash
DS="/Volumes/<SSD이름>/<...>/WatchOut_dataset"      # 평소 --dataset-root 로 쓰는 폴더
SRC="/Volumes/<SSD이름>/<원본MP4폴더>"               # 하위 폴더까지 <video_id>.mp4 검색

# 1) 영상 1개로 먼저 시험
python3 select_frames_b2b3.py --ids-csv dev_ids.csv --video-root "$SRC" --out "$DS/b2b3_test1" --limit 1
python3 check_b2b3.py --out "$DS/b2b3_test1" --dataset-root "$DS"
python3 run_vlm_batch.py --input "$DS/b2b3_test1/inputs_B2_B3.json" --dataset-root "$DS" \
    --prompt-dir prompts --prompt A --experiment B2 --split dev --output results/test1_B2.jsonl --dry-run
python3 run_vlm_batch.py --input "$DS/b2b3_test1/inputs_B2_B3.json" --dataset-root "$DS" \
    --prompt-dir prompts --prompt A --experiment B2 --split dev --output results/test1_B2.jsonl --limit 1

# 2) 개발 CSV 전체
python3 select_frames_b2b3.py --ids-csv dev_ids.csv --video-root "$SRC" --out "$DS/b2b3_dev"
python3 check_b2b3.py --out "$DS/b2b3_dev" --dataset-root "$DS"

# 3) 추론: 입력 파일은 B2·B3 동일, 프롬프트만 다름
python3 run_vlm_batch.py --input "$DS/b2b3_dev/inputs_B2_B3.json" --dataset-root "$DS" \
    --prompt-dir prompts --prompt A --experiment B2 --split dev --output results/B2_dev.jsonl
python3 run_vlm_batch.py --input "$DS/b2b3_dev/inputs_B2_B3.json" --dataset-root "$DS" \
    --prompt-dir prompts_Dv2 --prompt <D v2를 저장한 이름> --experiment B3 --split dev --output results/B3_dev.jsonl
```
- `run_vlm_batch.py`는 `--prompt`로 A/B/C만 받는다. B3는 D v2를 B1에서 쓴 것과 같은 폴더·파일 이름으로 지정한다.
- 맥 두 대로 나눌 때는 CSV를 둘로 나눈 뒤, 각자 다른 `--out` 폴더로 추출하고 그 폴더의 `inputs_B2_B3.json`으로 돌린다.

## 참고
- 60초·10fps 원본 1개 추출에 약 9초.
- `run_vlm_batch.py`는 사진마다 `frame_id`와 `timestamp_sec`를 프롬프트에 넣으므로, B2처럼 간격이 고르지 않아도 모델이 각 사진의 시점을 안다.
