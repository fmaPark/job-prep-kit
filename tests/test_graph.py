import hashlib
import importlib.util
import json
import os
import shutil
import tempfile
import unicodedata
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
BUNDLE = HERE / "fixtures" / "bundle"
EXPECTED = HERE / "fixtures" / "expected-graph.json"


def load_graph_module(path):
    spec = importlib.util.spec_from_file_location("build_graph", str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


G = load_graph_module(REPO / "build-graph.py")


def snapshot(root):
    out = {}
    for dp, _, fs in os.walk(str(root)):
        for f in fs:
            p = Path(dp) / f
            out[str(p.relative_to(root))] = hashlib.sha1(p.read_bytes()).hexdigest()
    return out


class GraphTest(unittest.TestCase):
    def test_mini_bundle_matches_expected(self):
        expected = json.loads(EXPECTED.read_text(encoding="utf-8"))
        self.assertEqual(G.build_graph(BUNDLE), expected)

    def test_placeholders_are_not_links(self):
        for t in ["", "확인필요: 수치", "링크", "경험 원자 링크", "/me/experiences/...", "<파일>"]:
            self.assertTrue(G.is_placeholder(t), t)
        for t in ["2024-재고-점검표", "/me/skills.md", "링크모음"]:
            self.assertFalse(G.is_placeholder(t), t)

    def test_build_graph_writes_nothing(self):
        before = snapshot(BUNDLE)
        G.build_graph(BUNDLE)
        self.assertEqual(snapshot(BUNDLE), before)

    def test_nfd_experience_filename_resolves_with_nfc_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "me" / "experiences").mkdir(parents=True)
            (root / "applications" / "a1").mkdir(parents=True)
            name = unicodedata.normalize("NFD", "2024-가상-경험") + ".md"
            (root / "me" / "experiences" / name).write_text(
                "---\ntype: Experience\ntitle: 가상 경험\n---\n", encoding="utf-8")
            (root / "applications" / "a1" / "meta.md").write_text(
                "---\ntype: Application\ntitle: t\n---\n", encoding="utf-8")
            link = unicodedata.normalize("NFC", "[[/me/experiences/2024-가상-경험]]")
            (root / "applications" / "a1" / "cover-letter.md").write_text(
                "---\ntype: Cover Letter\n---\n" + link + "\n", encoding="utf-8")
            g = G.build_graph(root)
            nfc_id = unicodedata.normalize("NFC", "me/experiences/2024-가상-경험.md")
            self.assertIn(nfc_id, [n["id"] for n in g["nodes"]])
            self.assertEqual(g["broken"], [])
            self.assertEqual([(e["kind"], e["target"]) for e in g["edges"] if e["kind"] == "uses"],
                             [("uses", nfc_id)])

    def test_duplicate_name_prefers_same_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for d in ("applications/a1/notes", "applications/a2/notes"):
                (root / d).mkdir(parents=True)
                (root / d / "체크리스트.md").write_text("---\ntype: Note\n---\n", encoding="utf-8")
            (root / "applications/a1/notes/메모.md").write_text(
                "---\ntype: Note\n---\n[[체크리스트]]\n", encoding="utf-8")
            (root / "applications/a1/메모.md").write_text(
                "---\ntype: Note\n---\n[[체크리스트]]\n", encoding="utf-8")
            g = G.build_graph(root)
            self.assertEqual([(b["source"], b["reason"]) for b in g["broken"]],
                             [("applications/a1/메모.md", "ambiguous")])

    def test_out_does_not_write_into_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "bundle"
            shutil.copytree(str(BUNDLE), str(root))
            before = snapshot(root)
            out = Path(tmp) / "elsewhere" / "g.json"
            self.assertEqual(G.main(["--root", str(root), "--out", str(out)]), 0)
            self.assertEqual(snapshot(root), before)
            self.assertFalse((root / "graph.json").exists())
            self.assertEqual(json.loads(out.read_text(encoding="utf-8")),
                             json.loads(EXPECTED.read_text(encoding="utf-8")))

    def test_default_out_is_root_graph_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "bundle"
            shutil.copytree(str(BUNDLE), str(root))
            G.main(["--root", str(root)])
            self.assertTrue((root / "graph.json").exists())


if __name__ == "__main__":
    unittest.main()
