"""RAG 결과 -> 리포트 생성 출력 (백엔드 ReportGenerator.generate가 돌려줄 내용).

LLM을 부르지 않는 결정적 템플릿이다. 안내 문장은 검색된 조문·절차 원문과 지식 베이스 규칙
(EVENT_CONFIG의 경고)에서만 나오고, 범죄 성립이나 유죄 여부를 단정하지 않는다.

출력 (docs/rag_output_schema.md '리포트 생성 출력'):

    {
      "guidance": [                                  # 근거 법령 -> 대응 절차 순
        {"kind": "law", "title": "형법 제329조(절도)", "text": "...", "chunk_ids": ["law:형법 제329조"]},
        {"kind": "procedure", "title": "1단계 접수 - ...", "text": "...", "chunk_ids": ["manual:1단계 접수 - ..."]}
      ],
      "warnings": ["...", "<면책 문구>"]              # 주의사항. 근거 인용 없이 그대로 보여 준다
    }

- 출처: 각 안내의 chunk_ids가 백엔드 report_sources(document_chunks)로 이어진다. 출처 표시 정보는
  RAG 결과·export_chunks.py의 'source'에 있다.
- 백엔드는 chunk_ids가 검색 결과(hits)에 없는 안내를 버리므로, hits 안의 chunk만 인용한다.
- 해당 법령이 지식 베이스에 없는 유형(covered=False)은 조문을 안내하지 않는다 (경고가 "인용하지 마세요").
"""
from src.prompt_formatter import DISCLAIMER, paragraph_label
from src.query_builder import EVENT_CONFIG, resolve_event_type

LAW_LEAD = "해당 행위에 적용될 수 있는 조문입니다"
SEARCH_NOTE = "※ 규칙이 아니라 검색으로 찾은 참고 조문입니다. 사람이 검토한 뒤 적용하세요."


def law_guidance(law: dict) -> dict:
    """legal_references 항목 1개 -> 법령 안내. 일부 항만 고른 조문은 제목에 항을 밝히고 그 항 원문만 넣는다."""
    picked = paragraph_label(law.get("paragraphs", []))
    title = f"{law['law_name']} {law['article_no']}({law['article_title']})" + (f" {picked}" if picked else "")
    lead = LAW_LEAD + (f" ({law['enforcement']} 시행 기준)." if law.get("enforcement") else ".")
    lines = [lead, law["text"]]
    if law.get("match") == "search":
        lines.append(SEARCH_NOTE)
    return {"kind": "law", "title": title, "text": "\n".join(lines), "chunk_ids": [law["chunk_id"]]}


def procedure_guidance(proc: dict) -> dict:
    return {"kind": "procedure", "title": proc["section"], "text": proc["text"], "chunk_ids": [proc["chunk_id"]]}


def build_report(result: dict, hit_ids: list[str], max_laws: int = 2) -> dict:
    """retrieve_for_segment 결과 + 백엔드가 받은 검색 결과 chunk_id -> {'guidance', 'warnings'}.

    max_laws: 법령 안내 최대 개수. 뒤 순위에는 관련 없는 조문이 섞일 수 있어 기본 2개.
    status가 skipped이거나 hits가 비면 guidance는 비지만 warnings는 그대로 돌려준다
    (예: dumping은 해당 법령이 없어 검색 결과가 0건이어도 경고는 리포트에 나간다).
    """
    warnings = list(result.get("warnings", []))
    if result.get("status") != "ok":
        return {"guidance": [], "warnings": warnings}

    allowed = set(hit_ids)
    covered = EVENT_CONFIG.get(resolve_event_type(result["event_type"]), {}).get("covered", True)
    laws = [r for r in result["legal_references"] if r["chunk_id"] in allowed] if covered else []
    procs = [r for r in result["procedure_references"] if r["chunk_id"] in allowed]

    guidance = [law_guidance(r) for r in laws[:max_laws]] + [procedure_guidance(r) for r in procs]
    if guidance:
        warnings.append(DISCLAIMER)
    return {"guidance": guidance, "warnings": warnings}
