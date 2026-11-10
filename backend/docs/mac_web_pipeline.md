# Mac Studio에서 웹 → 실제 AI 실행

Mac Studio에서 저장소 전체와 Python 3.12를 준비합니다. 아래 명령은 저장소 루트 기준입니다.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements-dev.txt
python -m pip install mlx-vlm -r rag/requirements.txt
python rag/build_kb.py
cd backend
cp .env.example .env  # 최초 설정에만 실행, 기존 .env는 보존
```

`backend/.env`를 수정합니다. 모델 이름 대신 다운로드한 MLX 모델의 절대 경로도 가능합니다.

```dotenv
AI_PROVIDER=mlx+rag
VLM_MODEL=mlx-community/Qwen3-VL-8B-Instruct-4bit
VLM_MAX_TOKENS=2048
RAG_DIR=../rag
```

backend 디렉터리에서 서버를 실행합니다.

```bash
alembic upgrade head
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

다른 터미널에서 저장소의 frontend 디렉터리로 이동합니다.

```bash
npm install
npm run dev -- --host 0.0.0.0
```

Mac에서 `http://localhost:5173`에 접속해 짧은 영상부터 업로드합니다.
업로드 → 실제 프레임 추출 → MLX 분석 → MLX 주장 검증 → 결과 DB 저장·화면 표시가 자동 실행됩니다.
사건을 승인하면 RAG 검색과 출처를 포함한 리포트 생성이 자동 실행됩니다.
승인은 자동 처리하지 않습니다. 최근 분석 결과에서 가져온 배치 결과도 다시 조회할 수 있습니다.

Windows 브라우저에서 접속하려면 frontend/.env.local에
`VITE_API_URL=http://맥의LAN주소:8000`을 설정하고 프론트 서버를 다시 시작한 뒤
`http://맥의LAN주소:5173`에 접속합니다. 같은 LAN에서 접근할 수 있어야 합니다.
백엔드 `.env`에도 `CORS_ORIGINS=["http://localhost:5173","http://맥의LAN주소:5173"]`를
설정하고 백엔드를 다시 시작합니다.

첫 모델 호출에는 로딩·다운로드 시간이 추가됩니다. 입력 영상마다 기본 3구간·각 8프레임을
균등 추출합니다. 이는 객체 추적이나 체류 감지가 아니며 짧은 행동을 놓칠 수 있습니다.
작업 config의 segment_count/num_frames 또는 후보 구간으로 조절할 수 있습니다.
검증은 같은 VLM의 별도 호출이므로 독립적인 정답 보증이 아닙니다.
모델·검색·출력 형식 오류는 FAILED로 기록되고 mock으로 대체하지 않습니다.
백엔드는 단일 프로세스로 실행하세요. MLX 모델을 캐시하고 호출을 직렬화합니다.
현재 작업은 서버 프로세스 내부 BackgroundTasks이며 재시작 복구·별도 영속 작업 큐는 없습니다.
웹의 분석 대기 한도는 15분이며 시간이 지나도 서버 작업은 계속됩니다. 최근 결과에서 다시 열 수 있습니다.

로컬 자동 테스트는 모델·검색 호출을 대체해 API 연결을 확인합니다.
실제 모델 정확도·메모리·속도와 RAG 인덱스 검색은 Mac에서 별도로 확인해야 합니다.
