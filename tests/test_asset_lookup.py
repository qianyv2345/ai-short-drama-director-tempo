"""Asset discovery tests use only synthetic project files."""
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest

SCRIPT = (Path(__file__).resolve().parents[1] / "skills" /
          "ai-short-drama-director-slow" / "scripts" / "find_assets.py")
search = runpy.run_path(str(SCRIPT))["search"]


class AssetLookupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name) / "项目 A"
        self.project.mkdir()

    def put(self, name, value=b""):
        path = self.project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value if isinstance(value, bytes) else value.encode("utf-8"))
        return path

    def find(self, *terms):
        return search(self.project, terms)

    def test_alias_and_distinct_versions(self):
        self.put("资产清单.json", json.dumps([{"姓名": "林乔", "别名": ["小乔"]}]))
        self.put("资料/资产/角色/林乔/夜班.png")
        self.put("资料/资产/角色/林乔/日常.jpg")
        self.put("场景表.csv", "\ufeff名称,特征\n旧车站,拱窗\n")
        self.put("素材/道具/物件.md", "# 第四场\n铜哨，窄扁吹口")
        first = self.find("@小乔", "旧车站", "铜哨")
        matches = {item["path"]: item for item in first["candidates"]}
        self.assertEqual(matches["资产清单.json"]["names"], ["@小乔"])
        self.assertEqual(matches["场景表.csv"]["lines"], [2])
        self.assertEqual(matches["素材/道具/物件.md"]["lines"], [2])
        paths = {item["path"] for item in self.find("林乔")["candidates"]}
        self.assertEqual(paths, {"资产清单.json", "资料/资产/角色/林乔/夜班.png",
                                 "资料/资产/角色/林乔/日常.jpg"})

    def test_no_asset_does_not_turn_script_into_reference(self):
        self.put("剧本.md", "林乔在旧车站拿起铜哨。")
        self.put("原稿/林乔-剧本.txt", "林乔穿红外套。")
        self.put("node_modules/assets/林乔.png")
        self.put(".git/素材/林乔.txt", "其他项目")
        self.put("skills/ai-short-drama-director-slow/references/asset-check.md", "林乔")
        (self.project.parent / "资产表.csv").write_text("林乔", encoding="utf-8")
        self.assertEqual(self.find("林乔"), {"candidates": [], "issues": [], "review": []})

    def test_generic_list_and_escaped_json_lines(self):
        self.put("清单.tsv", "姓名\t描述\n林乔\t藏青外套")
        self.put("资料/人物.jsonl", json.dumps({"name": "林乔"}) + "\n" +
                 json.dumps({"name": "小满"}))
        results = {item["path"]: item for item in self.find("林乔", "小满")["candidates"]}
        self.assertEqual(results["清单.tsv"]["lines"], [2])
        self.assertEqual(results["资料/人物.jsonl"]["lines"], [1, 2])

    def test_inventory_and_manual_review(self):
        files = ["资产清单.xlsx", "IMG_2093.jpg", "assets/props/图1.webp"]
        for name in files:
            self.put(name)
        self.put("参考图/另一个人.png")
        self.assertCountEqual(self.find("小乔")["review"], files)
        self.assertCountEqual([i["path"] for i in self.find()["candidates"]],
                              files + ["参考图/另一个人.png"])

    def test_names_are_literal_and_width_insensitive(self):
        self.put("assets/道具/Ａ-１２(左).png")
        self.put("assets/道具/A-12左.png")
        matches = self.find("a-12(左)")["candidates"]
        self.assertEqual([i["path"] for i in matches], ["assets/道具/Ａ-１２(左).png"])

    def test_broken_list_is_not_a_clean_miss(self):
        self.put("资产清单.json", "{bad")
        self.put("素材/场景表.txt", b"\xff")
        self.put("角色/林乔.jpg")
        result = subprocess.run([sys.executable, "-B", "-X", "utf8", str(SCRIPT),
                                 str(self.project), "林乔"], capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 1, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(len(data["issues"]), 2)
        self.assertEqual(data["candidates"][0]["path"], "角色/林乔.jpg")

    def test_link_does_not_import_another_project(self):
        other = self.project.parent / "隔壁"
        other.mkdir()
        (other / "林乔.jpg").touch()
        link = self.project / "参考图"
        try:
            link.symlink_to(other, target_is_directory=True)
        except OSError:
            if sys.platform != "win32":
                self.skipTest("Creating symlinks is unavailable on this host")
            # NTFS junctions do not need Windows Developer Mode.
            import _winapi
            _winapi.CreateJunction(str(other), str(link))
        self.assertTrue((link / "林乔.jpg").is_file())
        self.assertFalse(self.find("林乔")["candidates"])

    def test_missing_project_and_empty_name(self):
        with self.assertRaises(ValueError):
            search(self.project / "missing", ["小乔"])
        with self.assertRaises(ValueError):
            self.find("@")


if __name__ == "__main__":
    unittest.main()
