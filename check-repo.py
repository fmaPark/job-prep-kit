#!/usr/bin/env python3
"""
번들 점검 (읽기 전용, Python 3.8 이상, 표준 라이브러리만)

    python3 check-repo.py

Git이 추적하는 파일과 ignore되지 않은 새 파일 중 .md를 읽어,
OKF 규칙대로 YAML 프론트매터에 `type`이 있는지 확인한다.
index.md · log.md · README.md는 예외다(OKF 예약 파일과 GitHub 첫 화면).

아무 파일도 고치지 않는다. 누락 목록과 개수를 출력하고, 누락이 있으면 종료 코드 1.
이어서 스크립트 옆의 build-graph.py로 끊긴 [[링크]]를 찾아 경고로 출력한다(종료 코드에는 영향 없음).
build-graph.py가 없거나 불러오지 못하면 그 검사만 건너뛴다.
`--root <경로>`로 다른 번들을 점검할 수 있다(기본: 스크립트가 있는 폴더).
최상위 `type:` 줄이 있는지만 보는 간단한 검사이며 YAML 전체 문법을 검증하지는 않는다.
"""
import argparse
import importlib.util
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EXEMPT = {"index.md", "log.md", "README.md"}
FRONTMATTER = re.compile(r"\A---\r?\n(.*?)\r?\n---(?:\r?\n|$)", re.S)
TYPE_LINE = re.compile(r"^type:\s*[^\s#]+", re.M)


def markdown_files(root=None):
    base = Path(root) if root else ROOT
    try:
        out = subprocess.check_output(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
            cwd=base, stderr=subprocess.DEVNULL)
        names = [n for n in out.decode("utf-8").split("\0") if n]
        return [base / n for n in sorted(set(names)) if n.endswith(".md")]
    except (OSError, subprocess.CalledProcessError):
        # Git 저장소가 아니면(압축 파일로 받은 경우) 폴더를 직접 훑는다.
        skip = {".git", ".obsidian", ".agent-work", ".agent-notes", "node_modules"}
        return sorted(p for p in base.rglob("*.md")
                      if not skip.intersection(p.relative_to(base).parts))


def load_graph_module(path):
    # 읽기 전용 유지: .pyc를 만들지 않는다.
    old = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location("build_graph", str(path))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.dont_write_bytecode = old


def format_broken(broken):
    """끊긴 링크 목록(그래프의 broken)을 출력할 줄 목록으로 바꾼다."""
    why = {"missing": "없음", "ambiguous": "이름 겹침"}
    lines = []
    for b in broken:
        lines.append(f"⚠ {b['source']}:{b['line']}: 끊긴 링크 [[{b['link']}]] "
                     f"({why.get(b.get('reason'), b.get('reason', ''))})")
    lines.append(f"끊긴 링크 {len(broken)}건")
    return lines


def broken_link_lines(root, graph_script=None):
    """build-graph.py로 끊긴 링크 줄을 만든다. 실패하면 '건너뜀' 한 줄."""
    script = Path(graph_script) if graph_script else Path(__file__).resolve().parent / "build-graph.py"
    if not script.is_file():
        return [f"끊긴 링크 검사 건너뜀: {script.name}가 없음"]
    try:
        mod = load_graph_module(script)
        broken = mod.build_graph(Path(root))["broken"]
    except Exception as e:  # 불러오기·실행 실패 모두 type 검사 결과에 영향 없음
        return [f"끊긴 링크 검사 건너뜀: {type(e).__name__}: {e}"]
    return format_broken(broken)


def main(argv=None):
    ap = argparse.ArgumentParser(description="번들 점검(읽기 전용)")
    ap.add_argument("--root", default=None, help="점검할 번들 경로(기본: 스크립트 폴더)")
    args = ap.parse_args(argv)
    root = Path(args.root).resolve() if args.root else ROOT
    missing = []
    for path in markdown_files(root):
        if path.name in EXEMPT or not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            missing.append((path, "읽을 수 없음"))
            continue
        m = FRONTMATTER.match(text)
        if not m:
            missing.append((path, "프론트매터 없음"))
        elif not TYPE_LINE.search(m.group(1)):
            missing.append((path, "type 없음"))
    for path, why in missing:
        print(f"⚠ {path.relative_to(root).as_posix()}: {why}")
    print(f"type 누락 {len(missing)}건")
    for line in broken_link_lines(root):
        print(line)
    return 1 if missing else 0


if __name__ == "__main__":
    if sys.version_info < (3, 8):
        sys.exit("Python 3.8 이상이 필요합니다.")
    sys.exit(main())
