import unittest

from prioriza.cell_ranking import Candidate, aggregate_curve, hits_by_rank, order_regions


class RankingTests(unittest.TestCase):
    def test_duplicate_and_nilm_competition(self):
        ordered = [Candidate(10, 10, .9, .6), Candidate(11, 10, .8, .8),
                   Candidate(30, 10, .8, .99), Candidate(47, 10, .5, .9)]
        points = [(10, 10, "LSIL"), (30, 10, "NILM"), (45, 10, "HSIL")]
        self.assertEqual(hits_by_rank(ordered, points, 30).tolist(), [1, 0, 0, 1])
        result, _, _ = aggregate_curve([ordered], [points], 30)
        self.assertEqual([r["recall"] for r in result["curve"][:4]], [.5, .5, .5, 1.])
        self.assertEqual(result["targets"]["0.5"]["shown"], 1)

    def test_fusion_uses_both_scores_and_original_threshold(self):
        low = Candidate(0, 0, .2, .99)
        moderate = Candidate(50, 50, .7, .8)
        self.assertEqual(order_regions([low, moderate], 1, "fusao"), [moderate, low])
        self.assertEqual(order_regions([low, moderate], 1, "convnext_original"), [moderate])
        self.assertEqual(order_regions([low, moderate], 1, "convnext_ampliado"), [low, moderate])

    def test_expanded_ranking_matches_the_original_field_cost(self):
        items = [Candidate(0, 0, .2, 1), Candidate(20, 20, .36, .4), Candidate(40, 40, .8, .1)]
        matched = order_regions(items, 1, "fusao_cota_pareada")
        self.assertEqual(matched, items[:2])
        staged = order_regions(items, 1, "fusao_em_etapas")
        self.assertEqual(staged, [items[1], items[2], items[0]])
