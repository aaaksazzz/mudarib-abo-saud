import unittest
from fastapi.testclient import TestClient

from app.main import app
from app.universe import MARKETS


class ApplicationRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_health_endpoint(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")
        self.assertEqual(response.headers.get("Cache-Control"), "no-store, no-cache, must-revalidate, max-age=0")
        self.assertEqual(response.headers.get("X-Frame-Options"), "DENY")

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
        self.assertIn("Disallow: /admin", robots.text)
        self.assertNotIn("/admin", sitemap.text)
        self.assertNotIn("/login", sitemap.text)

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

    def test_account_pages_are_not_indexable_or_cached(self):
        for path in ("/login", "/register", "/admin"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200)
            self.assertIn("noindex,nofollow", response.text)
            self.assertIn("no-store", response.headers.get("Cache-Control", ""))

    def test_every_market_has_its_own_page(self):
        for market in MARKETS:
            with self.subTest(market=market):
                response = self.client.get(f"/market/{market}")
                self.assertEqual(response.status_code, 200)
                self.assertIn("market-direction-label", response.text)
                self.assertIn("recommendation-cards", response.text)

    def test_market_page_shows_only_direction_and_recommendations(self):
        response = self.client.get("/market/crypto_futures")
        self.assertEqual(response.status_code, 200)
        for visible in ("اتجاه السوق", "التوصيات", "recommendation-cards", "market-direction-label"):
            self.assertIn(visible, response.text)
        for removed in ("breadth-stats", "breadth-basis", "id=\\"status\\"", "id=\\"trending\\"", "DATA INTEGRITY", "شفافية البيانات", "الأدوات التي شملها الفحص"):
            self.assertNotIn(removed, response.text)

    def test_unknown_market_is_404(self):
        self.assertEqual(self.client.get("/market/unknown").status_code, 404)


if __name__ == "__main__":
    unittest.main()
