#!/usr/bin/env python3
"""요구사항에 맞는 경험 후보를 그래프에서 찾아 순위로 돌려준다.

근거는 두 가지다: (1) 기술 이름 일치 → 그 기술을 증명하는 경험,
(2) 과거 지원 건에서 비슷한 요구사항에 매핑했던 경험.
정규화한 낱말 겹침만 쓴다. 임베딩 없음. 표준 라이브러리만.

사용:
  python3 retrieve.py applications/<폴더> [--root R] [--k 5] [--out O]
  python3 retrieve.py --text "요구사항 문구" [--text ...]
"""
import argparse
import importlib.util
import json
import re
import sys
import unicodedata
from pathlib import Path

STOPWORDS = {"경험", "능력", "관련", "우대", "필수", "이해", "활용", "기반", "이상", "가능", "보유", "및", "등"}
PAST_MIN_JACCARD = 0.2
HERE = Path(__file__).resolve().parent


def nfc(s):
    return unicodedata.normalize("NFC", s)


def tokens(text):
    """NFC → 소문자 → [0-9a-z가-힣]+ → 길이 2 미만·불용어 제거."""
    s = nfc(text or "").lower()
    return {t for t in re.findall(r"[0-9a-z가-힣]+", s) if len(t) >= 2 and t not in STOPWORDS}


