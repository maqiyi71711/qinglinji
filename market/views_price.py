from decimal import Decimal
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import OperationalError
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods
from .models import Product
from .pricing import update_product


class PriceForm(forms.Form):
    price = forms.DecimalField(label="新价格（元）", min_value=Decimal("0.01"), max_digits=10, decimal_places=2,
                               widget=forms.NumberInput(attrs={"class": "form-control", "step": "0.01", "min": "0.01"}))


def change_price(product_id, seller, price, version=None):
    return update_product(product_id, seller, {'price': price}, version, price_only=True)


@login_required
@require_http_methods(["GET", "POST"])
def price_edit(request, pk):
    product = get_object_or_404(Product.objects.select_related("seller"), pk=pk, seller=request.user)
    form = PriceForm(request.POST if request.method == "POST" else None, initial={"price": product.price})
    available = product.status == "ON_SALE" and not product.orders.filter(status__in=("PENDING", "CONFIRMED")).exists()
    status = 200
    if not available:
        return HttpResponse("仅无有效预约的在售商品可修改价格。", status=409)
    if request.method == "POST" and form.is_valid():
        try:
            change_price(pk, request.user, form.cleaned_data["price"], product.updated_at)
        except ValueError as exc:
            form.add_error(None, str(exc)); status = 409
        except OperationalError as exc:
            if "locked" not in str(exc).lower() and "busy" not in str(exc).lower():
                raise
            form.add_error(None, "数据库正忙，本次未保存，请稍后重试。"); status = 409
        else:
            messages.success(request, "商品价格已更新，历史订单金额保持不变。")
            return redirect("catalog:product_detail", pk=pk)
    return render(request, "market/manage/price.html", {"product": product, "form": form}, status=status)
