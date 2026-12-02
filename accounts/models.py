from django.conf import settings
from django.db import models


class Profile(models.Model):
    PUBLIC_FIELDS = {
        "first_name": "真实姓名",
        "college": "学院",
        "major": "专业",
        "grade": "年级",
        "campus": "校区",
        "bio": "个人简介",
    }

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="account_profile",
    )
    nickname = models.CharField("昵称", max_length=32, blank=True)
    avatar = models.ImageField("头像", upload_to="avatars/", blank=True)
    college = models.CharField("学院", max_length=80, blank=True)
    major = models.CharField("专业", max_length=80, blank=True)
    grade = models.CharField("年级", max_length=32, blank=True)
    campus = models.CharField("校区", max_length=50, blank=True)
    bio = models.TextField("个人简介", max_length=400, blank=True)
    public_fields = models.JSONField(default=list, blank=True)

    @property
    def public_details(self):
        for field, label in self.PUBLIC_FIELDS.items():
            if field in self.public_fields:
                value = self.user.first_name if field == "first_name" else getattr(self, field)
                if value:
                    yield label, value
