# WatchOut!

무인 점포 CCTV 영상에서 이상상황 의심 구간을 찾아 근거 장면과 함께 설명하고, 공개 법률·신고 절차 문서를 바탕으로 대응 리포트를 만드는 AI Agent입니다.

> 시스템은 의심 구간과 근거만 제시하며, 신고 등 최종 판단은 점주가 합니다.

## Pipeline

```
영상 업로드 → 의심 구간 선정 → 상황 분석(VLM) → 근거 검증 → 점주 승인 → 대응 문서 검색(RAG) → 리포트
```

대상 유형: 절도 · 파손 · 흡연 · 유기 · 장시간 체류

## Structure

| Folder | Role | Stack |
|---|---|---|
| `frontend/` | 업로드, 진행 상태, 리포트 화면 | React |
| `backend/` | API 서버, 분석 작업 관리, DB | FastAPI, SQLite |
| `vlm/` | 구간 선정, 영상 분석 | Qwen3-VL |
| `rag/` | 대응 문서 검색, 근거 검증 | BGE-M3, Chroma, bge-reranker |

데이터·VLM 작업 기록은 다음과 같이 나눠 보존합니다.

| 파트 | 위치 |
|---|---|
| 데이터 전처리 | [`data/preprocessing/`](data/preprocessing/) |
| 데이터 검증 | [`data/validation/`](data/validation/) |
| VLM 추론·프롬프트 | [`vlm/`](vlm/), [`vlm/prompts/`](vlm/prompts/) |
| VLM 평가 | [`vlm/evaluation/`](vlm/evaluation/) |
| VLM 출력 검증 | [`vlm/validation/`](vlm/validation/) |

현재 실험 기준 데이터는 750개(Dev 500개 / Test 250개)이며, 이벤트 그룹 317개와 그룹 누수 0건을 확인했습니다. 초기 400개 입력 패키지는 `data/manifests/400/`에 baseline으로 보존합니다.

## Getting Started

각 폴더의 README

| Module | README |
|---|---|
| Frontend | [frontend/README.md](frontend/README.md) |
| Backend | [backend/README.md](backend/README.md) |
| Data | [data/README.md](data/README.md) |
| VLM | [vlm/README.md](vlm/README.md) |
| RAG | [rag/README.md](rag/README.md) |

실행 가이드

- Mac Studio web AI pipeline: [backend/docs/mac_web_pipeline.md](backend/docs/mac_web_pipeline.md)
- Windows 노트북 실행: [backend/docs/windows_web_pipeline.md](backend/docs/windows_web_pipeline.md)

## 시연 영상

시연 파일을 `docs/demo/`에 두면 아래 링크에서 영상을 열 수 있습니다.

- [이상 상황 영상 분석 시연](docs/demo/WatchOut_abnormal_web_demo_edited.mp4)
- [정상 상황 영상 분석 시연](docs/demo/WatchOut_normal_demo_edited.mp4)

## Branch

- `main`은 데모 가능한 상태만 유지하며, PR로만 병합합니다.
- 각자 파트 브랜치에서 작업하고, 기능 단위가 크면 `backend/upload-api`처럼 분리합니다.
- 작업 전 `main`의 최신 내용을 받아오고, 주 1회 이상 병합합니다.
- 자기 파트 폴더 밖을 수정할 때는 PR에 이유를 적습니다.

## Commit

```
feat: 기능 추가
fix: 버그 수정
docs: 문서 수정
refactor / test / chore
```

## Data

영상, 모델 가중치, `.env`는 저장소에 올리지 않습니다. 공유가 필요하면 팀 드라이브에 두고 경로만 문서에 남깁니다.
