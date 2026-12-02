from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView, PasswordChangeView
from django.core.paginator import Paginator
from django.db.models import Avg
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.utils.translation import override
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_safe

from orders.review_visibility import published_reviews

from .forms import ChangePasswordForm, LoginForm, RegistrationForm
from .models import Profile


class ChineseFormMixin:
    def dispatch(self, request, *args, **kwargs):
        with override("zh-hans"):
            return super().dispatch(request, *args, **kwargs)


class AccountLoginView(ChineseFormMixin, LoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    next_page = reverse_lazy("home")


class AccountLogoutView(LogoutView):
    http_method_names = ["post"]
    next_page = reverse_lazy("home")


class AccountPasswordView(ChineseFormMixin, PasswordChangeView):
    template_name = "accounts/form.html"
    form_class = ChangePasswordForm
    success_url = reverse_lazy("accounts:profile")
    extra_context = {"heading": "修改密码", "submit_label": "保存密码"}

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, "密码已更新。")
        return response


@require_http_methods(["GET", "POST"])
def register(request):
    if request.user.is_authenticated:
        return redirect("accounts:profile")
    with override("zh-hans"):
        form = RegistrationForm(request.POST if request.method == "POST" else None)
        if request.method == "POST" and form.is_valid():
            login(request, form.save())
            messages.success(request, "注册成功，欢迎来到青邻集。")
            return redirect("accounts:profile")
        return render(request, "accounts/register.html", {"form": form})


@login_required
@never_cache
@require_safe
def profile(request):
    reviews = published_reviews().filter(recipient=request.user)
    rating = reviews.aggregate(average=Avg("stars"))["average"]
    page = Paginator(reviews.select_related("author__account_profile", "order__product"), 12)
    record = getattr(request.user, "account_profile", None)
    details = [(label, getattr(record, field)) for field, label in Profile.PUBLIC_FIELDS.items()
               if record and field != "first_name" and getattr(record, field)]
    return render(request, "accounts/profile.html", {
        "details": details, "rating": rating, "page_obj": page.get_page(request.GET.get("page")),
    })
