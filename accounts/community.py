from io import BytesIO
from uuid import uuid4

from django import forms
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Avg, Count, IntegerField, OuterRef, Q, Subquery, Value
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_safe
from PIL import Image, ImageOps

from market.models import Product
from orders.models import Order
from orders.review_visibility import published_reviews
from .forms import ProfileForm
from .models import Profile


class CommunityProfileForm(forms.ModelForm):
    avatar = forms.FileField(
        label="更换头像", required=False,
        widget=forms.FileInput(attrs={"accept": "image/jpeg,image/png,image/webp", "data-avatar-input": ""}),
    )
    public_fields = forms.MultipleChoiceField(
        label="允许公开的资料", choices=Profile.PUBLIC_FIELDS.items(),
        widget=forms.CheckboxSelectMultiple, required=False,
    )

    class Meta:
        model = Profile
        fields = ("nickname", "avatar", "college", "major", "grade", "campus", "bio", "public_fields")
        widgets = {"bio": forms.Textarea(attrs={"rows": 3})}

    def clean_avatar(self):
        file = self.cleaned_data["avatar"]
        if "avatar" not in self.files:
            return None
        if file.size > 4 * 1024 * 1024:
            raise forms.ValidationError("头像文件不能超过 4 MB。")
        try:
            with Image.open(file, formats=("JPEG", "PNG", "WEBP")) as source:
                if max(source.size) > 4096:
                    raise forms.ValidationError("头像宽高均不能超过 4096 像素。")
                avatar = ImageOps.fit(ImageOps.exif_transpose(source).convert("RGBA"), (384, 384))
                with BytesIO() as out:
                    avatar.save(out, "WEBP", quality=85)
                    return ContentFile(out.getvalue(), name=f"{uuid4().hex}.webp")
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
            raise forms.ValidationError("请上传有效的 JPG、PNG 或 WebP 图片。") from error


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def edit(request):
    record = getattr(request.user, "account_profile", None) or Profile(user=request.user)
    bound = request.method == "POST"
    # Names and email remain on Django's existing User model.
    user_form = ProfileForm(request.POST if bound else None, instance=request.user)
    profile_form = CommunityProfileForm(request.POST if bound else None, request.FILES or None, instance=record)
    if bound and all([user_form.is_valid(), profile_form.is_valid()]):
        new_file = profile_form.cleaned_data["avatar"]
        stored = None
        try:
            with transaction.atomic():
                user_form.save(commit=False).save(update_fields=["first_name", "email"])
                saved, _ = Profile.objects.get_or_create(user=request.user)
                previous = saved.avatar.name
                changed = []
                for field in profile_form.Meta.fields:
                    if field != "avatar":
                        setattr(saved, field, profile_form.cleaned_data[field])
                        changed.append(field)
                if new_file:
                    saved.avatar.save(new_file.name, new_file, save=False)
                    stored = saved.avatar.name
                    changed.append("avatar")
                saved.save(update_fields=changed)
                if stored and previous:
                    transaction.on_commit(lambda: saved.avatar.storage.delete(previous), robust=True)
        except Exception:
            if stored:
                saved.avatar.storage.delete(stored)
            raise
        return redirect("accounts:profile")
    return render(request, "accounts/community_edit.html", {
        "form": user_form, "profile_form": profile_form, "record": record,
    })


def member_stats():
    completed = Order.objects.filter(status="COMPLETED").filter(
        Q(buyer=OuterRef("pk")) | Q(product__seller=OuterRef("pk"))
    ).order_by().annotate(group=Value(1)).values("group").annotate(total=Count("pk"))
    scores = published_reviews().filter(recipient_id=OuterRef("pk"), stars__isnull=False)
    scores = scores.order_by().values("recipient_id").annotate(rating=Avg("stars"), total=Count("pk"))
    return User.objects.filter(is_active=True).select_related("account_profile").annotate(
        rating=Subquery(scores.values("rating")),
        score_count=Coalesce(Subquery(scores.values("total")), 0),
        trade_count=Coalesce(Subquery(completed.values("total")[:1]), 0, output_field=IntegerField()),
    )


@require_safe
def public_profile(request, pk):
    member = get_object_or_404(member_stats(), pk=pk)
    products = Product.objects.filter(seller=member).select_related("seller__account_profile").order_by("-created_at", "-pk")
    reviews = published_reviews().filter(recipient=member).exclude(body="").select_related("author__account_profile")
    return render(request, "accounts/public.html", {
        "member": member,
        "on_sale": Paginator(products.filter(status="ON_SALE"), 12).get_page(request.GET.get("sale")),
        "sold": Paginator(products.filter(status="SOLD", show_sold_publicly=True), 12).get_page(request.GET.get("sold")),
        "reviews": Paginator(reviews, 12).get_page(request.GET.get("reviews")),
    })


@require_safe
def search_members(request):
    query = request.GET.get("q", "").strip()[:80]
    members = User.objects.none()
    if query:
        identity = request.user.pk if request.user.is_authenticated else request.META.get("REMOTE_ADDR", "")
        key = f"member-search:{identity}"
        if not cache.add(key, 1, 60):
            try:
                if cache.incr(key) > 60:
                    return render(request, "accounts/search.html", {"query": query, "limited": True}, status=429)
            except ValueError:
                cache.add(key, 1, 60)
        active = Product.objects.filter(seller=OuterRef("pk"), status="ON_SALE").order_by()
        counts = active.values("seller").annotate(total=Count("pk")).values("total")
        members = member_stats().filter(Q(username__icontains=query) | Q(account_profile__nickname__icontains=query)).annotate(
            listing_count=Coalesce(Subquery(counts), 0, output_field=IntegerField()),
        ).order_by("username", "pk")
    return render(request, "accounts/search.html", {
        "query": query, "page_obj": Paginator(members, 20).get_page(request.GET.get("page")),
    })
