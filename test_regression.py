import ast
from pathlib import Path
import unittest

ROOT = Path(__file__).parent

class RegressionTests(unittest.TestCase):
    def test_all_python_files_parse(self):
        for path in ROOT.glob("*.py"):
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path))

    def test_exact_superadmin_allowlist(self):
        cfg = (ROOT / "config.py").read_text(encoding="utf-8")
        self.assertIn("return {7782128805, 9193308942}", cfg)

    def test_only_approved_operators(self):
        src = (ROOT / "handlers.py").read_text(encoding="utf-8")
        self.assertIn('{"ВТБ", "Газпром", "Альфа", "Ростелеком",}', src)

    def test_admin_fsm_handlers_are_guarded(self):
        src = (ROOT / "handlers.py").read_text(encoding="utf-8")
        names = ["search_results", "note_save", "merge_finish", "template_title",
                 "template_body", "schedule_body", "schedule_time"]
        for name in names:
            start = src.index(f"async def {name}(")
            body = src[start:src.find("\\n@router.", start) if src.find("\\n@router.", start) >= 0 else len(src)]
            self.assertIn("if not admin(m.from_user.id)", body, name)

    def test_welcome_asset_is_present(self):
        self.assertTrue((ROOT / "assets_welcome.png").is_file())

if __name__ == "__main__":
    unittest.main()
