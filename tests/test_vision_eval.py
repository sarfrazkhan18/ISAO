import importlib.util
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from isao.schemas import HMIReading


SPEC = importlib.util.spec_from_file_location("vision_eval", Path("eval/vision_eval.py"))
vision_eval = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(vision_eval)


class VisionEvalTests(unittest.TestCase):
    def test_parse_reading_strips_json_fence(self):
        reading = vision_eval.parse_reading("```json\n{\"screen_type\":\"unknown\",\"alarms\":[],\"key_values\":[],\"overall_state\":\"No readable text\",\"confidence\":\"low\",\"unreadable_regions\":true}\n```")
        self.assertEqual(reading.confidence, "low")

    def test_scores_unexpected_tag_as_hallucination(self):
        expected = HMIReading(screen_type="alarm_summary", alarms=[{"tag": "PIT-101", "description": "High pressure", "priority": "HIGH", "state": "ACTIVE"}], key_values=[], overall_state="Alarm", confidence="high", unreadable_regions=False)
        actual = HMIReading(screen_type="alarm_summary", alarms=[{"tag": "PIT-999", "description": "Invented", "priority": "HIGH", "state": "ACTIVE"}], key_values=[], overall_state="Alarm", confidence="high", unreadable_regions=False)
        score = vision_eval.score_reading("screen", actual, expected)
        self.assertEqual(score.tag_accuracy, 0.0)
        self.assertEqual(score.hallucination_rate, 1.0)


if __name__ == "__main__":
    unittest.main()
