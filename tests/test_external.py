import unittest

from prioriza.external import counts, paired_interval, reference, sample_id, summarize


class ExternalProtocolTests(unittest.TestCase):
    def test_reference_counts_independent_observers(self):
        point = dict(x=15, y=20, keypointlabels="ASCUS")
        different = dict(x=92, y=90, keypointlabels="SCC")
        annotations = {"one": [point, point, different], "two": [point], "three": [], "four": []}
        self.assertEqual(reference(annotations), {"consensus": [[0, 0]], "any": [[0, 0], [2, 2]]})
        self.assertEqual(sample_id("HSIL_LSIL_1_11"), "HSIL_LSIL_1")

    def test_fields_with_no_proposals_remain_in_denominator(self):
        fields = [
            dict(field="1", predictions={"detector": [], "cascade": []},
                 reference={"consensus": [[0, 0]]}),
            dict(field="2", predictions={"detector": [[0, 0, .8]], "cascade": [[1, 1, .9]]},
                 reference={"consensus": [[1, 1]]}),
        ]
        detector = counts(fields, "detector", "consensus", .50, 3)
        cascade = counts(fields, "cascade", "consensus", .50, 3)
        self.assertEqual(summarize([cascade])["field_recall"], .5)
        self.assertEqual(summarize([cascade])["region_recall"], .5)
        self.assertEqual(summarize([detector])["region_recall"], 0)
        self.assertEqual(paired_interval([detector], [cascade], "recovered_regions", "positive_regions"), [.5, .5])
