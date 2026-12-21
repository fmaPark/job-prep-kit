#!/usr/bin/env python3
"""한 건씩 빼기로 graph 방식과 keyword 방식을 비교한다 (recall@k, 읽는 글자 수).

사용: python3 eval.py [--root R] [--k 1,3,5] [--out O] [--graph JSON]
"""
import argparse
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load_retrieve():
    spec = importlib.util.spec_from_file_location("retrieve", str(HERE / "retrieve.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


R = _load_retrieve()


def prune_graph(graph, app_id):
    """app_id 지원 건의 requires·maps·Requirement와 그 폴더 Document의 uses를 지운 사본."""
    drop_req = {n["id"] for n in graph["nodes"] if n["kind"] == "Requirement" and n.get("application") == app_id}
    drop_doc = {n["id"] for n in graph["nodes"] if n["kind"] == "Document" and n.get("application") == app_id}
    nodes = [n for n in graph["nodes"] if n["id"] not in drop_req]
    edges = []
    for e in graph["edges"]:
        if e["kind"] == "requires" and e["source"] == app_id:
            continue
        if e["kind"] == "maps" and e["source"] in drop_req:
            continue
        if e["kind"] == "uses" and e["source"] in drop_doc:
            continue
        edges.append(e)
    return {"nodes": nodes, "edges": edges}


def keyword_rank(graph, root, text):
    q = R.tokens(text)
    out = []
    for n in graph["nodes"]:
        if n["kind"] != "Experience":
            continue
        try:
            body = (Path(root) / n["path"]).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        s = len(q & R.tokens(body))
        if s > 0:
            out.append((n["id"], s))
    out.sort(key=lambda t: (-t[1], t[0]))
    return [i for i, _ in out]


def graph_rank(pruned, text, app_id):
    return [c["experience"] for c in R.score_requirement(pruned, text, app_id)]


def evaluate(graph, root, ks):
    """결과 dict. 계산할 수 없으면 {"status": "skipped", "reason": ...}."""
    reqs_by_app = {}
    for n in graph["nodes"]:
        if n["kind"] == "Requirement":
            reqs_by_app.setdefault(n["application"], []).append(n)
    targets = sorted(a for a, rs in reqs_by_app.items() if any(not r.get("gap") for r in rs))
    if len(targets) < 2:
        return {"status": "skipped",
                "reason": "평가 대상 지원 건이 %d건입니다. 한 건씩 빼기에는 요구사항과 대응 경험이 있는 지원 건이 2건 이상 필요합니다." % len(targets)}
    answers = {}
    for e in graph["edges"]:
        if e["kind"] == "maps":
            answers.setdefault(e["source"], set()).add(e["target"])
    chars = {n["id"]: R.file_chars(root, n["path"]) for n in graph["nodes"] if n["kind"] == "Experience"}

    methods = ("graph", "keyword")
    acc = {m: {"recall": {k: 0.0 for k in ks}, "chars": {k: 0.0 for k in ks}} for m in methods}
    no_cand = {m: 0 for m in methods}   # 후보가 하나도 없던 요구사항 수 (글자 0은 '덜 읽음'이 아니다)
    count = 0
    for app in targets:
        pruned = prune_graph(graph, app)
        for r in sorted(reqs_by_app[app], key=lambda n: n["id"]):
            if r.get("gap"):
                continue
            truth = answers.get(r["id"], set())
            if not truth:
                continue
            count += 1
            ranks = {"graph": graph_rank(pruned, r["text"], app),
                     "keyword": keyword_rank(graph, root, r["text"])}
            for m in methods:
                if not ranks[m]:
                    no_cand[m] += 1
                for k in ks:
                    top = ranks[m][:k]
                    acc[m]["recall"][k] += len(set(top) & truth) / len(truth)
                    acc[m]["chars"][k] += sum(chars.get(x, 0) for x in top)
    if count == 0:
        return {"status": "skipped", "reason": "대응 경험이 있는 요구사항이 0개입니다."}
    metrics = {m: {str(k): {"recall": round(acc[m]["recall"][k] / count, 4),
                            "chars": round(acc[m]["chars"][k] / count, 1)} for k in ks}
               for m in methods}
    return {"status": "ok", "k": list(ks), "applications": len(targets), "requirements": count,
            "metrics": metrics, "no_candidates": no_cand}


def format_table(res):
    if res["status"] != "ok":
        return "평가를 건너뜁니다: " + res["reason"]
    ks = res["k"]
    head = "%-8s" % "방식" + "".join("  recall@%-3d 글자@%-3d" % (k, k) for k in ks)
    lines = ["평가한 지원 건 %d · 요구사항 %d (한 건씩 빼기)" % (res["applications"], res["requirements"]), head]
    for m in ("graph", "keyword"):
        row = "%-8s" % m
        for k in ks:
            v = res["metrics"][m][str(k)]
            row += "  %-10.3f %-8.0f" % (v["recall"], v["chars"])
        lines.append(row)
    nc = res.get("no_candidates") or {}
    lines.append("후보 없음: " + " · ".join("%s %d/%d" % (m, nc.get(m, 0), res["requirements"])
                                         for m in ("graph", "keyword")))
    lines.append("(요구사항 단위 평균. 글자@k = 상위 k개 경험 파일 글자 수 합의 평균. "
                 "후보가 없으면 글자 0으로 세므로, 글자 수는 재현율과 함께 읽는다. 표본이 작으면 값도 불안정하다.)")
    return "\n".join(lines)


def parse_ks(s):
    ks = sorted({int(x) for x in s.split(",") if x.strip()})
    if not ks or ks[0] < 1:
        raise ValueError("k는 1 이상의 정수 목록이어야 합니다: %r" % s)
    return ks


def main(argv=None):
    ap = argparse.ArgumentParser(description="graph vs keyword 한 건씩 빼기 평가")
    ap.add_argument("--root", default=str(HERE), help="번들 경로 (기본: 스크립트 폴더)")
    ap.add_argument("--k", default="1,3,5")
    ap.add_argument("--out", help="JSON 결과를 쓸 파일")
    ap.add_argument("--graph", help="그래프 JSON 경로 (build-graph.py 대신)")
    a = ap.parse_args(argv)
    try:
        ks = parse_ks(a.k)
        graph = R.load_graph(a.root, a.graph)
    except Exception as e:  # noqa: BLE001
        print("실행할 수 없습니다: %s" % e, file=sys.stderr)
        return 1
    res = evaluate(graph, a.root, ks)
    print(format_table(res))
    if a.out:
        Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                               encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
