from django import forms
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from .models import Review
from .views import related_orders


class ReviewForm(forms.Form):
    stars = forms.TypedChoiceField(
        label="评分", choices=[("", "暂不评分"), *((n, f"{n} 星") for n in range(1, 6))],
        coerce=int, empty_value=None, required=False,
    )

    body = forms.CharField(label="文字评价", max_length=500, required=False,
                           widget=forms.Textarea(attrs={"rows": 4}))


@login_required
@require_http_methods(["GET", "POST"])
def review(request, id):
    order = get_object_or_404(related_orders(request.user), pk=id, status="COMPLETED")
    recipient = order.product.seller if request.user.pk == order.buyer_id else order.buyer
    if recipient.pk == request.user.pk:
        raise PermissionDenied
    recorded = Review.objects.filter(order=order, author=request.user).exists()
    form = ReviewForm(request.POST if request.method == "POST" else None)
    if not recorded and request.method == "POST" and form.is_valid():
        if form.cleaned_data["stars"] or form.cleaned_data["body"]:
            with transaction.atomic():
                Review.objects.get_or_create(order=order, author=request.user, defaults={
                    "recipient": recipient, **form.cleaned_data,
                })
        return redirect("orders:detail", id=id)
    return render(request, "orders/review.html", {
        "order": order, "member": recipient, "form": form, "recorded": recorded,
    })
