from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse

User = get_user_model()


@override_settings(ROOT_URLCONF="accounts.local_urls")
class AccountTests(TestCase):
    password = "Maple%Shelf-7546"

    def setUp(self):
        self.profile = reverse("accounts:profile")
        self.login_url = reverse("accounts:login")
        self.register_url = reverse("accounts:register")

    def credentials(self, **changes):
        return {
            "username": "campus_reader", "email": "reader@example.com",
            "password1": self.password, "password2": self.password, **changes,
        }

    def test_register_creates_user_and_starts_session(self):
        self.assertRedirects(self.client.post(self.register_url, self.credentials()), self.profile)
        user = User.objects.get(username="campus_reader")
        self.assertTrue(user.check_password(self.password))
        self.assertEqual(self.client.session["_auth_user_id"], str(user.pk))
        self.assertTemplateUsed(self.client.get(self.profile), "base.html")

    def test_duplicate_username_is_rejected(self):
        User.objects.create_user(username="campus_reader")
        response = self.client.post(self.register_url, self.credentials())
        self.assertEqual(response.context["form"].errors.as_data()["username"][0].code, "unique")
        self.assertEqual(User.objects.count(), 1)

    def test_password_confirmation_and_complexity(self):
        for changes, code in (
            ({"password2": "different"}, "password_mismatch"),
            ({"password1": "123", "password2": "123"}, "password_too_short"),
        ):
            with self.subTest(code=code):
                response = self.client.post(self.register_url, self.credentials(**changes))
                self.assertIn(code, [
                    error.code for error in response.context["form"].errors.as_data()["password2"]
                ])
        self.assertFalse(User.objects.exists())

    def test_wrong_password_is_rejected_with_chinese_error(self):
        User.objects.create_user(username="campus_reader", password=self.password)
        response = self.client.post(self.login_url, {
            "username": "campus_reader", "password": "wrong",
        })
        self.assertContains(response, "用户名或密码不正确")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_login_returns_to_requested_page(self):
        User.objects.create_user(username="campus_reader", password=self.password)
        self.assertRedirects(self.client.post(self.login_url, {
            "username": "campus_reader", "password": self.password, "next": self.profile,
        }), self.profile)

    def test_login_rejects_external_redirect(self):
        User.objects.create_user(username="campus_reader", password=self.password)
        self.assertRedirects(self.client.post(self.login_url, {
            "username": "campus_reader", "password": self.password, "next": "//example.org/",
        }), reverse("home"))

    def test_profile_requires_login(self):
        self.assertRedirects(self.client.get(self.profile), f"{self.login_url}?next={self.profile}")

    def test_logout_requires_post_and_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(User.objects.create_user(username="campus_reader"))
        logout = reverse("accounts:logout")
        self.assertEqual(client.get(logout).status_code, 405)
        self.assertEqual(client.post(logout).status_code, 403)
        client.get(self.profile)
        token = client.cookies["csrftoken"].value
        self.assertRedirects(client.post(logout, {"csrfmiddlewaretoken": token}), reverse("home"))
        self.assertNotIn("_auth_user_id", client.session)

    def test_edit_profile_updates_only_allowed_fields(self):
        user = User.objects.create_user(username="campus_reader", password=self.password)
        self.client.force_login(user)
        response = self.client.post(reverse("accounts:profile_edit"), {
            "email": "new@example.com", "first_name": "小青", "is_staff": "True", "username": "other",
        })
        self.assertRedirects(response, self.profile)
        user.refresh_from_db()
        self.assertEqual((user.email, user.first_name), ("new@example.com", "小青"))
        self.assertEqual(user.username, "campus_reader")
        self.assertFalse(user.is_staff)
        self.assertTrue(user.check_password(self.password))

    def test_password_change_checks_old_password_and_retains_session(self):
        user = User.objects.create_user(username="campus_reader", password=self.password)
        self.client.force_login(user)
        url = reverse("accounts:password_change")
        new_password = "Banana#Chair-024"
        data = {"old_password": "wrong", "new_password1": new_password, "new_password2": new_password}
        self.assertIn("old_password", self.client.post(url, data).context["form"].errors)
        data["old_password"] = self.password
        self.assertRedirects(self.client.post(url, data), self.profile)
        user.refresh_from_db()
        self.assertTrue(user.check_password(new_password))
        self.assertEqual(self.client.get(self.profile).status_code, 200)
