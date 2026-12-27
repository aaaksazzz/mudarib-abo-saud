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

    def test_homepage_has_clean_mobile_app_shell(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn('name="viewport"', response.text)
        self.assertIn('rel="manifest"', response.text)
        self.assertIn('id="install-app"', response.text)
        self.assertNotIn("DATA INTEGRITY", response.text)

    def test_pwa_manifest_and_root_service_worker(self):
        manifest = self.client.get("/static/manifest.webmanifest")
        worker = self.client.get("/sw.js")
        self.assertEqual(manifest.status_code, 200)
        self.assertEqual(manifest.json()["display"], "standalone")
        self.assertEqual(worker.status_code, 200)
        self.assertEqual(worker.headers.get("Service-Worker-Allowed"), "/")
        self.assertIn("/api/", worker.text)


    def test_market_navigation_is_visible_and_separate_from_market_pages(self):
        home = self.client.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertIn('aria-label="التنقل بين الأسواق"', home.text)
        self.assertIn('href="/market/crypto_spot"', home.text)
        self.assertIn('href="/market/us_futures"', home.text)
        self.assertIn('href="/market/saudi"', home.text)
        self.assertIn('id="menu-toggle"', home.text)
        market = self.client.get("/market/saudi")
        self.assertIn('id="market-title"', market.text)
        self.assertIn('href="/market/saudi"', market.text)

    def test_unknown_market_is_404(self):
        self.assertEqual(self.client.get("/market/unknown").status_code, 404)


if __name__ == "__main__":
    unittest.main()
