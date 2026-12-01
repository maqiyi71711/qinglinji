from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import resolve


class ProjectRouteTests(TestCase):
    def test_public_pages_and_navigation_use_project_routes(self):
        self.assertEqual(settings.ROOT_URLCONF, "config.urls")
        for url, view_name in (
            ("/", "home"),
            ("/accounts/login/", "accounts:login"),
            ("/accounts/register/", "accounts:register"),
            ("/products/", "catalog:product_list"),
        ):
            with self.subTest(url=url):
                self.assertEqual(resolve(url).view_name, view_name)
                self.assertEqual(self.client.get(url).status_code, 200)

        home = self.client.get("/")
        for url in ("/accounts/login/", "/accounts/register/", "/products/new/"):
            self.assertContains(home, f'href="{url}"')

    def test_guest_can_log_in_and_return_to_the_publish_form(self):
        publish = "/products/new/"
        profile = "/accounts/profile/"
        login = "/accounts/login/"
        logout = "/accounts/logout/"
        for url in (publish, profile):
            with self.subTest(url=url):
                self.assertRedirects(self.client.get(url), f"{login}?next={url}")

        client = Client(enforce_csrf_checks=True)
        password = "Cedar!Studio-802"
        client.get("/accounts/register/")
        registration = client.post("/accounts/register/", {
            "username": "route_student",
            "password1": password,
            "password2": password,
            "csrfmiddlewaretoken": client.cookies["csrftoken"].value,
        })
        self.assertRedirects(registration, profile)
        self.assertTrue(get_user_model().objects.filter(username="route_student").exists())

        home = client.get("/")
        self.assertContains(home, f'href="{profile}"')
        self.assertContains(home, f'action="{logout}"')
        self.assertContains(home, f'href="{publish}"')
        self.assertNotContains(home, 'href="/accounts/register/"')
        self.assertEqual(client.get(publish).status_code, 200)

        self.assertRedirects(client.post(logout, {
            "csrfmiddlewaretoken": client.cookies["csrftoken"].value,
        }), "/")
        client.get(f"{login}?next={publish}")
        self.assertRedirects(client.post(login, {
            "username": "route_student",
            "password": password,
            "next": publish,
            "csrfmiddlewaretoken": client.cookies["csrftoken"].value,
        }), publish)
