import contextlib
import importlib.util
import io
import json
import os
import shutil
import tempfile
import unicodedata
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUNDLE = ROOT / "tests" / "fixtures" / "bundle"
GRAPH_JSON = ROOT / "tests" / "fixtures" / "expected-graph.json"

spec = importlib.util.spec_from_file_location("retrieve", str(ROOT / "retrieve.py"))
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)

A1 = "applications/2026-01-가상전자-운영지원"
A2 = "applications/2026-02-예시은행-데이터분석"
SURVEY = "me/experiences/2024-설문-분석.md"
INVENTORY = "me/experiences/2024-재고-점검표.md"
CLUB = "me/experiences/2023-동아리-회계정리.md"


def graph():
    return json.loads(GRAPH_JSON.read_text(encoding="utf-8"))


def snapshot(root):
    out = {}
    for dp, _, fs in os.walk(root):
        for f in fs:
            p = Path(dp) / f
            out[str(p.relative_to(root))] = p.read_bytes()
    return out


class TokensTest(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(R.tokens("Excel 활용 경험, SQL 및 a 1"), {"excel", "sql"})

    def test_nfd_input(self):
        nfd = unicodedata.normalize("NFD", "설문 설계")
        self.assertEqual(R.tokens(nfd), {"설문", "설계"})

    def test_empty(self):
        self.assertEqual(R.tokens(""), set())
        self.assertEqual(R.tokens(None), set())


class ScoreTest(unittest.TestCase):
    def test_skill_evidence_and_reason(self):
        c = {x["experience"]: x for x in R.score_requirement(graph(), "스프레드시트 활용 경험")}
        self.assertEqual(set(c), {CLUB, SURVEY, INVENTORY})
        self.assertAlmostEqual(c[CLUB]["score"], 1.0)
        self.assertEqual(c[CLUB]["reasons"], ["기술 '스프레드시트' 일치"])

    def test_partial_skill_overlap_fraction(self):
        # 기술 '설문 설계' 중 '설문'만 겹침 → 1/2. 대상 지원 건 없이 부르면 A2 r1('설문 데이터 분석')과
        # 과거 매핑 근거 1/4도 더해진다.
        c = {x["experience"]: x for x in R.score_requirement(graph(), "설문 조사")}
        self.assertAlmostEqual(c[SURVEY]["score"], 0.75)
        self.assertIn("기술 '설문 설계' 일치", c[SURVEY]["reasons"])

    def test_past_mapping_evidence(self):
        # '설문 데이터 분석'(A2) vs '데이터 정리 능력'(A1): 토큰 {설문,데이터,분석} vs {데이터,정리} → 1/4
        c = {x["experience"]: x for x in R.score_requirement(graph(), "설문 데이터 분석", A2)}
        self.assertAlmostEqual(c[SURVEY]["score"], 0.75)  # 기술 0.5 + 과거 0.25
        self.assertIn("2026-01-가상전자-운영지원의 '데이터 정리 능력'에 매핑됨", c[SURVEY]["reasons"])
        self.assertIn("기술 '설문 설계' 일치", c[SURVEY]["reasons"])

    def test_target_app_excluded_from_past(self):
        # 대상 지원 건 자신의 요구사항 매핑은 근거가 아니다
        c = R.score_requirement(graph(), "신입 교육 경험", A2)
        self.assertEqual(c, [])
        c2 = R.score_requirement(graph(), "신입 교육 경험", None)
        self.assertEqual([x["experience"] for x in c2], ["me/experiences/2025-신규입사-안내.md"])

    def test_below_threshold_ignored_and_zero_dropped(self):
        self.assertEqual(R.score_requirement(graph(), "금융 도메인 이해", A2), [])

    def test_ties_sorted_by_id(self):
        ids = [x["experience"] for x in R.score_requirement(graph(), "스프레드시트")]
        self.assertEqual(ids, sorted(ids))


class RetrieveTest(unittest.TestCase):
    def test_read_chars(self):
        res = R.retrieve(graph(), BUNDLE, ["스프레드시트 활용 경험"], k=2)
        self.assertEqual(res["read_paths"], [CLUB, SURVEY])
        expect = sum(len(unicodedata.normalize("NFC", (BUNDLE / p).read_text(encoding="utf-8")))
                     for p in res["read_paths"])
        self.assertEqual(res["read_chars"], expect)
        self.assertGreater(res["all_experience_chars"], res["read_chars"])

    def test_read_paths_union_sorted(self):
        res = R.retrieve(graph(), BUNDLE, ["스프레드시트", "설문 설계"], k=5)
        self.assertEqual(res["read_paths"], sorted(set(res["read_paths"])))

    def test_app_requirements(self):
        self.assertEqual(R.app_requirements(graph(), A2),
                         ["설문 데이터 분석", "수치 정리 · 보고", "금융 도메인 이해", "신입 교육 경험"])

    def test_resolve_app(self):
        g = graph()
        self.assertEqual(R.resolve_app(g, A1 + "/", BUNDLE), A1)
        self.assertEqual(R.resolve_app(g, "./" + A1, BUNDLE), A1)
        self.assertIsNone(R.resolve_app(g, "applications/없음", BUNDLE))


class CliTest(unittest.TestCase):
    def run_cli(self, argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = R.main(argv)
        return code, buf.getvalue()

    def test_text_mode(self):
        code, out = self.run_cli(["--root", str(BUNDLE), "--graph", str(GRAPH_JSON), "--text", "스프레드시트"])
        self.assertEqual(code, 0)
        self.assertIn("기술 '스프레드시트' 일치", out)
        self.assertIn("글자 수 합계", out)

    def test_unknown_app_exit_zero(self):
        code, out = self.run_cli(["applications/없음", "--root", str(BUNDLE), "--graph", str(GRAPH_JSON)])
        self.assertEqual(code, 0)
        self.assertIn("--text", out)

    def test_app_without_requirements_exit_zero(self):
        # 매핑 표를 못 읽은 지원 건: 그래프에는 있지만 요구사항 0개
        code, out = self.run_cli(["applications/2026-03-샘플식품-기획", "--root", str(BUNDLE),
                                  "--graph", str(GRAPH_JSON)])
        self.assertEqual(code, 0)
        self.assertIn("--text", out)

    def test_out_does_not_write_into_root(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "root"
            shutil.copytree(BUNDLE, root)
            before = snapshot(root)
            out = Path(d) / "out" / "r.json"
            out.parent.mkdir()
            code, _ = self.run_cli([A2, "--root", str(root), "--graph", str(GRAPH_JSON), "--out", str(out)])
            self.assertEqual(code, 0)
            self.assertEqual(snapshot(root), before)
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertIn("read_chars", data)

    def test_missing_build_graph_message(self):
        if (ROOT / "build-graph.py").exists():
            self.skipTest("build-graph.py가 있음")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = R.main(["--root", str(BUNDLE), "--text", "x"])
        self.assertNotEqual(code, 0)
        self.assertIn("build-graph.py", err.getvalue())


@unittest.skipUnless((ROOT / "build-graph.py").exists(), "build-graph.py 없음")
class RealGraphTest(unittest.TestCase):
    def test_same_as_expected(self):
        g = R.load_graph(BUNDLE)
        self.assertEqual(R.score_requirement(g, "스프레드시트"), R.score_requirement(graph(), "스프레드시트"))


if __name__ == "__main__":
    unittest.main()
