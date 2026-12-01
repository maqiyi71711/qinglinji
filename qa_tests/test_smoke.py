from django.contrib.staticfiles import finders
from django.templatetags.static import static
from django.test import TestCase
from django.urls import reverse


class SmokeTests(TestCase):
    def test_homepage_accessible(self):
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "青邻集")

    def test_homepage_uses_shared_templates(self):
        response = self.client.get(reverse("home"))
        self.assertTemplateUsed(response, "home.html")
        self.assertTemplateUsed(response, "base.html")

    def test_homepage_links_existing_stylesheet(self):
        self.assertIsNotNone(finders.find("style.css"))
        response = self.client.get(reverse("home"))
        self.assertContains(response, static("style.css"))
