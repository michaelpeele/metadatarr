import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


class HealthRouteTest(unittest.TestCase):
    def read(self, relative_path):
        return (ROOT / relative_path).read_text(encoding="utf-8")

    def test_main_owns_health_route(self):
        main = self.read("code/backend/app/main.py")
        self.assertIn('@app.get("/health")', main)

    def test_api_v1_router_has_no_health(self):
        api_init = self.read("code/backend/app/api/v1/__init__.py")
        self.assertNotIn("health", api_init)

    def test_no_api_health_module(self):
        self.assertFalse((ROOT / "code/backend/app/api/health.py").exists())


if __name__ == "__main__":
    unittest.main()
