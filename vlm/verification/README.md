# 근거 검증 (Evidence Verification)

VLM이 낸 이상행동 사건의 **주장(claim)마다** 근거 프레임에서 실제로 보이는지 VLM으로 판정한다
(`SUPPORTED` / `CONTRADICTED` / `INSUFFICIENT`). 결과는 백엔드 `import_verifications` 형식으로 저장한다.

현재 VLM 실험의 기준 분할은 `selection_750` v2(전체 750개, Dev 500개, Test 250개)입니다. 이 모듈은 해당 추론 결과의 주장·근거 검증을 담당하며, 초기 400개 입력 패키징과는 별도 실행 계열로 관리합니다.

검증 모듈 자체는 구현 완료 상태입니다. `verify_core.py`의 규칙 사전 검사·출력 파싱·사건 종합, `run_verify.py`의 모델 실행, `summarize.py`의 strict/majority 요약, `test_verify.py`의 오프라인 및 백엔드 호환 테스트가 포함됩니다. 다만 이 저장소에 보존된 `selection_750` 결과 목록에는 모델 기반 `verify_*.jsonl` 실행 산출물이 없으므로, 전체 750개 Claim 검증이 완료되었다고 표기하지 않습니다.

| 파일 | 내용 |
|---|---|
| [criteria.md](criteria.md) | 판정 기준 초안 |
| [prompts/verify_v1.txt](prompts/verify_v1.txt) | 검증 프롬프트 (`{frame_list}`, `{claims}`) |
| `verify_core.py` | 사건 추출, 규칙 사전 검사, 프롬프트, 출력 파싱·채움, 사건 종합 미리보기 (모델 없음) |
| `run_verify.py` | 맥 일괄 실행 → 검증 결과 JSONL |
| `perturb_claims.py` | 일부러 틀린 주장 만들기 (환각 검출률 측정) |
| `summarize.py` | 판정 분포, 사건 유형별 strict vs majority, 환각 검출률 |
| `test_verify.py` | 오프라인 테스트 (+ 백엔드 import 호환) |

추가 의존성 없음. 모델 백엔드(`mlx`, `transformers`)는 `vlm/batch/run_batch.py`의 것을 그대로 불러 쓴다.

## 맥 실행 순서 (VLM 일괄 추론 다음, 저장소 루트에서)

```bash
# 0) 리허설: 모델 없이 형식만 확인 (판정은 전부 INSUFFICIENT)
python vlm/verification/run_verify.py --inputs vlm_inputs.json --vlm-results results/vlm_B0.jsonl \
  --experiment B0 --out results/verify_TEST.jsonl --backend dummy --limit 2

# 1) 실제 검증 — 처음에는 --limit 1로 모델이 뜨는지 확인
#    --model을 비우면 VLM 결과와 같은 모델을 쓴다. 맥락 프레임은 기본 0 (근거 프레임만)
python vlm/verification/run_verify.py --inputs vlm_inputs.json --vlm-results results/vlm_B0.jsonl \
  --experiment B0 --out results/verify_B0.jsonl --backend mlx --path-map <입력 경로>=<맥 경로>

# 2) 요약 (사건 유형별 strict/majority, majority로 바꾸면 새로 SUPPORTED가 되는 사건 수)
python vlm/verification/summarize.py results/verify_B0.jsonl

# 3) 백엔드에 붙이기 (backend/에서, VLM 결과를 import_vlm_results로 먼저 가져온 뒤)
python -m app.scripts.import_verifications --experiment B0 --file ../results/verify_B0.jsonl

# (선택) 맥락 프레임 비교: INSUFFICIENT가 많으면 1로 한 번 더 돌려 파일별로 비교
python vlm/verification/run_verify.py ... --context-frames 1 --out results/verify_B0_ctx1.jsonl
python vlm/verification/summarize.py results/verify_B0.jsonl results/verify_B0_ctx1.jsonl

# (선택) 환각 검출률 — perturbed 결과는 측정 전용, 백엔드에 가져오지 않는다
python vlm/verification/perturb_claims.py --inputs vlm_inputs.json --vlm-results results/vlm_B0.jsonl \
  --out results/vlm_B0_perturbed.jsonl
python vlm/verification/run_verify.py ... --vlm-results results/vlm_B0_perturbed.jsonl \
  --out results/verify_B0_perturbed.jsonl
python vlm/verification/summarize.py results/verify_B0_perturbed.jsonl
```

