# VLM 배치 추론

맥(학교 서버)에서 VLM을 일괄로 돌리고, 결과를 백엔드가 그대로 가져갈 수 있는 JSONL로 저장합니다.
실행 순서 전체는 [backend/docs/mac_runbook.md](../../backend/docs/mac_runbook.md)에 있습니다.

현재 VLM 실험의 기준 분할은 `selection_750` v2(전체 750개, Dev 500개, Test 250개)입니다. 아래 예시는 초기 400개 baseline 입력을 재현하는 명령이며, 현재 750개 입력과 분할 기록은 [`../experiments/selection_750/`](../experiments/selection_750/)에 보존합니다.

```bash
python vlm/batch/run_batch.py --inputs data/manifests/400/vlm_inputs_400.json --prompt vlm/batch/prompts/basic.txt \
  --prompt-version basic --experiment B0 --out results/vlm_B0.jsonl --backend mlx --model <모델> --limit 15
```

| 옵션 | 설명 |
|---|---|
| `--backend` | `mlx` (mlx-vlm) / `transformers` (PyTorch MPS) / `dummy` (모델 없이 형식 확인) |
| `--prompt` | 프롬프트 템플릿. `{video_id}` `{duration_sec}` `{frame_list}` `{frame_ids}` `{segments}` 자리에 값이 들어감 |
| `--path-map OLD=NEW` | 입력의 프레임 경로를 맥 경로로 바꿈 |
| `--durations` | 입력에 `duration_sec`가 없을 때 영상 길이 파일 |
| `--max-retries` | 형식 오류일 때 다시 추론할 횟수 (기본 1) |
| `--limit`, `--videos` | 일부만 실행 |

- 한 건마다 JSONL에 바로 저장되고, 다시 실행하면 끝난 영상은 건너뜁니다.
- 출력은 백엔드 가져오기와 같은 규칙으로 검사합니다. 없는 frame_id, 영상 길이를 넘는 시간, 잘못된 유형은 `invalid`로 기록됩니다.
- 모델 원문(`raw_text`)을 남기므로 규칙이 바뀌어도 다시 추론하지 않고 다시 가져올 수 있습니다.
- `mlx`, `transformers`는 맥에서 아직 실행해 보지 않았습니다. 처음에는 `--limit 1`로 확인하세요.
