"""Synthetic continuity and timing tests. Run with python -B -m unittest discover -s tests."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1] / "skills"
FAST = ROOT / "ai-short-drama-director-fast"
SLOW = ROOT / "ai-short-drama-director-slow"
EXAMPLES = SLOW / "examples"


def load_script(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


pacing = load_script(FAST / "scripts/check_pacing.py")
pairs = load_script(SLOW / "scripts/check_pairs.py")


class ActionTests(unittest.TestCase):
    header = "## 2-S01A｜15秒版｜16:9横屏｜包含2-03A｜6秒\n"
    label = "2-S01A/2-03A"
    shot = "**0-6秒｜2-03A**\n"

    def test_existing_mode(self):
        original = pacing.inspect(self.header + self.shot)
        self.assertEqual(original["minimum"], 6)
        self.assertNotIn("review", original)
        self.assertTrue(pacing.inspect(self.header + "**0-1秒｜2-03A**")["errors"])

    def test_delay_overrun_even_with_long_shot(self):
        result = pacing.inspect(self.header + self.shot, [
            (self.label, "0", "0.3", "0.1+0.2"),
            (self.label, "5.5", "6", "0.5+0.5"),
        ])
        self.assertFalse(result["errors"])
        self.assertEqual((len(result["budgets"]), len(result["review"])), (1, 1))

    def test_crossing_real_cut_in_each_format(self):
        camera = "0-3秒：掌心；3-6秒：切到门边。"
        for body in [self.shot + "运镜：" + camera, self.shot + "摄影机调度：" + camera,
                     "0-6秒｜2-03A：" + camera, self.shot + "运镜：3秒时切回掌心。"]:
            with self.subTest(body=body):
                bad = pacing.inspect(self.header + body, [(self.label, "2", "4", "1")])
                self.assertTrue(bad["errors"])
                good = pacing.inspect(self.header + body, [
                    (self.label, "0", "3", "2+1"), (self.label, "3", "6", "1+2")])
                self.assertFalse(good["errors"] or good["review"])

    def test_rack_focus_is_not_a_cut(self):
        for motion in ["移焦到门边", "切换焦点到门边", "切换焦距跟住手指"]:
            body = self.shot + "运镜：0-3秒：掌心；3-6秒：" + motion + "。"
            result = pacing.inspect(self.header + body, [(self.label, "2", "4", "1")])
            self.assertFalse(result["errors"])

    def test_invalid_windows(self):
        for values in [("0", "0", "1"), ("1", "0", "1"), ("0", "7", "1"),
                       ("0", "1", "nan"), ("0", "1", "0"), ("0", "1", "1++1"),
                       ("-1", "1", "1"), ("0", "1", "-1")]:
            with self.subTest(values=values):
                self.assertTrue(pacing.inspect(self.header + self.shot, [(self.label, *values)])["errors"])

    def test_missing_or_ambiguous_shot(self):
        text = self.header + self.shot
        self.assertTrue(pacing.inspect(text, [("2-S01/2-03", "1", "2", "1")])["errors"])
        self.assertTrue(pacing.inspect(text * 2, [(self.label, "1", "2", "1")])["errors"])

    def test_cli(self):
        for duration, code in [("2+0.5+0.5", 0), ("2+0.5+1", 2), ("0", 1)]:
            result = subprocess.run([
                sys.executable, "-B", "-X", "utf8", str(FAST / "scripts/check_pacing.py"),
                str(EXAMPLES / "direct_voice_bridge_9x16.md"), "--action",
                "1-S02/1-03", "0", "3", duration], capture_output=True, timeout=15)
            self.assertEqual(result.returncode, code, result.stderr)
            self.assertIn((b"PASS", b"FAIL", b"REVIEW")[code], result.stdout.splitlines()[-1])


class RevealTests(unittest.TestCase):
    def setUp(self):
        self.text = (EXAMPLES / "reveal.md").read_text("utf-8-sig")
        self.plan = json.loads((EXAMPLES / "reveal.pairs.json").read_text("utf-8-sig"))

    def test_legacy_fixtures(self):
        for text, plan in [("pair.md", "pair.json"), ("counter-pass_9x16.md", "counter-pass.pairs.json")]:
            result = pairs.audit((EXAMPLES / text).read_text("utf-8-sig"),
                                 json.loads((EXAMPLES / plan).read_text("utf-8-sig")))
            self.assertEqual(result["status"], "PASS")

    def test_reveal_then_insert(self):
        self.assertEqual(pairs.audit(self.text, self.plan)["status"], "PASS")

    def test_camera_change_cannot_open_box(self):
        for mode in ["insert", "reaxis", "continuous"]:
            self.plan["cuts"][0]["mode"] = mode
            self.assertEqual(pairs.audit(self.text, self.plan)["status"], "FAIL")

    def test_unexplained_count_change(self):
        self.plan["cuts"][1].pop("bridge")
        self.assertEqual(pairs.audit(self.text, self.plan)["status"], "FAIL")

    def test_unknown_count_is_not_zero(self):
        cut = self.plan["cuts"][1]
        cut["checks"][1]["in"] = [None, "遮挡，不能清点"]
        cut.pop("bridge")
        self.assertEqual(pairs.audit(self.text, self.plan)["status"], "REVIEW")

    def test_invalid_counts(self):
        for value in [True, False, -1, 1.5, "3"]:
            self.plan["cuts"][0]["checks"][1]["in"][0] = value
            self.assertEqual(pairs.audit(self.text, self.plan)["status"], "FAIL")

    def test_visibility_requires_evidence(self):
        cut = self.plan["cuts"][0]
        cut["checks"].append({"field": "visibility", "out": ["藏住", "完全不可见"],
                              "in": ["露出", "并排露出"]})
        cut["bridge"]["changes"].append("visibility")
        self.assertEqual(pairs.audit(self.text, self.plan)["status"], "PASS")
        cut["checks"][-1]["in"][1] = "并不存在的文字"
        self.assertEqual(pairs.audit(self.text, self.plan)["status"], "FAIL")


if __name__ == "__main__":
    unittest.main()