- `run_batch.py`와 같은 `--path-map`, `--videos`, `--limit`, `--max-retries`를 쓴다.
- 한 건마다 바로 저장된다. 멈추면 같은 명령으로 다시 실행하면 끝난 사건(`ok`·`filled`)은 건너뛴다.
- 검증 결과는 VLM 결과와 같은 `--experiment` ID로 저장해야 백엔드가 사건을 찾는다.

## 출력 1줄 (사건 1건)

```json
{"video_id": "C_3_12_1", "segment_id": "C_3_12_1_full", "start_sec": 12.0, "end_sec": 31.0,
 "event_type": "unpaid_exit",
 "verdicts": [{"claim_id": "c1", "verdict": "SUPPORTED", "reason": "f_0012에서 ...", "source": "model"},
              {"claim_id": "c2", "verdict": "INSUFFICIENT", "reason": "근거 프레임이 없어 ...", "source": "rule"}],
 "status": "ok", "preview_strict": "INSUFFICIENT", "preview_majority": "INSUFFICIENT",
 "latency_sec": 3.1, "model_calls": 1, "model_version": "...", "prompt_version": "verify_v1",
 "experiment_id": "B0", "context_frames": 0, "frame_ids_shown": ["f_0012", "f_0018"], "raw_text": "...",
 "errors": []}
```

- 백엔드가 읽는 것: `video_id`, `start_sec`, `end_sec`, `event_type`, `verdicts[].claim_id/verdict/reason`, `latency_sec`, `model_version`, `prompt_version`. 나머지는 확인용.
- `source`: `model` / `rule`(규칙 판정) / `filled`(재시도 후에도 빠져서 INSUFFICIENT로 채움).
- `status`: `ok` / `filled` / `error`(모델 호출 실패 — `verdicts`가 비어 백엔드가 invalid로 남김, 다시 실행하면 재시도).
- `preview_*`: 사건 종합 미리보기. 실제 사건 상태는 백엔드 `services/verification.aggregate`가 정한다.

## 테스트

```bash
python vlm/verification/test_verify.py      # 로직 + dummy 일괄 실행 + 백엔드 import 호환 (backend/ 자동 탐색)
```

백엔드 호환 테스트는 백엔드의 `import_results`(VLM 결과) → `import_verifications`(이 폴더의 결과)를 임시 SQLite에서
그대로 돌린다. sqlalchemy, pydantic-settings가 필요하고, cv2가 없으면 테스트 안에서만 대체한다 (영상 길이는 입력값 사용).

## 팀 결정이 필요한 것 (추천과 코드 반영)

| 항목 | 추천 | 코드 반영 | 이유 |
|---|---|---|---|
| 사건 종합 규칙 | B0는 백엔드 현재 규칙(strict) 유지. 결과를 보고 `unpaid_exit`가 부정 주장 때문에 대부분 INSUFFICIENT로 빠지면 majority(반박 0 + 지지 과반)로 바꾸자고 제안 | 백엔드 규칙은 그대로. `summarize.py`가 사건 유형별 strict/majority와 "majority로 바꾸면 새로 SUPPORTED" 수를 보여 줌 | 규칙을 먼저 바꾸면 B0 비교 기준이 흔들림. 분포를 보고 정해야 근거가 있음 |
| 맥락 프레임 | B0는 0. INSUFFICIENT 비율이 높으면 1로 한 번 더 돌려 비교 | `--context-frames` 기본 0, 결과에 `context_frames` 기록, `summarize.py`에 파일 여러 개를 주면 따로 요약 | 이미지 수가 늘면 건당 시간이 늘어남. 효과를 측정한 뒤 결정 |
| `normal` 검증 | 하지 않음 | 이상행동 유형만 검증 (백엔드 `ABNORMAL_TYPES`와 같음) | 주장이 없거나 "아무 일 없음" 같은 부정 주장이라 대부분 INSUFFICIENT. 놓친 이상행동은 정답 라벨 평가에서 잡힘 |
| 검증 모델 | B0는 분석과 같은 모델 + 블라인드 프롬프트 | `--model`을 비우면 VLM 결과의 `model_version`을 씀. 프롬프트에 요약·유형·확신도·불확실 사항을 넣지 않음 | 맥 설치·시간 부담 최소. 자기 검증 편향은 환각 검출률로 확인하고, 높으면 다른 모델을 일부 사건에만 시험 |
