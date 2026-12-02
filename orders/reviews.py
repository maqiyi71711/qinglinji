from django import forms
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import OperationalError, transaction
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
    status = 200
    if not recorded and request.method == "POST" and form.is_valid():
        try:
            if form.cleaned_data["stars"] or form.cleaned_data["body"]:
                with transaction.atomic():
                    Review.objects.get_or_create(order=order, author=request.user, defaults={
                        "recipient": recipient, **form.cleaned_data,
                    })
        except OperationalError as exc:
            if not any(word in str(exc).lower() for word in ("locked", "busy")):
                raise
            form.add_error(None, "数据库正忙，评价未保存，请稍后重新提交。")
            status = 409
        else:
            return redirect("orders:detail", id=id)
    return render(request, "orders/review.html", {
        "order": order, "member": recipient, "form": form, "recorded": recorded,
    }, status=status)
