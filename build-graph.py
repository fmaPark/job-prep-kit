#!/usr/bin/env python3
"""
취업준비 그래프 빌더

기존 문서 규칙(type, [[링크]], strategy·skills 표)을 노드와 연결로 읽어 graph.json 을 만듭니다.
문서를 고치지 않습니다.

    python3 build-graph.py [--root R] [--out O]

옵션
    --root PATH   번들 경로. 기본값은 이 스크립트가 있는 폴더.
    --out PATH    출력 경로. 기본값은 <root>/graph.json. 주면 --root 안에는 아무것도 쓰지 않는다.
    -h, --help    이 사용법만 보여 주고 끝낸다.

노드: Experience · Application · Document · Requirement · Skill
연결: requires · maps · uses · demonstrates · related
그 밖: gaps(대응 경험 없는 요구사항) · broken(끊긴 링크) · unparsed(매핑 표 없는 strategy)

다른 스크립트에서는 build_graph(root) -> dict 로 불러 쓴다(파일을 쓰지 않는다).
표준 라이브러리만 씁니다.
"""

import argparse
import json
import os
import posixpath
import re
import sys
import unicodedata
from pathlib import Path

DASHES = {"", "—", "–", "-", "‐", "‑", "−", "－"}
SKIP_DIRS = {"node_modules"}


def nfc(s):
    return unicodedata.normalize("NFC", s)


def read_text(path):
    try:
        return nfc(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return ""


def split_lines(text):
    return re.split(r"\r\n|\r|\n", text)


# ---------------------------------------------------------------- 프론트매터

def parse_frontmatter(text):
    """(meta dict, 프론트매터가 있는가). build-dashboard.py 의 최소 YAML 부분집합과 같다."""
    if not text.startswith("---"):
        return {}, False
    end = text.find("\n---", 3)
    if end == -1:
        return {}, False
    meta = {}
    last_key = None
    for line in text[3:end].splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line.startswith(" ") or line.startswith("\t"):
            item = line.strip()
            if last_key and item.startswith("- ") and isinstance(meta.get(last_key), list):
                meta[last_key].append(item[2:].strip().strip("'\""))
            continue
        if ":" not in line:
            continue
        key, _, val = line.partition(":")
        key, val = key.strip(), val.strip()
        if val.startswith("[") and val.endswith("]"):
            meta[key] = [v.strip().strip("'\"") for v in val[1:-1].split(",") if v.strip()]
        elif val == "":
            meta[key] = []
        else:
            meta[key] = val.strip("'\"")
        last_key = key
    for k, v in meta.items():
        if v == [] and k not in ("tags", "passed", "skip"):
            meta[k] = ""
    return meta, True


def as_str(v):
    if isinstance(v, list):
        return ", ".join(v).strip()
    return nfc(str(v)).strip() if v is not None else ""


def as_list(v):
    if isinstance(v, list):
        return [nfc(x).strip() for x in v]
    v = as_str(v)
    return [v] if v else []


# ---------------------------------------------------------------- 파일 색인

def build_index(root):
    """NFC 상대경로(POSIX) -> 실제 Path. 폴더 포함. 점(.)으로 시작하는 폴더와 node_modules 제외."""
    index = {}
    root = Path(root)
    for dirpath, dirnames, filenames in os.walk(str(root)):
        dirnames[:] = [d for d in dirnames if not d.startswith(".") and d not in SKIP_DIRS]
        rel_dir = os.path.relpath(dirpath, str(root))
        for name in dirnames + filenames:
            rel = name if rel_dir == "." else rel_dir.replace(os.sep, "/") + "/" + name
            index[nfc(rel)] = Path(dirpath) / name
    return index


# ---------------------------------------------------------------- 링크

_FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
_INLINE_CODE = re.compile(r"(`+)(.+?)\1", re.S)
_LINK = re.compile(r"!?\[\[(.*?)\]\]")
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.*?)\s*$")


def scan_lines(text):
    """줄마다 (원문, 인라인 코드를 공백으로 가린 줄, 코드 블록 안인가)."""
    out = []
    fence = None
    for line in split_lines(text):
        m = _FENCE.match(line)
        if fence:
            out.append((line, "", True))
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) \
                    and not line.strip().strip(fence[0]):
                fence = None
            continue
        if m:
            fence = m.group(1)
            out.append((line, "", True))
            continue
        masked = _INLINE_CODE.sub(lambda mm: " " * len(mm.group(0)), line)
        out.append((line, masked, False))
    return out


