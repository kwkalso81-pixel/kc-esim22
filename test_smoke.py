import unittest
from pathlib import Path

ROOT = Path(__file__).parent

class BuildSmokeTests(unittest.TestCase):
    def test_admin_ids_are_both_configured(self):
        cfg=(ROOT/"config.py").read_text(encoding="utf-8")
        self.assertIn("7782128805", cfg)
        self.assertIn("9193308942", cfg)
        self.assertIn("def admins", cfg)

    def test_required_features_have_handlers(self):
        src=(ROOT/"handlers.py").read_text(encoding="utf-8")
        for token in ("CommandStart()", "Command(\"admin\")", "F.data.startswith(\"status:\")",
                      "F.data.startswith(\"reply:\")", "F.data.startswith(\"user:card:\")",
                      "Command(\"send_broadcast\")", "Command(\"cancel\")"):
            self.assertIn(token,src)

    def test_welcome_art_exists(self):
        self.assertTrue((ROOT/"assets_welcome.png").is_file())

if __name__ == "__main__":
    unittest.main()
