import tempfile
import unittest
from pathlib import Path

from prioriza.review import Store, group_regions, initial_review


class ReviewTests(unittest.TestCase):
    def test_grouped_regions_are_disjoint_and_cover_candidate_centers(self):
        cells = [
            dict(center=[10, 10], box=[0, 0, 60, 60], abnormal=.2),
            dict(center=[45, 15], box=[8, 0, 90, 60], abnormal=.9),
            dict(center=[48, 21], box=[12, 0, 91, 65], abnormal=.7),
        ]
        first, second = group_regions(cells, 120, 120)
        self.assertEqual(first["score"], .9)
        self.assertEqual(second["score"], .2)
        self.assertLessEqual(second["box"][2], first["box"][0])
        for cell in cells:
            x, y = cell["center"]
            matches = [r for r in (first, second)
                       if r["box"][0] <= x < r["box"][2] and r["box"][1] <= y < r["box"][3]]
            self.assertEqual(len(matches), 1)

    def test_review_survives_reopening_and_rejects_a_stale_write(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "review.sqlite3"
            store = Store(path)
            slide = store.create_slide("Lâmina A")
            field, = store.fields(slide, [("Campo A", 100, 100, b"image")])
            review = dict(status="anormal", notes="Conclusão do especialista")
            self.assertTrue(store.update_slide(slide, 0, review))
            self.assertFalse(store.update_slide(slide, 0, initial_review()))
            region = dict(id="manual", title="Região", box=[10, 10, 30, 30],
                          source="manual", **initial_review())
            analysis = dict(ran=False, cells=[], regions=[region])
            self.assertTrue(store.update_field(field, 0, review, analysis))
            self.assertFalse(store.update_field(field, 0, initial_review(), None))
            loaded = Store(path).slide(slide)
            self.assertEqual(loaded["review"], review)
            self.assertEqual(loaded["fields"][0]["analysis"], analysis)
