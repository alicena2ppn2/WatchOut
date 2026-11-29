# Windows 노트북 실행

Intel Core Ultra 7 / RAM 16GB 환경의 시작 설정입니다. Ollama를 설치하고 실행한 뒤:

```powershell
ollama pull qwen3-vl:2b-instruct
```

저장소 루트에서 준비합니다.

```powershell
python -m venv .venv
& .\.venv\Scripts\python.exe -X utf8 -m pip install -r backend/requirements-dev.txt -r rag/requirements.txt
& .\.venv\Scripts\python.exe rag/build_kb.py
cd backend
Copy-Item .env.example .env # 최초 설정에만 실행
```

backend/.env의 `AI_PROVIDER=ollama+rag`, `OLLAMA_MODEL=qwen3-vl:2b-instruct`를 설정합니다.
`2b` 기본 태그는 Thinking 모델이므로 `2b-instruct`를 명시합니다.
맥의 MLX 설정은 필요 없습니다. 기본은 영상 전체 1구간에서 2프레임만 추출하는 연결 확인용입니다.
짧은 행동을 놓칠 수 있으며 모델 정확도 평가나 전체 영상 감시를 대신하지 않습니다.
실험 시 API config에서 구간·프레임 수를 조절할 수 있습니다.

```powershell
& ..\.venv\Scripts\python.exe -m alembic upgrade head
& ..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

별도 터미널에서 frontend로 이동해 `npm install`, `npm run dev`를 실행하고
http://localhost:5173 에 접속합니다. 업로드부터 분석·검증·화면 표시는 자동이며,
사건 승인 후 실제 RAG 검색과 리포트 생성이 이어집니다.

Ollama 모델과 RAG 임베딩 모델은 각각 다운로드가 필요합니다. CPU 추론은 느릴 수 있습니다.
웹 대기 한도(15분)를 넘으면 서버가 계속 실행 중일 수 있으므로 최근 분석 결과에서 다시 확인하세요.
모델은 Ollama가 관리하므로 Windows .venv나 모델 폴더를 MLX용으로 복사하지 않습니다.
