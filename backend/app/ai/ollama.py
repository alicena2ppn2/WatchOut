"""Windows/CPU inference through the local Ollama API."""
import base64
import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.ai.interfaces import ModuleInfo, Providers
from app.ai.local import MlxAnalyzer, MlxVerifier, UniformPreprocessor, _inference_lock
from app.ai.rag_adapter import RagReportGenerator, RagRetriever
from app.config import settings
from app.services import storage


def generate(prompt, frames):
    if not frames:
        raise RuntimeError("Ollama 입력 프레임이 없습니다")
    images = [base64.b64encode(storage.resolve(f.storage_key).read_bytes()).decode("ascii") for f in frames]
    payload = {"model": settings.ollama_model, "stream": False, "think": False,
               "format": {"type": "array", "items": {"type": "object"}},
               "messages": [{"role": "user", "content": prompt, "images": images}],
               "options": {"temperature": 0, "num_ctx": settings.ollama_num_ctx,
                           "num_predict": settings.vlm_max_tokens}}
    request = Request(settings.ollama_url.rstrip("/") + "/api/chat",
                      data=json.dumps(payload).encode("utf-8"),
                      headers={"Content-Type": "application/json"}, method="POST")
    try:
        with _inference_lock, urlopen(request, timeout=settings.ollama_timeout_sec) as response:
            result = json.load(response)
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"Ollama 응답 오류 {exc.code}: {detail}") from exc
    except (URLError, TimeoutError) as exc:
        raise RuntimeError(f"Ollama 연결 실패: {exc}. Ollama 실행과 모델 다운로드를 확인하세요") from exc
    content = (result.get("message") or {}).get("content")
    if not result.get("done") or not isinstance(content, str) or not content.strip():
        raise RuntimeError("Ollama의 최종 분석 응답이 없습니다. Instruct 모델과 VLM_MAX_TOKENS 설정을 확인하세요")
    return content


class LaptopPreprocessor(UniformPreprocessor):
    def run(self, video, options):
        return super().run(video, {"segment_count": 1, "num_frames": 2, **options})


class OllamaAnalyzer(MlxAnalyzer):
    @property
    def info(self):
        return ModuleInfo(name="ollama-vlm", model_version=settings.ollama_model, prompt_version="web-v1")

    def _generate(self, prompt, frames):
        return generate(prompt, frames)


class OllamaVerifier(MlxVerifier):
    @property
    def info(self):
        return ModuleInfo(name="ollama-frame-verifier", model_version=settings.ollama_model,
                          prompt_version="verify-web-v1")

    def _generate(self, prompt, frames):
        return generate(prompt, frames)


def build_ollama_providers():
    retriever = RagRetriever()
    return Providers(name="ollama+rag", preprocessor=LaptopPreprocessor(), vlm=OllamaAnalyzer(),
                     verifier=OllamaVerifier(), retriever=retriever,
                     report_generator=RagReportGenerator(retriever))
