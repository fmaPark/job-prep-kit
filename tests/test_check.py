import importlib.util
import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
FIXTURES = HERE / "fixtures"
GRAPH_SCRIPT = REPO / "build-graph.py"


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


check = load(REPO / "check-repo.py", "check_repo")
EXPECTED = json.loads((FIXTURES / "expected-graph.json").read_text(encoding="utf-8"))


def run_main(root):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = check.main(["--root", str(root)])
    return code, buf.getvalue().splitlines()


def write(root, rel, text):
    p = Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


class FormatTest(unittest.TestCase):
    def test_format_from_expected_graph(self):
        lines = check.format_broken(EXPECTED["broken"])
        self.assertEqual(lines, [
            "⚠ applications/2026-01-가상전자-운영지원/cover-letter.md:13: "
            "끊긴 링크 [[/me/experiences/2022-없는-경험]] (없음)",
            "⚠ applications/2026-03-샘플식품-기획/research.md:10: 끊긴 링크 [[중복]] (이름 겹침)",
            "끊긴 링크 2건",
        ])

    def test_format_empty(self):
        self.assertEqual(check.format_broken([]), ["끊긴 링크 0건"])


class ExitCodeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        # 스크립트 옆 build-graph.py가 없는 상황을 흉내 내려면 graph_script를 직접 지정한다.
        self.missing_script = self.root / "no-such" / "build-graph.py"

    def tearDown(self):
        self.tmp.cleanup()

    def _fake_graph(self, broken):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        script = Path(d.name) / "build-graph.py"
        script.write_text(
            "def build_graph(root):\n    return {'broken': %r}\n" % (broken,),
            encoding="utf-8")
        return script

    def test_skip_line_when_script_missing(self):
        lines = check.broken_link_lines(self.root, self.missing_script)
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("끊긴 링크 검사 건너뜀: "))

    def test_skip_line_when_script_fails(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        bad = Path(d.name) / "build-graph.py"
        bad.write_text("raise RuntimeError('boom')\n", encoding="utf-8")
        lines = check.broken_link_lines(self.root, bad)
        self.assertEqual(len(lines), 1)
        self.assertIn("건너뜀", lines[0])
        self.assertIn("boom", lines[0])

    def test_type_missing_exits_1(self):
        write(self.root, "me/a.md", "---\ntitle: x\n---\n본문\n")
        code, lines = run_main(self.root)
        self.assertEqual(code, 1)
        self.assertIn("⚠ me/a.md: type 없음", lines)
        self.assertIn("type 누락 1건", lines)

    def test_clean_bundle_exits_0(self):
        write(self.root, "me/a.md", "---\ntype: experience\n---\n본문\n")
        code, lines = run_main(self.root)
        self.assertEqual(code, 0)
        self.assertIn("type 누락 0건", lines)

    def test_type_result_kept_when_graph_skipped(self):
        write(self.root, "me/a.md", "---\ntype: experience\n---\n본문\n")
        lines = check.broken_link_lines(self.root, self.missing_script)
        self.assertIn("건너뜀", lines[0])

    def test_broken_links_only_exits_0(self):
        write(self.root, "me/a.md", "---\ntype: experience\n---\n[[/없는파일]]\n")
        script = self._fake_graph(EXPECTED["broken"])
        orig = check.broken_link_lines
        check.broken_link_lines = lambda root, gs=None: orig(root, script)
        self.addCleanup(setattr, check, "broken_link_lines", orig)
        code, lines = run_main(self.root)
        self.assertEqual(code, 0)
        self.assertEqual(lines[-1], "끊긴 링크 2건")
        self.assertTrue(any("끊긴 링크 [[중복]] (이름 겹침)" in l for l in lines))

    def test_read_only(self):
        write(self.root, "me/a.md", "---\ntype: experience\n---\n본문\n")
        script = self._fake_graph([])
        before = sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*"))
        check.broken_link_lines(self.root, script)
        run_main(self.root)
        after = sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*"))
        self.assertEqual(before, after)
        self.assertFalse((script.parent / "__pycache__").exists())


@unittest.skipUnless(GRAPH_SCRIPT.is_file(), "build-graph.py 없음")
class IntegrationTest(unittest.TestCase):
    def test_fixture_bundle_matches_expected_broken(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t) / "bundle"
            shutil.copytree(FIXTURES / "bundle", root)
            lines = check.broken_link_lines(root)
        self.assertEqual(lines, check.format_broken(EXPECTED["broken"]))


if __name__ == "__main__":
    unittest.main()
