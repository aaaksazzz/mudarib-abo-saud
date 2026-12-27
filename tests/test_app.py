import unittest
from fastapi.testclient import TestClient

from app.main import app


class ApplicationRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_health_endpoint(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def test_market_page_renders_arabic_rtl(self):
        response = self.client.get("/market/saudi")
        self.assertEqual(response.status_code, 200)
        self.assertIn('lang="ar" dir="rtl"', response.text)
        self.assertIn("السوق السعودي", response.text)

    def test_market_api_lists_timeframes(self):
        response = self.client.get("/api/markets")
        self.assertEqual(response.status_code, 200)
        self.assertIn("15m", response.json()["timeframes"])
        self.assertIn("1M", response.json()["timeframes"])

    def test_sitemap_and_robots_exist(self):
        sitemap = self.client.get("/sitemap.xml")
        robots = self.client.get("/robots.txt")
        self.assertEqual(sitemap.status_code, 200)
        self.assertIn("/market/saudi", sitemap.text)
        self.assertEqual(robots.status_code, 200)
        self.assertIn("Sitemap:", robots.text)

    def test_unknown_market_is_404(self):
        self.assertEqual(self.client.get("/market/unknown").status_code, 404)


if __name__ == "__main__":
    unittest.main()
