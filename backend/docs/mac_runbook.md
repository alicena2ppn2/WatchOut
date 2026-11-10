# 11/10 맥 실행 순서

맥에서 VLM을 돌리고, 결과를 백엔드로 가져와 채점하기까지의 순서입니다.

## 준비물 (전날까지)

| 준비물 | 담당 | 확인 |
|---|---|---|
| 프레임 JPG + `vlm_inputs_*.json` (`duration_sec` 포함) | 수빈 | 맥 경로와 다르면 `--path-map`으로 바꿈 |
| 프롬프트 파일 (`vlm/batch/prompts/*.txt`) | 다 같이 | `{video_id}` `{duration_sec}` `{frame_list}` 자리표시 포함 |
| 모델 파일·설치 목록 | 윤경 | 현장 다운로드 최소화 |
| 정답 라벨 파일 (dev 15건) | 수빈 | 영상 등록 후 넣음 |
| 검증 프롬프트 | 솔은 | 검증 결과 형식은 아래 4번 |

## 1. 설치 확인 (맥)

```bash
pip install -r backend/requirements.txt
pip install mlx-vlm            # 또는 torch transformers pillow (--backend transformers)
python vlm/batch/run_batch.py --inputs vlm_inputs.json --prompt vlm/batch/prompts/basic.txt \
  --prompt-version basic --experiment TEST --out results/test.jsonl --backend dummy --limit 2
```

`dummy`는 모델 없이 형식만 확인합니다. 결과가 `ok`로 나오면 다음 단계로 갑니다.

## 2. 15건 실행 (맥)

```bash
python vlm/batch/run_batch.py --inputs vlm_inputs.json --prompt vlm/batch/prompts/basic.txt \
  --prompt-version basic --experiment B0 --out results/vlm_B0.jsonl \
  --backend mlx --model <모델 이름 또는 경로> --path-map <입력 경로>=<맥 경로> --limit 15
```

- 한 건마다 바로 저장됩니다. 멈춰도 같은 명령으로 다시 실행하면 이어서 돌아갑니다.
- 화면에 영상마다 `ok`/`invalid`/`error`와 걸린 시간이 나옵니다. **건당 시간을 기록해 전체 일정을 정합니다.**
- 처음에는 `--limit 1`로 모델이 뜨는지만 확인합니다.

## 3. 결과 가져오기 (백엔드)

```bash
cd backend
python -m app.scripts.import_vlm_results --inputs ../vlm_inputs.json --outputs ../results/vlm_B0.jsonl \
  --experiment B0 --prompt-version basic --model-version <모델>
```

데모용으로 근거 이미지와 영상 재생까지 필요하면 `--frames-root <프레임 폴더> --copy-frames --videos-root <MP4 폴더> --copy-videos`를 붙입니다.

## 4. 검증 결과 가져오기 (검증을 돌린 경우)

```bash
python -m app.scripts.import_verifications --experiment B0 --file ../results/verify_B0.jsonl
```

한 줄 형식:
```json
{"video_id": "...", "start_sec": 12.0, "end_sec": 31.0,
 "verdicts": [{"claim_id": "c1", "verdict": "SUPPORTED", "reason": "..."}],
 "latency_sec": 3.1, "model_version": "..."}
```

## 4-1. 승인 → 실제 법령 검색 → 리포트 (RAG)

맥에서 가져온 결과(provider `import`)를 승인하면 `REPORT_PROVIDER`로 검색·리포트를 만듭니다.
기본값 `mock`은 가짜 문서라서, 실제 법령 검색은 아래처럼 켭니다.

```bash
pip install -r ../rag/requirements.txt          # bge-m3 첫 실행 때 약 2GB 다운로드
cd ../rag && python build_kb.py && python export_chunks.py && cd ../backend
python -m app.scripts.seed_rag_documents ../rag/document_chunks.json
REPORT_PROVIDER=mock+rag uvicorn app.main:app   # 또는 .env에 REPORT_PROVIDER=mock+rag
```

사건 승인: `curl -X POST localhost:8000/events/<event_id>/decisions -H "Content-Type: application/json" -d '{"decision":"APPROVED"}'`
→ 응답의 `report_id`로 `curl localhost:8000/reports/<report_id>`. `status`가 `SUCCEEDED`, `guidance`에 조문·절차가 있으면 성공.

## 5. 정답 라벨 넣고 채점 (백엔드)

```bash
uvicorn app.main:app &      # 서버 실행
curl -X POST localhost:8000/labels/import -H "Content-Type: application/json" -d @labels_dev.json
curl "localhost:8000/evaluation?experiment_id=B0&split=dev"
curl "localhost:8000/metrics/summary"
```

## 11/10에 확인할 것

| 확인 | 어디서 |
|---|---|
| 모델 구동 여부, 건당 시간 | 2번 화면 출력, `/metrics/summary`의 `processing_sec` |
| JSON 오류 건수 | 2번 `invalid` 수, 3번 `failed` |
| 정답 대비 초기 결과 | 5번 `vlm` (검증 전), `system` (검증 후) |
| 근거 프레임·판단 보류 | 5번 `evidence`, `abstention` |
| 실행 로그 | `/analysis-jobs/{id}/logs` |
| 승인 후 리포트·법령 출처 | 4-1번 `/reports/{id}`, 실패 시 `/reports/{id}/logs` |
