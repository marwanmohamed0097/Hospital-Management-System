from pathlib import Path
import sys
import unittest

project_dir = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(project_dir))

from app import app


class NursePageTests(unittest.TestCase):
    def test_nurse_page_renders(self):
        app.config.update(TESTING=True)
        response = app.test_client().get("/nurses")
        self.assertEqual(response.status_code, 200)


if __name__ == "__main__":
    unittest.main()
