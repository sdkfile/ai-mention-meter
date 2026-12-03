"""집계 결과를 사람이 읽는 마크다운으로 바꾼다."""


def _p(v):
    return "측정 불가" if v is None else ("%g%%" % v)


def to_markdown(result, title=None):
    t = result["totals"]
    out = []
    out.append("# %s" % (title or ("AI 언급 측정 " + result["brand"])))
    out.append("")
    out.append("- 대상 도메인: %s" % ", ".join(result["domains"]))
    out.append("- 응답 %d/%d 성공" % (t["ok"], t["answers"]))
    out.append("- 브랜드 언급 %d/%d (%s)" % (t["mention_n"], t["ok"], _p(t["mention_pct"])))
    out.append("- 도메인 인용 %d/%d (%s)" % (t["cited_n"], t["cite_denom"], _p(t["cited_pct"])))
    if t["cost_usd"] is not None:
        out.append("- 비용 $%.4f, 답변 1건당 $%.4f" % (t["cost_usd"], t["cost_per_answer_usd"]))
    if result.get("lint_warnings"):
        out.append("")
        out.append("> 패턴 경고")
        for w in result["lint_warnings"]:
            out.append("> - %s" % w)
    out.append("")

    out.append("## 엔진별")
    out.append("")
    out.append("| 엔진 | 답변 | 언급 | 언급률 | 인용 | 인용률 |")
    out.append("|---|---|---|---|---|---|")
    for e in result["by_engine"]:
        cite = ("%d/%d" % (e["cited_n"], e["cite_denom"])) if e["cite_denom"] else "판정 불가"
        out.append("| %s | %d | %d/%d | %s | %s | %s |" % (
            e["engine"], e["n"], e["mention_n"], e["n"], _p(e["mention_pct"]),
            cite, _p(e["cited_pct"])))
    notes = [e for e in result["by_engine"] if e.get("note")]
    if notes:
        out.append("")
        for e in notes:
            out.append("- %s: %s" % (e["engine"], e["note"]))
    out.append("")

    out.append("## 질문별")
    out.append("")
    out.append("| 언급 | 인용 | 질문 |")
    out.append("|---|---|---|")
    for q in result["by_question"]:
        cite = ("%d/%d" % (q["cited_n"], q["cite_denom"])) if q["cite_denom"] else "판정 불가"
        out.append("| %d/%d | %s | %s |" % (q["mention_n"], q["n"], cite, q["q"]))
    out.append("")

    zero = [q["q"] for q in result["by_question"] if q["n"] and not q["mention_n"]]
    if zero:
        out.append("### 언급 0건 질문")
        out.append("")
        for q in zero:
            out.append("- %s" % q)
        out.append("")

    if result.get("top_cited_domains"):
        out.append("## 많이 인용된 도메인")
        out.append("")
        for d in result["top_cited_domains"]:
            out.append("- %s: 답변 %d건" % (d["domain"], d["answers"]))
        out.append("")
    return "\n".join(out)
