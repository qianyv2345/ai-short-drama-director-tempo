"""Check that known non-cast tags do not create or hide people in studio prompts."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

SLOW = Path(__file__).resolve().parents[1] / "skills" / "ai-short-drama-director-slow"
EXAMPLES = SLOW / "examples"
PWSH = shutil.which("pwsh")


@unittest.skipUnless(PWSH, "PowerShell 7 is required for studio audit tests")
class AssetTagTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.text = (EXAMPLES / "direct_voice_bridge_9x16.md").read_text("utf-8-sig")
        self.cast = self.directory / "cast.json"
        shots = [{"id": "1-01", "visible": ["简禾"]},
                 {"id": "1-02", "visible": ["值班员"]},
                 {"id": "1-03", "visible": ["值班员"]}]
        self.cast.write_text(json.dumps({"shots": shots}), encoding="utf-8")

    def audit(self, *args, code=0):
        prompt = self.directory / "制作稿.md"
        prompt.write_text(self.text, encoding="utf-8")
        result = subprocess.run([PWSH, "-NoProfile", "-File",
                                 str(SLOW / "scripts/audit_video_prompt.ps1"),
                                 "-PromptPath", str(prompt), "-MaxSegmentSeconds", "15",
                                 "-AspectRatio", "9:16", *args], capture_output=True,
                                timeout=30, encoding="utf-8", errors="replace")
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout

    def test_scene_and_prop_do_not_count_as_faces(self):
        self.text = self.text.replace("蓝灯在台面", "@蓝灯在台面").replace(
            "@值班员位于右一位门内", "@值班员位于@试灯间右一位门内")
        self.assertIn("MULTI_FACE_RISK_9X16", self.audit())
        report = self.audit("-NonCastAsset", "@蓝灯,试灯间", "-VisibleCastPath", str(self.cast))
        self.assertNotIn("MULTI_FACE_RISK_9X16", report)
        self.assertIn("SCOPED_CONTRACT", report)

    def test_owner_name_in_prop_does_not_imply_owner_is_present(self):
        self.text = self.text.replace("双手托盘，", "双手托着@简禾的木盘，")
        report = self.audit("-NonCastAsset", "简禾的木盘", "-VisibleCastPath", str(self.cast))
        self.assertNotIn("MULTI_FACE_RISK_9X16", report)

    def test_real_second_actor_still_warns(self):
        self.text = self.text.replace("蓝灯在台面", "@值班员身边的@蓝灯在台面")
        report = self.audit("-NonCastAsset", "蓝灯,值班")
        self.assertIn("MULTI_FACE_RISK_9X16", report)

    def test_prop_cannot_bypass_entity_audit(self):
        self.text = self.text.replace("@简禾坐于", "@备用灯前的@简禾坐于")
        report = self.audit("-NonCastAsset", "备用灯", "-ExpectedEntity", "简禾,值班员",
                            "-StrictEntityAudit", code=1)
        self.assertIn("FAIL ENTITY_EXTRA", report)

    def test_prop_alone_does_not_satisfy_owner_name(self):
        self.text = self.text.replace("蓝灯在台面", "@林乔的灯在台面")
        report = self.audit("-NonCastAsset", "林乔的灯", "-ExpectedEntity",
                            "简禾,值班员,林乔,林乔的灯", "-StrictEntityAudit")
        self.assertIn("missing=林乔 ", report)

    def test_conflicting_cast_and_asset_name_needs_review(self):
        report = self.audit("-NonCastAsset", "简禾", code=1)
        self.assertIn("CAST_ASSET_COLLISION", report)


if __name__ == "__main__":
    unittest.main()