def jaccard(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def load_graph_module(path):
    spec = importlib.util.spec_from_file_location("build_graph", str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_graph(root, graph_path=None):
    """--graph JSON이 있으면 그것을, 없으면 스크립트 옆 build-graph.py로 만든다."""
    if graph_path:
        with open(graph_path, encoding="utf-8") as f:
            return json.load(f)
    bg = HERE / "build-graph.py"
    if not bg.exists():
        raise RuntimeError("build-graph.py를 스크립트 옆에서 찾지 못했습니다 (%s). "
                           "--graph <json>으로 그래프 파일을 직접 줄 수 있습니다." % bg)
    return load_graph_module(bg).build_graph(root)


def _index(graph):
    nodes = {n["id"]: n for n in graph["nodes"]}
    exps = {i: n for i, n in nodes.items() if n["kind"] == "Experience"}
    skills = {i: n for i, n in nodes.items() if n["kind"] == "Skill"}
    reqs = {i: n for i, n in nodes.items() if n["kind"] == "Requirement"}
    demo = {}  # skill id -> [experience id]
    maps = {}  # requirement id -> [experience id]
    for e in graph["edges"]:
        if e["kind"] == "demonstrates":
            demo.setdefault(e["target"], []).append(e["source"])
        elif e["kind"] == "maps":
            maps.setdefault(e["source"], []).append(e["target"])
    return exps, skills, reqs, demo, maps


def app_folder_name(app_id):
    return app_id.rsplit("/", 1)[-1]


def score_requirement(graph, text, target_app=None):
    """한 요구사항 문구에 대한 후보 [{experience, score, reasons}] (점수 내림차순, 동점 id 순)."""
    exps, skills, reqs, demo, maps = _index(graph)
    q = tokens(text)
    scores, reasons = {}, {}

    def add(x, val, why):
        if x not in exps:
            return
        scores[x] = scores.get(x, 0.0) + val
        reasons.setdefault(x, []).append(why)

    for sid in sorted(skills):
        name = skills[sid]["name"]
        st = tokens(name)
        if not st:
            continue
        overlap = q & st
        if not overlap:
            continue
        for x in demo.get(sid, []):
            add(x, len(overlap) / len(st), "기술 '%s' 일치" % name)

    for rid in sorted(reqs):
        r = reqs[rid]
        if target_app is not None and r.get("application") == target_app:
            continue
        j = jaccard(q, tokens(r["text"]))
        if j < PAST_MIN_JACCARD:
            continue
        for x in maps.get(rid, []):
            add(x, j, "%s의 '%s'에 매핑됨" % (app_folder_name(r["application"]), r["text"]))

    out = [{"experience": x, "score": round(s, 4), "reasons": reasons[x]}
           for x, s in scores.items() if s > 0]
    out.sort(key=lambda c: (-c["score"], c["experience"]))
    return out


def file_chars(root, rel):
    p = Path(root) / rel
    try:
        return len(nfc(p.read_text(encoding="utf-8")))
    except (OSError, UnicodeDecodeError):
        return 0


def all_experience_chars(graph, root):
    return sum(file_chars(root, n["path"]) for n in graph["nodes"] if n["kind"] == "Experience")


def retrieve(graph, root, texts, k=5, target_app=None):
    results = []
    paths = set()
    for t in texts:
        cands = score_requirement(graph, t, target_app)[:k]
        results.append({"requirement": t, "candidates": cands})
        paths.update(c["experience"] for c in cands)
    read_paths = sorted(paths)
    return {
        "k": k,
        "requirements": results,
        "read_paths": read_paths,
        "read_chars": sum(file_chars(root, p) for p in read_paths),
        "all_experience_chars": all_experience_chars(graph, root),
    }


def app_requirements(graph, app_id):
    reqs = [n for n in graph["nodes"] if n["kind"] == "Requirement" and n.get("application") == app_id]
    reqs.sort(key=lambda n: (n.get("line", 0), n["id"]))
    return [n["text"] for n in reqs]


def resolve_app(graph, arg, root):
    """지원 폴더 인자를 그래프의 Application id로. 없으면 None."""
    p = Path(arg)
    if p.is_absolute():
        try:
            p = p.resolve().relative_to(Path(root).resolve())
        except ValueError:
            return None
    rel = nfc(p.as_posix()).strip("/")
    if rel.startswith("./"):
        rel = rel[2:]
    ids = {n["id"] for n in graph["nodes"] if n["kind"] == "Application"}
    return rel if rel in ids else None


def format_table(res):
    lines = []
    for item in res["requirements"]:
        lines.append("■ " + item["requirement"])
        if not item["candidates"]:
            lines.append("  (후보 없음)")
        for i, c in enumerate(item["candidates"], 1):
            lines.append("  %d. %s  (점수 %.2f)" % (i, c["experience"], c["score"]))
            for why in c["reasons"]:
                lines.append("       - " + why)
    lines.append("")
    lines.append("읽을 문서 %d개:" % len(res["read_paths"]))
    for p in res["read_paths"]:
        lines.append("  " + p)
    lines.append("글자 수 합계 %d (경험 원자 전체 %d)" % (res["read_chars"], res["all_experience_chars"]))
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="요구사항에 맞는 경험 후보 찾기")
    ap.add_argument("app", nargs="?", help="지원 폴더 (예: applications/2026-01-회사-직무)")
    ap.add_argument("--text", action="append", default=[], help="요구사항 문구 (여러 번 가능)")
    ap.add_argument("--root", default=str(HERE), help="번들 경로 (기본: 스크립트 폴더)")
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--out", help="JSON 결과를 쓸 파일")
    ap.add_argument("--graph", help="그래프 JSON 경로 (build-graph.py 대신)")
    a = ap.parse_args(argv)

    try:
        graph = load_graph(a.root, a.graph)
    except Exception as e:  # noqa: BLE001
        print("그래프를 만들 수 없습니다: %s" % e, file=sys.stderr)
        return 1

    texts = list(a.text)
    target = None
    if a.app:
        target = resolve_app(graph, a.app, a.root)
        if target is None:
            print("지원 폴더 '%s'가 그래프에 없습니다. --text \"요구사항 문구\"로 직접 물어볼 수 있습니다." % a.app)
            if not texts:
                return 0
        else:
            found = app_requirements(graph, target)
            if not found and not texts:
                print("'%s'에서 읽은 요구사항이 없습니다 (strategy.md 매핑 표 확인). "
                      "--text \"요구사항 문구\"로 직접 물어볼 수 있습니다." % a.app)
                return 0
            texts = found + texts
    if not texts:
        ap.print_usage(sys.stderr)
        print("지원 폴더 또는 --text가 필요합니다.", file=sys.stderr)
        return 2

    res = retrieve(graph, a.root, texts, max(1, a.k), target)
    print(format_table(res))
    if a.out:
        Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                               encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
