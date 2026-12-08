import tempfile
import unittest
from pathlib import Path

from prioriza.data import annotations
from prioriza.protocol import measure


class CricLabelsTest(unittest.TestCase):
    def test_long_negative_label_is_counted_as_nilm(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "annotations.csv").write_text(
                "image_id,nucleus_x,nucleus_y,bethesda_system\n"
                "1,10,20,Negative for intraepithelial lesion\n"
                "1,30,40,ASC-US\n", encoding="utf-8")
            points = annotations(root)[1]
            self.assertEqual(points, [(9.0, 19.0, "NILM"), (29.0, 39.0, "ASC-US")])
            self.assertEqual(measure([], points, 36)["abnormal"], 1)