def target_of(inner):
    """안쪽 문자열에서 대상 부분만."""
    t = inner.replace("\\|", "|").split("|", 1)[0].split("#", 1)[0]
    return nfc(t.strip())


def is_placeholder(target):
    t = target.strip()
    # "링크", "경험 원자 링크"처럼 템플릿이 쓰는 자리표시
    return (t == "" or t.startswith("확인필요") or t == "링크" or t.endswith(" 링크")
            or "..." in t or "…" in t or "<" in t or ">" in t)


def links_in(masked):
    """가린 줄에서 [[ ]] 안쪽 원문 목록(`\\|` 는 `|` 로)."""
    return [nfc(m.group(1).replace("\\|", "|")) for m in _LINK.finditer(masked)]


class Resolver:
    def __init__(self, index):
        self.index = index
        self.by_name = {}
        for key in index:
            self.by_name.setdefault(posixpath.basename(key), []).append(key)

    def _lookup(self, path):
        p = posixpath.normpath(path)
        if p in (".", "") or p == ".." or p.startswith("../"):
            return None
        if p in self.index:
            return p
        if p + ".md" in self.index:
            return p + ".md"
        return None

    def resolve(self, target, doc_rel):
        """-> (key, None) | (None, 'missing'|'ambiguous')"""
        doc_dir = posixpath.dirname(doc_rel)
        if target.startswith("/"):
            hit = self._lookup(target.lstrip("/"))
        elif target.startswith("./") or target.startswith("../"):
            hit = self._lookup(posixpath.join(doc_dir, target))
        elif "/" in target:
            hit = self._lookup(target) or self._lookup(posixpath.join(doc_dir, target))
        else:
            names = set(self.by_name.get(target, [])) | set(self.by_name.get(target + ".md", []))
            if len(names) == 1:
                return next(iter(names)), None
            # Obsidian처럼 이름이 겹치면 링크를 건 문서와 같은 폴더의 파일을 고른다
            near = [k for k in names if posixpath.dirname(k) == doc_dir]
            if len(near) == 1:
                return near[0], None
            return None, ("ambiguous" if names else "missing")
        return (hit, None) if hit else (None, "missing")


# ---------------------------------------------------------------- 표

_SEP = re.compile(r"^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$")


def split_cells(masked):
    """가린 줄을 칸으로 나눠 (시작, 끝) 목록. `\\|` 와 [[ ]] 안의 `|` 에서는 끊지 않는다."""
    s = masked
    i = len(s) - len(s.lstrip())
    spans = []
    start = i + 1 if s[i:i + 1] == "|" else i
    depth = 0
    j = start
    while j < len(s):
        two = s[j:j + 2]
        if two == "[[":
            depth += 1
            j += 2
            continue
        if two == "]]" and depth:
            depth -= 1
            j += 2
            continue
        if s[j] == "\\" and j + 1 < len(s):
            j += 2
            continue
        if s[j] == "|" and depth == 0:
            spans.append((start, j))
            start = j + 1
        j += 1
    if s[start:].strip():
        spans.append((start, len(s)))
    return spans


def find_tables(scanned):
    """표 목록. 각 표 = {"start": 헤더 줄 번호(1부터), "header": [...], "rows": [(줄 번호, [칸(원문, 가림)])]}"""
    tables = []
    n = len(scanned)
    i = 0
    while i < n:
        line, masked, code = scanned[i]
        if code or not line.lstrip().startswith("|"):
            i += 1
            continue
        j = i
        while j < n and not scanned[j][2] and scanned[j][0].lstrip().startswith("|"):
            j += 1
        block = list(range(i, j))
        if len(block) >= 2 and _SEP.match(scanned[block[1]][0]):
            def cells(k):
                raw, msk, _ = scanned[k]
                return [(raw[a:b], msk[a:b]) for a, b in split_cells(msk)]
            tables.append({
                "start": i + 1,
                "header": [c[0] for c in cells(block[0])],
                "rows": [(k + 1, cells(k)) for k in block[2:]],
            })
        i = j
    return tables


def norm_header(h):
    h = h.replace("**", "").replace("__", "")
    return nfc(re.sub(r"\s+", "", h))


def clean_cell(raw):
    return nfc(raw.replace("**", "")).strip()


# ---------------------------------------------------------------- 그래프

def _skip_template(rel):
    return any(part.startswith("_template") for part in rel.split("/"))


