import unittest
from datetime import date
from stp_autoblog import TOPICS, build_article


class STPAutoBlogTests(unittest.TestCase):
    def test_topic_library_has_distinct_seo_slugs(self):
        self.assertGreaterEqual(len(TOPICS), 12)
        self.assertEqual(len({topic["slug"] for topic in TOPICS}), len(TOPICS))

    def test_daily_article_is_published_arabic_and_search_ready(self):
        article = build_article(date(2026, 12, 15))
        self.assertEqual(article["kind"], "blog")
        self.assertEqual(article["language"], "ar")
        self.assertTrue(article["published"])
        self.assertTrue(article["slug"].endswith("2026-12-15"))
        self.assertTrue(article["meta_title"])
        self.assertTrue(article["meta_description"])
        self.assertGreater(len(article["body"]), 1200)
        self.assertIn("لا توجد طريقة تضمن الربح", article["body"])

    def test_different_days_get_different_unique_article_urls(self):
        one = build_article(date(2026, 12, 15))
        two = build_article(date(2026, 12, 16))
        self.assertNotEqual(one["slug"], two["slug"])


if __name__ == "__main__":
    unittest.main()
