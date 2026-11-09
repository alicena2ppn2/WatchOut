"""조문·절차의 출처 정보 (리포트 '출처' 표시용).

RAG 결과의 각 참조와 export_chunks.py 행에 같은 모양으로 붙는다.

    {
      "publisher": "법제처 국가법령정보센터",   # 발행 기관
      "document": "형법",                      # 자료 이름 (법령명 / 매뉴얼 자료명)
      "locator": "제329조(절도)",              # 자료 안의 위치 (조문 / 매뉴얼 섹션)
      "version": "2026. 10. 2. 시행",          # 시행일 / 자료 기준일. 모르면 null
      "url": "https://www.law.go.kr/법령/형법/제329조",   # 원문 링크 (법령명 공백은 %20). 없으면 null
      "file": "data/laws/criminal_code_art329.pdf",       # 지식 베이스에 보관한 원본
      "citation": "형법 제329조(절도), 2026. 10. 2. 시행 (법제처 국가법령정보센터)"  # 그대로 보여 줄 한 줄
    }

매뉴얼 출처는 각 .md의 첫 '## ' 앞에 있는 '- 발행: / - 자료명: / - 기준일: / - 링크:' 줄에서 읽는다.
"""
import re
from functools import lru_cache

import config

LAW_PUBLISHER = "법제처 국가법령정보센터"
LAW_URL = "https://www.law.go.kr/법령/{law_name}/{article_no}"
MANUAL_KEYS = {"발행": "publisher", "자료명": "document", "기준일": "version", "링크": "url"}
MANUAL_LINE_RE = re.compile(r"^-\s*(\S+?)\s*:\s*(.+?)\s*$")


def _citation(src: dict) -> str:
    head = f"{src['document']} {src['locator']}".strip()
    version = f", {src['version']}" if src.get("version") else ""
    return f"{head}{version} ({src['publisher']})"


def law_source(law_name: str, article_no: str, article_title: str | None,
               enforcement: str | None, source_file: str | None) -> dict:
    src = {
        "publisher": LAW_PUBLISHER,
        "document": law_name,
        "locator": f"{article_no}({article_title})" if article_title else article_no,
        "version": f"{enforcement} 시행" if enforcement else None,
        "url": LAW_URL.format(law_name=law_name.replace(" ", "%20"), article_no=article_no),
        "file": f"data/laws/{source_file}" if source_file else None,
    }
    return src | {"citation": _citation(src)}


@lru_cache(maxsize=None)
def _manual_header(source_file: str) -> dict:
    """매뉴얼 .md 머리말(첫 '## ' 앞)의 '- 키: 값' 줄 -> {'publisher', 'document', 'version', 'url'}."""
    path = config.MANUAL_DIR / source_file
    info = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            break
        m = MANUAL_LINE_RE.match(line)
        if m and m.group(1) in MANUAL_KEYS:
            info[MANUAL_KEYS[m.group(1)]] = m.group(2)
    if "publisher" not in info or "document" not in info:
        raise ValueError(f"{path.name}: 머리말에 '- 발행:'과 '- 자료명:' 줄이 필요합니다")
    return info


def manual_source(source_file: str, section: str) -> dict:
    info = _manual_header(source_file)
    src = {
        "publisher": info["publisher"],
        "document": info["document"],
        "locator": section,
        "version": f"{info['version']} 기준" if info.get("version") else None,
        "url": info.get("url"),
        "file": f"data/manuals/{source_file}",
    }
    return src | {"citation": _citation(src)}


def source_for(metadata: dict) -> dict:
    """청크 메타데이터 -> 출처 dict."""
    if metadata["doc_type"] == "law":
        return law_source(metadata["law_name"], metadata["article_no"], metadata.get("article_title"),
                          metadata.get("enforcement") or None, metadata.get("source"))
    return manual_source(metadata["source"], metadata["section"])
