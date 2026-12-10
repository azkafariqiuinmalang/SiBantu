import json
import re
import tempfile
import unittest
import sqlite3
from html.parser import HTMLParser
from contextlib import closing
from pathlib import Path

from app import ROOT, create_app
from decision_engine import PAIRS, SCALE, ahp, inconsistency_hints, read_group_result, topsis, weighted_borda
from support import login, seed_users


class DecisionEngineTest(unittest.TestCase):
    def test_ahp_consistency_and_reciprocal(self):
        fixture = json.loads((ROOT / "examples" / "ahp_consistent_matrix.json").read_text())
        result = ahp([str(fixture["matrix"][i][j]) for i, j in PAIRS])
        for actual, expected in zip(result["weights"], fixture["expected_weights"]):
            self.assertAlmostEqual(actual, expected)
        self.assertAlmostEqual(result["lambda_max"], fixture["expected_lambda_max"])
        self.assertAlmostEqual(result["cr"], fixture["expected_CR"])
        ratios = ahp(["2"] * 5 + ["1"] * 10)
        self.assertAlmostEqual(ratios["weights"][0], 2 / 7)
        self.assertAlmostEqual(ratios["matrix"][1][0], 0.5)
        self.assertFalse(ahp(["9", "1/9"] + ["1"] * 13)["valid"])

    def test_inconsistency_hints_point_to_contradicting_pairs_without_changing_answers(self):
        cycle = ["1"] * 15
        cycle[0], cycle[5], cycle[1] = "9", "9", "1/9"  # C1>C2, C2>C3, tetapi C3>C1
        original = list(cycle)
        before = ahp(cycle)["cr"]
        hints = inconsistency_hints(cycle)
        self.assertEqual(cycle, original)
        self.assertEqual(len(hints), 3)
        self.assertEqual({hint["index"] for hint in hints}, {0, 1, 5})
        for hint in hints:
            self.assertIn(hint["suggested"], SCALE)
            self.assertNotEqual(hint["suggested"], hint["chosen"])
            self.assertEqual(hint["chosen"], cycle[hint["index"]])
            trial = list(cycle)
            trial[hint["index"]] = hint["suggested"]
            self.assertAlmostEqual(ahp(trial)["cr"], hint["cr_after"])
            self.assertLess(hint["cr_after"], before)
        self.assertEqual(hints, inconsistency_hints(cycle))
        self.assertEqual(inconsistency_hints(["1"] * 15), [])
        mild = ["9", "1/9"] + ["1"] * 13
        self.assertFalse(ahp(mild)["valid"])
        self.assertIn(inconsistency_hints(mild)[0]["index"], {0, 1})  # dua pasangan ekstrem bernilai 9

    def test_topsis_cost_zero_columns_and_identical_scores(self):
        districts = [
            dict(code="B", name="B", values=[0, 0, 0, 0, 40, 0]),
            dict(code="A", name="A", values=[0, 0, 0, 0, 15, 0]),
        ]
        weights = [1 / 6] * 6
        result = topsis(districts, weights)
        self.assertEqual(result["zero_columns"], ["C1", "C2", "C3", "C4", "C6"])
        self.assertEqual([(row["code"], row["score"]) for row in result["rows"]],
                         [("A", 1), ("B", 0)])
        districts[0]["values"][4] = 15
        result = topsis(districts, weights)
        self.assertTrue(result["identical"])
        self.assertEqual([(row["code"], row["score"], row["tied"]) for row in result["rows"]],
                         [("A", 0.5, True), ("B", 0.5, True)])

    @staticmethod
    def ranking(*pairs):
        """TOPSIS tiruan: pasangan (kode, V) sudah berurutan dari peringkat 1."""
        return dict(rows=[dict(code=code, score=score, rank=rank) for rank, (code, score) in enumerate(pairs, 1)])

    def test_weighted_borda_matches_manual_calculation(self):
        # Hitung manual (N=3, faktor 3-2-1):
        # A = 3x0,8 (DM1 #1) + 2x0,6 (DM2 #2) + 2x0,4 (DM3 #2) = 4,4
        # B = 2x0,5 (DM1 #2) + 3x0,7 (DM2 #1) + 1x0,3 (DM3 #3) = 3,4
        # C = 1x0,2 (DM1 #3) + 1x0,1 (DM2 #3) + 3x0,9 (DM3 #1) = 3,0; total 10,8
        districts = [dict(code=code, name=f"Kecamatan {code}") for code in "ABC"]
        result = weighted_borda(districts, [
            self.ranking(("A", .8), ("B", .5), ("C", .2)),
            self.ranking(("B", .7), ("A", .6), ("C", .1)),
            self.ranking(("C", .9), ("A", .4), ("B", .3)),
        ])
        rows = {row["code"]: row for row in result["rows"]}
        self.assertEqual([row["code"] for row in result["rows"]], ["A", "B", "C"])  # urutan snapshot
        self.assertEqual(result["factors"], [3, 2, 1])
        for code, cells, points in (("A", [2.4, 2.0, 0], 4.4), ("B", [2.1, 1.0, .3], 3.4), ("C", [2.7, 0, .3], 3.0)):
            for actual, expected in zip(rows[code]["cells"], cells):
                self.assertAlmostEqual(actual, expected)
            self.assertAlmostEqual(rows[code]["points"], points)
            self.assertAlmostEqual(rows[code]["value"], points / 10.8)
        self.assertAlmostEqual(result["total"], 10.8)
        for actual, expected in zip(result["column_totals"], [7.2, 3.0, .6]):
            self.assertAlmostEqual(actual, expected)
        self.assertAlmostEqual(sum(row["value"] for row in result["rows"]), 1)
        self.assertEqual(result["ranking"], ["A", "B", "C"])
        self.assertEqual([rows[code]["rank"] for code in "ABC"], [1, 2, 3])
        self.assertEqual(rows["A"]["contributions"][1], dict(rank=2, factor=2, score=.6, points=1.2))

    def test_weighted_borda_tie_uses_head_rank_and_rejects_incomplete_input(self):
        districts = [dict(code=code, name=code) for code in "AB"]
        # A = 1x0,2 + 2x0,5 + 2x0,6 = 2,4; B = 2x0,9 + 1x0,4 + 1x0,2 = 2,4 -> seri, BPBD menaruh B di #1
        result = weighted_borda(districts, [
            self.ranking(("B", .9), ("A", .2)),
            self.ranking(("A", .5), ("B", .4)),
            self.ranking(("A", .6), ("B", .2)),
        ])
        self.assertEqual(result["ranking"], ["B", "A"])
        self.assertTrue(all(row["tied"] for row in result["rows"]))
        complete = self.ranking(("A", .5), ("B", .4))
        with self.assertRaises(ValueError):
            weighted_borda(districts, [complete, complete])
        with self.assertRaises(ValueError):
            weighted_borda(districts, [complete, complete, self.ranking(("A", .5), ("C", .4))])
        with self.assertRaises(ValueError):
            weighted_borda(districts, [self.ranking(("A", 0), ("B", 0))] * 3)

    def test_read_group_result_marks_old_integer_borda_as_legacy(self):
        self.assertIsNone(read_group_result(None))
        legacy = read_group_result(json.dumps([dict(code="A", name="A", points=[2, 2, 1], total=5, rank=1)]))
        self.assertTrue(legacy["legacy"])
        self.assertEqual(legacy["ranking"], ["A"])


class AssessmentTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.database = Path(temporary.name) / "assessment.sqlite3"
        self.client = create_app(self.database).test_client()
        seed_users(self.database)
        self.token = login(self.client, "bpbd")
        page = self.client.get("/penilaian/bpbd")
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.data.count(b'<select name="pair_'), 15)
        self.token = re.search(rb'name="token" value="([^"]+)"', page.data)[1].decode()
        with self.client.get("/static/assessment.css") as stylesheet:
            self.assertEqual(stylesheet.status_code, 200)

    def post(self, role, action, choices=(), revision="0", follow=False):
        data = {f"pair_{index}": value for index, value in enumerate(choices)}
        data.update(token=self.token, revision=revision, action=action,round_id="1")
        return self.client.post(f"/penilaian/{role}", data=data, follow_redirects=follow)

    def test_rejected_consistency_shows_pair_hints_and_saves_nothing(self):
        cycle = ["1"] * 15
        cycle[0], cycle[5], cycle[1] = "9", "9", "1/9"
        for action in ("preview", "submit"):
            response = self.post("bpbd", action, cycle)
            self.assertEqual(response.status_code, 200 if action == "preview" else 422)
            page = response.get_data(as_text=True)
            self.assertIn("Pasangan yang paling memengaruhi CR", page)
            self.assertIn("Saran ini tidak mengubah jawaban Anda", page)
            self.assertIn('class="ahp-hint-link" href="#pair-0" data-pair="0"', page)
            self.assertIn("Pilihan Anda: Jumlah pengungsi mutlak lebih penting daripada Kerusakan hunian (skala 9).", page)
            self.assertIn('<strong class="ahp-hint-suggestion">Jumlah pengungsi dan Kerusakan hunian sama penting (skala 1)</strong>', page)
            self.assertIn('<li data-pair="0" data-chosen="9">', page)
        self.assertIn('data-left-index="0" data-right-index="1" data-left-code="C1" data-right-code="C2"', page)
        with closing(sqlite3.connect(self.database)) as db:
            self.assertIsNone(db.execute("SELECT 1 FROM round_assessments WHERE role='bpbd'").fetchone())
        self.assertIn('<a href="#ahp-hints-title">Lihat saran pasangan</a>', page)
        consistent = self.post("bpbd", "preview", ["1"] * 15).get_data(as_text=True)
        self.assertNotIn("Pasangan yang paling memengaruhi CR", consistent)

    def test_guided_form_has_accessible_fallback_and_all_saaty_values(self):
        class SelectParser(HTMLParser):
            def __init__(self):
                super().__init__()
                self.selects = {}
                self.current = None

            def handle_starttag(self, tag, attrs):
                attrs = dict(attrs)
                if tag == "select":
                    self.current = attrs.get("name")
                    if self.current and self.current.startswith("pair_"):
                        self.selects[self.current] = []
                if tag == "option" and self.current in self.selects:
                    self.selects[self.current].append(attrs.get("value"))

            def handle_endtag(self, tag):
                if tag == "select":
                    self.current = None

        page = self.client.get("/penilaian/bpbd").get_data(as_text=True)
        parser = SelectParser()
        parser.feed(page)
        self.assertEqual(len(parser.selects), 15)
        for options in parser.selects.values():
            self.assertEqual(set(options), {"", *SCALE})
            self.assertEqual(len(options), 18)
        self.assertIn('data-left="Jumlah pengungsi"', page)
        self.assertIn('data-right="Jarak posko induk ke titik gempa"', page)
        self.assertIn("Lebih penting secara kuat (5)", page)
        for asset in ("ahp-form.js", "ahp-form.css"):
            self.assertIn(f"/static/{asset}", page)
            with self.client.get(f"/static/{asset}") as response:
                self.assertEqual(response.status_code, 200)

    def test_every_guided_choice_persists_without_filling_other_pairs(self):
        for revision, value in enumerate(SCALE):
            response = self.post("bpbd", "draft", [value], str(revision), follow=True)
            self.assertEqual(response.status_code, 200)
            self.assertIn(f'value="{value}" selected', response.get_data(as_text=True))
            with closing(sqlite3.connect(self.database)) as db:
                saved = db.execute("SELECT choices FROM round_assessments WHERE round_id=1 AND role='bpbd'").fetchone()
            self.assertEqual(json.loads(saved[0]), [value] + [""] * 14)
        self.assertEqual(self.post("bpbd", "submit", ["1/5"], str(len(SCALE))).status_code, 422)

    def test_workflow_and_persistence(self):
        valid = ["1"] * 15
        self.assertEqual(self.client.post("/penilaian/bpbd/finalisasi",
                                         data={"token": self.token,"round_id":"1"}).status_code, 409)
        self.assertEqual(self.post("bpbd", "submit", valid[:-1]).status_code, 422)
        invalid = self.post("bpbd", "submit", ["9", "1/9"] + ["1"] * 13)
        self.assertEqual(invalid.status_code, 422)
        self.assertIn(b"CR melebihi", invalid.data)
        draft = self.post("bpbd", "draft", valid[:1], follow=True)
        self.assertIn(b'name="revision" value="1"', draft.data)
        self.assertIn(b'value="1" selected', draft.data)
        preview = self.post("bpbd", "preview", valid)
        self.assertIn(b"Konsisten", preview.data)
        self.assertIn(b'name="revision" value="0"', preview.data)
        self.assertEqual(self.post("bpbd", "submit", valid).status_code, 409)
        submissions = [
            ("bpbd", "1", valid),
            ("lapangan", "0", ["2"] * 5 + ["1"] * 10),
            ("sosial", "0", ["1"] * 4 + ["1/3"] + ["1"] * 3
             + ["1/3"] + ["1"] * 2 + ["1/3", "1", "1/3", "1/3"]),
        ]
        for role, revision, choices in submissions:
            self.token = login(self.client, role)
            if role == "sosial":
                self.assertNotIn(b"Sahkan sebagai Kepala BPBD", self.client.get("/hasil").data)
            result = self.post(role, "submit", choices, revision, follow=True)
            self.assertEqual(result.status_code, 200)
            self.assertIn(b"TOPSIS", result.data)
            self.assertEqual(self.post(role, "draft", valid, revision).status_code, 409)
        # Borda tidak dihitung otomatis; peran lain tidak melihat dan tidak boleh menekan tombolnya.
        with closing(sqlite3.connect(self.database)) as db:
            self.assertIsNone(db.execute("SELECT group_result FROM decision_rounds WHERE id=1").fetchone()[0])
        waiting = self.client.get("/hasil").get_data(as_text=True)
        self.assertIn("Menunggu Kepala BPBD menekan Hitung Borda", waiting)
        self.assertNotIn(">Hitung Borda</button>", waiting)
        self.assertEqual(self.client.post("/penilaian/bpbd/hitung-borda",
                                          data={"token": self.token, "round_id": "1"}).status_code, 403)
        self.token = login(self.client, "bpbd")
        group = self.client.get("/hasil").get_data(as_text=True)
        self.assertIn(">Hitung Borda</button>", group)
        self.assertNotIn("Sahkan sebagai Kepala BPBD", group)
        self.assertEqual(self.client.post("/penilaian/bpbd/finalisasi", data={"token": self.token, "round_id": "1"}).status_code, 409)
        self.assertEqual(self.client.post("/penilaian/bpbd/hitung-borda", data={"token": "salah", "round_id": "1"}).status_code, 400)
        computed = self.client.post("/penilaian/bpbd/hitung-borda", data={"token": self.token, "round_id": "1"},
                                    follow_redirects=True).get_data(as_text=True)
        for text in ("Tabel perhitungan Borda", "Ranking 1 (×", "Poin Borda", "Nilai Borda", "TOTAL",
                     "1.00000", "Dihitung oleh Kepala BPBD pada", "Sahkan sebagai Kepala BPBD"):
            self.assertIn(text, computed)
        with closing(sqlite3.connect(self.database)) as db:
            stored = read_group_result(db.execute("SELECT group_result FROM decision_rounds WHERE id=1").fetchone()[0])
            audit = db.execute("SELECT COUNT(*) FROM fieldwork_audit WHERE action='COMPUTE_BORDA' AND entity_id=1").fetchone()[0]
        self.assertEqual(stored["method"], "borda-terbobot")
        self.assertAlmostEqual(sum(row["value"] for row in stored["rows"]), 1)
        self.assertEqual(audit, 1)
        again = self.client.post("/penilaian/bpbd/hitung-borda", data={"token": self.token, "round_id": "1"})
        self.assertEqual(again.status_code, 303)
        with closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(read_group_result(db.execute("SELECT group_result FROM decision_rounds WHERE id=1").fetchone()[0]), stored)
        final = self.client.post("/penilaian/bpbd/finalisasi", data={"token": self.token,"round_id":"1"},
                                 follow_redirects=True)
        self.assertEqual(final.status_code, 200)
        self.assertIn(b"Disahkan sebagai Kepala BPBD pada", final.data)
        restarted = create_app(self.database).test_client()
        login(restarted, "bpbd")
        reopened = restarted.get("/hasil")
        self.assertIn(b"Disahkan sebagai Kepala BPBD pada", reopened.data)
        self.assertEqual(self.client.post("/penilaian/bpbd/hitung-borda",
                                          data={"token": self.token, "round_id": "1"}).status_code, 409)

    def test_borda_requires_three_submissions_and_legacy_unfinalized_result_is_recomputed(self):
        self.assertEqual(self.post("bpbd", "submit", ["1"] * 15).status_code, 303)
        early = self.client.post("/penilaian/bpbd/hitung-borda", data={"token": self.token, "round_id": "1"})
        self.assertEqual(early.status_code, 409)
        self.assertIn("ketiga pengambil keputusan", early.get_data(as_text=True))
        for role in ("lapangan", "sosial"):
            self.token = login(self.client, role)
            self.assertEqual(self.post(role, "submit", ["1"] * 15).status_code, 303)
        legacy = json.dumps([dict(code="X", name="X", points=[1, 1, 1], total=3, rank=1)])
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("UPDATE decision_rounds SET group_result=? WHERE id=1", (legacy,))
        self.token = login(self.client, "bpbd")
        page = self.client.get("/hasil").get_data(as_text=True)
        self.assertIn(">Hitung Borda</button>", page)
        self.assertEqual(self.client.post("/penilaian/bpbd/finalisasi", data={"token": self.token, "round_id": "1"}).status_code, 409)
        self.assertEqual(self.client.post("/penilaian/bpbd/hitung-borda", data={"token": self.token, "round_id": "1"}).status_code, 303)
        with closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(json.loads(db.execute("SELECT group_result FROM decision_rounds WHERE id=1").fetchone()[0])["method"],
                             "borda-terbobot")