def build_graph(root):
    root = Path(root)
    index = build_index(root)
    resolver = Resolver(index)
    texts = {}

    def text_of(rel):
        if rel not in texts:
            texts[rel] = read_text(index[rel])
        return texts[rel]

    nodes = {}
    edges = {}          # (kind, source, target) -> dict
    gaps = []
    unparsed = []

    # --- Experience
    exp_ids = set()
    for rel in sorted(index):
        parts = rel.split("/")
        if len(parts) == 3 and parts[0] == "me" and parts[1] == "experiences" and rel.endswith(".md") \
                and index[rel].is_file():
            name = parts[2]
            if name in ("index.md", "log.md") or name.startswith("_template"):
                continue
            fm, _ = parse_frontmatter(text_of(rel))
            nodes[rel] = {
                "id": rel, "kind": "Experience", "path": rel,
                "title": as_str(fm.get("title")) or name[:-3],
                "tags": as_list(fm.get("tags")),
            }
            exp_ids.add(rel)

    # --- Application
    app_ids = []
    for rel in sorted(index):
        parts = rel.split("/")
        if len(parts) == 2 and parts[0] == "applications" and index[rel].is_dir() \
                and not parts[1].startswith("_template"):
            meta_rel = rel + "/meta.md"
            if meta_rel not in index:
                continue
            fm, has = parse_frontmatter(text_of(meta_rel))
            if not has:
                continue
            nodes[rel] = {
                "id": rel, "kind": "Application", "path": meta_rel,
                "title": as_str(fm.get("title")), "company": as_str(fm.get("company")),
                "role": as_str(fm.get("role")), "stage": as_str(fm.get("stage")),
                "passed": as_list(fm.get("passed")), "exit_stage": as_str(fm.get("exit_stage")),
            }
            app_ids.append(rel)

    # --- Document
    doc_ids = set()
    for app in app_ids:
        for rel in sorted(index):
            if not rel.startswith(app + "/") or not rel.endswith(".md") or not index[rel].is_file():
                continue
            if _skip_template(rel[len(app) + 1:]):
                continue
            if posixpath.basename(rel) in ("meta.md", "index.md", "log.md"):
                continue
            fm, _ = parse_frontmatter(text_of(rel))
            dtype = fm.get("type")
            if not isinstance(dtype, str) or not dtype.strip():
                continue
            nodes[rel] = {
                "id": rel, "kind": "Document", "path": rel, "doc_type": nfc(dtype).strip(),
                "application": app,
                "title": as_str(fm.get("title")) or posixpath.basename(rel)[:-3],
            }
            doc_ids.add(rel)

    def exp_links(cell_masked, doc_rel):
        found = []
        for inner in links_in(cell_masked):
            t = target_of(inner)
            if is_placeholder(t):
                continue
            key, _ = resolver.resolve(t, doc_rel)
            if key in exp_ids and key not in found:
                found.append(key)
        return found

    def add_edge(kind, source, target, **attrs):
        k = (kind, source, target)
        if k not in edges:
            e = {"kind": kind, "source": source, "target": target}
            e.update(attrs)
            edges[k] = e

    mapping_rows = {}   # strategy 상대경로 -> 매핑 표 행의 줄 번호 집합

    # --- Requirement · requires · maps · gap
    for app in app_ids:
        rel = app + "/strategy.md"
        if rel not in index or not index[rel].is_file():
            continue
        scanned = scan_lines(text_of(rel))
        rows_lines = set()
        n = 0
        found_table = False
        for tb in find_tables(scanned):
            heads = [norm_header(h) for h in tb["header"]]
            ev = next((i for i, h in enumerate(heads) if "대응경험" in h), None)
            if ev is None:
                continue
            found_table = True
            gi = next((i for i, h in enumerate(heads) if "등급" in h or "강도" in h), None)
            for line_no, cells in tb["rows"]:
                rows_lines.add(line_no)
                text = clean_cell(cells[0][0]) if cells else ""
                if text in DASHES:
                    continue
                n += 1
                rid = "%s#r%d" % (rel, n)
                grade = clean_cell(cells[gi][0]) if gi is not None and gi < len(cells) else ""
                links = exp_links(cells[ev][1], rel) if ev < len(cells) else []
                gap = not links
                nodes[rid] = {"id": rid, "kind": "Requirement", "path": rel, "application": app,
                              "text": text, "grade": grade, "gap": gap, "line": line_no}
                add_edge("requires", app, rid)
                for t in links:
                    add_edge("maps", rid, t, grade=grade)
                if gap:
                    gaps.append(rid)
        mapping_rows[rel] = rows_lines
        if not found_table:
            unparsed.append(rel)

    # --- Skill · demonstrates
    skills_rel = "me/skills.md"
    if skills_rel in index and index[skills_rel].is_file():
        scanned = scan_lines(text_of(skills_rel))
        headings = []
        for i, (line, _, code) in enumerate(scanned):
            m = None if code else _HEADING.match(line)
            if m:
                headings.append((i + 1, nfc(m.group(1)).strip().strip("#").strip()))
        for tb in find_tables(scanned):
            heads = [norm_header(h) for h in tb["header"]]
            ev = next((i for i, h in enumerate(heads) if "증명경험" in h or "근거경험" in h), None)
            if ev is None:
                continue
            column = "증명 경험" if "증명경험" in heads[ev] else "근거 경험"
            section = ""
            for ln, title in headings:
                if ln < tb["start"]:
                    section = title
            for line_no, cells in tb["rows"]:
                name = clean_cell(cells[0][0]) if cells else ""
                if name in DASHES:
                    continue
                sid = "skill:" + name
                if sid not in nodes:
                    nodes[sid] = {"id": sid, "kind": "Skill", "path": skills_rel,
                                  "name": name, "section": section}
                if ev < len(cells):
                    for t in exp_links(cells[ev][1], skills_rel):
                        add_edge("demonstrates", t, sid, column=column)

    # --- 모든 링크 훑기: broken · uses · related
    broken = []
    for rel in sorted(index):
        if not rel.endswith(".md") or not index[rel].is_file():
            continue
        if not (rel.startswith("me/") or rel.startswith("applications/")) or _skip_template(rel):
            continue
        skip_lines = mapping_rows.get(rel, set())
        for line_no, (line, masked, code) in enumerate(scanned_lines(text_of(rel)), start=1):
            if code or "[[" not in masked:
                continue
            for inner in links_in(masked):
                t = target_of(inner)
                if is_placeholder(t):
                    continue
                key, reason = resolver.resolve(t, rel)
                if key is None:
                    broken.append({"source": rel, "line": line_no, "link": inner, "reason": reason})
                    continue
                if key not in exp_ids:
                    continue
                if rel in doc_ids and line_no not in skip_lines:
                    d = nodes[rel]
                    add_edge("uses", rel, key, doc_type=d["doc_type"], application=d["application"])
                if rel in exp_ids and key != rel:
                    add_edge("related", rel, key)

    broken.sort(key=lambda b: (b["source"], b["line"], b["link"]))
    node_list = sorted(nodes.values(), key=lambda x: x["id"])
    edge_list = sorted(edges.values(), key=lambda e: (e["kind"], e["source"], e["target"]))
    gaps.sort()
    unparsed.sort()
    stats = {"nodes": {}, "edges": {}, "gaps": len(gaps), "broken": len(broken),
             "unparsed": len(unparsed)}
    for n_ in node_list:
        stats["nodes"][n_["kind"]] = stats["nodes"].get(n_["kind"], 0) + 1
    for e in edge_list:
        stats["edges"][e["kind"]] = stats["edges"].get(e["kind"], 0) + 1
    return {"version": 1, "nodes": node_list, "edges": edge_list, "gaps": gaps,
            "broken": broken, "unparsed": unparsed, "stats": stats}


def scanned_lines(text):
    return scan_lines(text)


# ---------------------------------------------------------------- CLI

def summary(g):
    st = g["stats"]

    def part(d):
        return " · ".join("%s %d" % (k, d[k]) for k in sorted(d))
    return "노드 %d (%s) · 연결 %d (%s) · 빈칸 %d · 끊긴 링크 %d · 못 읽은 표 %d" % (
        sum(st["nodes"].values()), part(st["nodes"]), sum(st["edges"].values()),
        part(st["edges"]), st["gaps"], st["broken"], st["unparsed"])


def main(argv=None):
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(description="문서 규칙을 노드·연결로 읽어 graph.json 을 만든다.")
    ap.add_argument("--root", default=str(here), help="번들 경로 (기본: 이 스크립트가 있는 폴더)")
    ap.add_argument("--out", default=None, help="출력 경로 (기본: <root>/graph.json)")
    args = ap.parse_args(argv)
    root = Path(args.root)
    out = Path(args.out) if args.out else root / "graph.json"
    g = build_graph(root)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(g, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                   encoding="utf-8")
    print(summary(g))
    print("→ %s" % out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
