import json
from dataclasses import replace
from pathlib import Path
from unittest import TestCase

from labschool.comparison import compare, top_k
from labschool.parser import parse_assignments
from labschool.similarity import extract, pipeline


class Similarity(TestCase):
    def test_comparison_exports(self) -> None:
        from labschool import similarity

        self.assertIs(similarity.compare, compare)
        self.assertIs(similarity.top_k, top_k)

    @classmethod
    def setUpClass(cls) -> None:
        cls.assignments = parse_assignments(Path("data/assignments.json").read_bytes())
        cls.items = {
            x.id: x for x in pipeline(Path("data/corpus.jsonl"), cls.assignments)
        }
        cls.manifest = json.loads(Path("data/pairs.json").read_text())

    def test_corpus(self) -> None:
        meta = self.manifest["submissions"]
        pairs = self.manifest["pairs"]
        self.assertEqual(self.items.keys(), meta.keys())
        self.assertGreaterEqual(len(meta), 30)
        self.assertGreaterEqual(len(pairs), 40)
        self.assertGreaterEqual(sum(p["template_only"] for p in pairs), 5)
        sets = [
            {m["family_id"] for m in meta.values() if m["split"] == split}
            for split in ("tune", "eval")
        ]
        self.assertFalse(sets[0] & sets[1])
        for p in pairs:
            for i in ("left", "right"):
                self.assertEqual(meta[p[i]]["split"], p["split"])

    def test_contract(self) -> None:
        cached = list(pipeline(Path("data/corpus.jsonl"), self.assignments, True))
        self.assertEqual(list(self.items.values()), cached)
        lengths = {
            v["submission_id"]: len(v["code"].splitlines())
            for v in map(json.loads, Path("data/corpus.jsonl").read_text().splitlines())
        }
        for p in self.manifest["pairs"]:
            a, b = self.items[p["left"]], self.items[p["right"]]
            for method in ("ast", "token"):
                r = compare(a, b, method)
                self.assertEqual(r["score"], compare(b, a, method)["score"])
                self.assertTrue(r["score"] is None or 0 <= r["score"] <= 1)
                for e in r["evidence"]:
                    for start, end in [*e["ranges"], *e["template"]]:
                        self.assertTrue(
                            1 <= start <= end <= lengths[e["submission_id"]]
                        )

    def test_cases(self) -> None:
        a, b, c, d, e, f, g, h, i, *_ = self.items.values()
        for other in (b, g):
            self.assertEqual(compare(a, other)["score"], 1)
        self.assertEqual(compare(a, c, "ast")["score"], 1)
        self.assertLess(compare(a, d)["score"], 1)
        self.assertTrue(compare(a, h, "ast")["errors"])
        self.assertIsNone(compare(i, replace(a, features=extract("", "")))["score"])
        self.assertEqual(compare(a, b)["evidence"][0]["template"], ((1, 1),))
        self.assertEqual(
            len(
                top_k(a, [a, b, replace(c, assignment="other"), self.items["sub-012"]])
            ),
            1,
        )
        self.assertFalse(extract("x=1", "x=1").tokens)

    def test_template_change(self) -> None:
        from labschool.contracts import AnalysisContext
        from labschool.parser import parse_submission
        from labschool.repository import InMemoryRepository
        from labschool.similarity import entry

        from tests.fixtures import assignments, submission

        ctx = AnalysisContext(assignments()["lab-1"], InMemoryRepository())
        source = "from typing import Iterable\nfrom math import sqrt\n"
        a = parse_submission(submission(code=source + "x=1"))
        b = parse_submission(
            submission(code=source + "y=2", student_id="other", submission_id="other")
        )
        new = replace(ctx, assignment=replace(ctx.assignment, template_code=source))
        old, updated = [
            compare(entry(a, c), entry(b, c), "token", 0.3) for c in (ctx, new)
        ]
        self.assertTrue(old["review_required"])
        self.assertFalse(updated["review_required"])
        self.assertNotEqual(old["config_hash"], updated["config_hash"])

    def test_function_header(self) -> None:
        a, b = list(self.items.values())[:2]
        f = extract("def solve():\n    return 42", "def solve():")
        self.assertIsNone(f.error)
        r = compare(replace(a, features=f), replace(b, features=f), "ast")
        self.assertEqual((r["method"], r["score"]), ("ast", 1.0))
        self.assertEqual(r["evidence"][0]["ranges"], [(2, 2)])
        self.assertFalse(extract("x=1", "x=1").tree)

    def test_lexical_order(self) -> None:
        f = extract("[obj.field for obj in values if obj.ok]", "")
        tree = " ".join(k[0] for k in f.tree)
        self.assertIn("attr='n1'", tree)
        self.assertIn("id='n2'", tree)
        self.assertIn("attr='n3'", tree)
        self.assertEqual(f.tree, extract("[x.a for x in xs if x.b]", "").tree)

    def test_provenance(self) -> None:
        meta = self.manifest["submissions"]
        for p in self.manifest["pairs"]:
            if p["template_only"]:
                self.assertIsNone(meta[p["right"]]["parent"])
                self.assertFalse(p["derivation_relation"])
            if meta[p["right"]].get("parent") == p["left"]:
                self.assertTrue(p["derivation_relation"])
