import contextlib
import importlib.util
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUNDLE = ROOT / "tests" / "fixtures" / "bundle"
GRAPH_JSON = ROOT / "tests" / "fixtures" / "expected-graph.json"

spec = importlib.util.spec_from_file_location("eval_mod", str(ROOT / "eval.py"))
E = importlib.util.module_from_spec(spec)
spec.loader.exec_module(E)

A1 = "applications/2026-01-가상전자-운영지원"
A2 = "applications/2026-02-예시은행-데이터분석"


def graph():
    return json.loads(GRAPH_JSON.read_text(encoding="utf-8"))


def snapshot(root):
    out = {}
    for dp, _, fs in os.walk(root):
        for f in fs:
            p = Path(dp) / f
            out[str(p.relative_to(root))] = p.read_bytes()
    return out


def run_cli(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = E.main(argv)
    return code, buf.getvalue()


class PruneTest(unittest.TestCase):
    def test_target_info_removed(self):
        g = graph()
        p = E.prune_graph(g, A2)
        self.assertFalse([n for n in p["nodes"] if n["kind"] == "Requirement" and n["application"] == A2])
        req_ids = {n["id"] for n in g["nodes"] if n["kind"] == "Requirement" and n["application"] == A2}
        doc_ids = {n["id"] for n in g["nodes"] if n["kind"] == "Document" and n["application"] == A2}
        for e in p["edges"]:
            self.assertFalse(e["kind"] == "maps" and e["source"] in req_ids)
            self.assertFalse(e["kind"] == "uses" and e["source"] in doc_ids)
            self.assertFalse(e["kind"] == "requires" and e["source"] == A2)
        text = json.dumps(p, ensure_ascii=False)
        for n in g["nodes"]:
            if n["id"] in req_ids:
                self.assertNotIn(n["text"], text)

    def test_other_apps_kept(self):
        g = graph()
        p = E.prune_graph(g, A2)
        kept = [e for e in p["edges"] if e["kind"] == "maps"]
        self.assertTrue(kept)
        self.assertTrue(all(e["source"].startswith(A1) for e in kept))

    def test_original_not_mutated(self):
        g = graph()
        n = (len(g["nodes"]), len(g["edges"]))
        E.prune_graph(g, A1)
        self.assertEqual((len(g["nodes"]), len(g["edges"])), n)

    def test_no_leak_into_prediction(self):
        # A2의 '신입 교육 경험'은 A2에서만 매핑됨 → 빼면 어떤 후보도 나오지 않아야 한다
        p = E.prune_graph(graph(), A2)
        self.assertEqual(E.graph_rank(p, "신입 교육 경험", A2), [])


class EvaluateTest(unittest.TestCase):
    def test_table_values(self):
        res = E.evaluate(graph(), BUNDLE, [1, 3, 5])
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["applications"], 2)
        self.assertEqual(res["requirements"], 5)
        for m in ("graph", "keyword"):
            for k in ("1", "3", "5"):
                v = res["metrics"][m][k]
                self.assertTrue(0.0 <= v["recall"] <= 1.0)
                self.assertGreaterEqual(v["chars"], 0)
        out = E.format_table(res)
        self.assertIn("graph", out)
        self.assertIn("keyword", out)
        self.assertIn("recall@1", out)

    def test_chars_monotonic_in_k(self):
        res = E.evaluate(graph(), BUNDLE, [1, 3, 5])
        for m in ("graph", "keyword"):
            c = [res["metrics"][m][k]["chars"] for k in ("1", "3", "5")]
            self.assertEqual(c, sorted(c))

    def test_keyword_rank(self):
        r = E.keyword_rank(graph(), BUNDLE, "설문 분석")
        self.assertEqual(r[0], "me/experiences/2024-설문-분석.md")

    def test_skipped_single_application(self):
        g = graph()
        keep = {n["id"] for n in g["nodes"] if n["kind"] == "Requirement" and n["application"] == A1}
        g["nodes"] = [n for n in g["nodes"] if n["kind"] != "Requirement" or n["id"] in keep]
        res = E.evaluate(g, BUNDLE, [1])
        self.assertEqual(res["status"], "skipped")
        self.assertIn("1건", res["reason"])

    def test_skipped_cli_exit_zero_prints_reason(self):
        g = graph()
        g["nodes"] = [n for n in g["nodes"] if n["kind"] != "Requirement"]
        with tempfile.TemporaryDirectory() as d:
            gp = Path(d) / "g.json"
            gp.write_text(json.dumps(g, ensure_ascii=False), encoding="utf-8")
            out = Path(d) / "e.json"
            code, text = run_cli(["--root", str(BUNDLE), "--graph", str(gp), "--out", str(out)])
            self.assertEqual(code, 0)
            self.assertIn("건너뜁니다", text)
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(data["status"], "skipped")
            self.assertTrue(data["reason"])


class CliTest(unittest.TestCase):
    def test_out_not_in_root(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "root"
            shutil.copytree(BUNDLE, root)
            before = snapshot(root)
            out = Path(d) / "out" / "e.json"
            out.parent.mkdir()
            code, text = run_cli(["--root", str(root), "--graph", str(GRAPH_JSON), "--out", str(out)])
            self.assertEqual(code, 0)
            self.assertEqual(snapshot(root), before)
            self.assertEqual(json.loads(out.read_text(encoding="utf-8"))["status"], "ok")

    def test_bad_k(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = E.main(["--root", str(BUNDLE), "--graph", str(GRAPH_JSON), "--k", "0"])
        self.assertNotEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
