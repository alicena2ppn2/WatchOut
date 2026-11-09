"""백엔드 교체용 RagReportGenerator — backend/app/ai/rag_adapter.py의 같은 이름 클래스를 이것으로 바꾼다.

같은 파일의 RagRetriever가 보관한 RAG 결과(context[event_id]["result"])로 리포트 출력을 만든다
(rag/src/report_generator.build_report). RAG를 다시 부르지 않으며, 보관한 결과가 없으면 오류로 리포트를 실패시킨다.

출력 (docs/rag_output_schema.md '리포트 생성 출력'):
- guidance: 근거 법령(kind=law) -> 대응 절차(kind=procedure). 각 항목 title, text, chunk_ids
- warnings: 주의사항 (RAG 경고 + 면책 문구). 근거가 없어도 그대로 보여 준다

── 백엔드 쪽 함께 바꿀 곳 (kind·title을 화면까지 전달) ─────────────────────
1) app/ai/interfaces.py
       @dataclass
       class GuidanceDraft:
           text: str
           chunk_ids: list[str]
           kind: str | None = None    # "law"(근거 법령) / "procedure"(대응 절차)
           title: str | None = None   # 조문 이름(고른 항 포함) / 절차 단계 이름
2) app/services/pipeline.py  run_report
       guidance.append({"text": g.text, "citation_ids": [s.id for s in cited],
                        "kind": g.kind, "title": g.title})
3) tests/test_rag_adapter.py  안내 문장·경고 기대값 (아래 '바뀌는 점')

1)을 하기 전에도 이 클래스는 동작한다 (kind는 빠지고, title은 text 첫 줄로 들어간다).

── 기존 임시 템플릿과 바뀌는 점 ─────────────────────────────────────────
- 법령 text: 제목 한 줄 -> "해당 행위에 적용될 수 있는 조문입니다 (시행일 기준)." + 고른 항 원문
  (+ 검색 조문이면 사람 검토 안내). 제목은 title로 분리 (예: "국민건강증진법 제9조(금연을 위한 조치) 제4항·제7항·제8항")
- 절차 text: 단계 이름 -> 절차 본문. 단계 이름은 title로 분리
- warnings: 안내가 1건 이상이면 끝에 면책 문구가 붙는다
- 법령 미보유 유형(covered=False)은 조문을 안내하지 않는다 (임시 템플릿의 "인용하지 마세요" 규칙과 같음)
- 법령 안내는 기본 2건 (options["report_max_laws"])
"""
from dataclasses import fields
from typing import Any

from app.ai.interfaces import GuidanceDraft, ModuleInfo, ReportDraft

# rag_adapter.py 안에 넣을 때는 아래 두 줄 대신 같은 파일의 load_retrieve_fn, RagRetriever를 그대로 쓴다.
from app.ai.rag_adapter import RagRetriever, load_retrieve_fn  # noqa: E402

_GUIDANCE_FIELDS = {f.name for f in fields(GuidanceDraft)}


def _draft(g: dict) -> GuidanceDraft:
    """GuidanceDraft에 title 필드가 아직 없으면 제목을 text 첫 줄로 넣어 정보가 빠지지 않게 한다."""
    if "title" not in _GUIDANCE_FIELDS and g.get("title"):
        g = g | {"text": f"{g['title']}\n{g['text']}"}
    return GuidanceDraft(**{k: v for k, v in g.items() if k in _GUIDANCE_FIELDS})


class RagReportGenerator:
    """BE-09 대응 안내 — RAG 결과의 근거 법령·대응 절차·주의사항을 구조화해 옮긴다 (LLM 미사용)."""

    info = ModuleInfo(name="rag-template-report", model_version=None, prompt_version="rag-template-2",
                      is_mock=False)

    def __init__(self, retriever: RagRetriever):
        self.retriever = retriever

    def generate(self, event, hits, options: dict[str, Any]) -> ReportDraft:
        ctx = self.retriever.context.pop(event.event_id, None)
        if not ctx or not ctx.get("result"):
            # 다시 검색하면 confidence 없이 검색돼 결과가 달라질 수 있으므로, 조용히 넘어가지 않고 실패시킨다.
            raise RuntimeError(f"검색 단계의 RAG 결과가 보관되지 않았습니다 (event_id={event.event_id})")
        load_retrieve_fn()  # rag/ 경로를 sys.path에 올린다 (search에서 이미 올렸으면 그대로)
        from src.report_generator import build_report  # type: ignore[import-not-found]

        out = build_report(ctx["result"], [h.chunk_id for h in hits],
                           max_laws=int(options.get("report_max_laws") or 2))
        return ReportDraft(guidance=[_draft(g) for g in out["guidance"]], warnings=out["warnings"])
