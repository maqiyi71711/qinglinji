from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.core.paginator import Paginator
from django.db import IntegrityError, OperationalError
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST, require_safe
from market.models import Product
from .forms import ReservationForm
from .models import Order
from .services import ACTIVE, TradeConflict, reserve, transition
from .quotes import price_quote, quote_price


def related_orders(user):
    return Order.objects.select_related("product__seller__account_profile", "buyer__account_profile").filter(
        Q(buyer=user) | Q(product__seller=user))


def database_message(exc):
    if isinstance(exc, IntegrityError):
        return "此商品已有预约或数据发生冲突，本次操作已撤销。请刷新后重试。"
    if "locked" in str(exc).lower() or "busy" in str(exc).lower():
        return "当前预约较多，数据库正忙。本次操作未保存，请稍后刷新重试。"
    raise exc


@login_required
@require_http_methods(["GET", "POST"])
def create(request, product_id):
    product = get_object_or_404(Product.objects.select_related("seller"), pk=product_id)
    if product.status == "OFF_SHELF" and product.seller_id != request.user.pk:
        raise Http404("商品已下架")
    form = ReservationForm(request.POST if request.method == "POST" else None)
    status = 200
    unavailable = ""
    if product.seller_id == request.user.pk or product.status != "ON_SALE":
        unavailable = "只能预约其他卖家发布的在售商品。"
        status = 409
    elif request.method == "POST" and form.is_valid():
        try:
            expected_price = quote_price(request.POST.get("price_quote", ""), product.pk)
            if expected_price != product.price:
                raise TradeConflict("商品价格已变化，请核对下方最新价格，再次点击提交预约以确认。")
            order = reserve(product.pk, request.user, {**form.cleaned_data, "_expected_price": expected_price})
        except (signing.BadSignature, KeyError, TypeError, ValueError):
            form.add_error(None, "价格确认已失效，请核对最新价格后重新提交预约。")
            status = 409
        except TradeConflict as exc:
            form.add_error(None, str(exc))
            status = 409
        except (IntegrityError, OperationalError) as exc:
            form.add_error(None, database_message(exc))
            status = 409
        else:
            messages.success(request, "预约成功，请等待卖家确认面交。")
            return redirect("orders:detail", id=order.pk)
    product.refresh_from_db()
    return render(request, "orders/create.html", {
        "product": product, "form": form, "unavailable": unavailable, "price_quote": price_quote(product),
    }, status=status)


@login_required
@require_safe
def order_list(request):
    tab = request.GET.get("tab", "active")
    orders = related_orders(request.user)
    filters = {
        "buying": Q(status="COMPLETED", buyer=request.user),
        "sold": Q(status="COMPLETED", product__seller=request.user),
        "active": Q(status__in=ACTIVE),
        "cancelled": Q(status="CANCELLED"),
        "selling": Q(product__seller=request.user),
    }
    if tab not in filters:
        tab = "active"
    pending = orders.filter(status="PENDING", product__seller=request.user).count()
    page = Paginator(orders.filter(filters[tab]).order_by("-updated_at", "-pk"), 12).get_page(request.GET.get("page"))
    return render(request, "orders/list.html", {"page_obj": page, "tab": tab, "pending": pending})


@login_required
@require_safe
def detail(request, id):
    order = get_object_or_404(related_orders(request.user), pk=id)
    return render(request, "orders/detail.html", {"order": order})


def change(request, id, action):
    order = get_object_or_404(related_orders(request.user), pk=id)
    try:
        transition(order, request.user, action)
    except TradeConflict as exc:
        return render(request, "orders/conflict.html", {"order": order, "error": str(exc)}, status=409)
    except (IntegrityError, OperationalError) as exc:
        return render(request, "orders/conflict.html", {"order": order, "error": database_message(exc)}, status=409)
    messages.success(request, {"confirm": "已确认预约，请按时面交。", "complete": "交易已完成，商品已售出。",
                              "reject": "已拒绝预约，商品已恢复在售。",
                              "cancel": "预约已取消，商品已恢复在售。"}[action])
    return redirect("orders:detail", id=id)


@login_required
@require_POST
def confirm(request, id):
    return change(request, id, "confirm")


@login_required
@require_POST
def complete(request, id):
    return change(request, id, "complete")


@login_required
@require_POST
def cancel(request, id):
    return change(request, id, "cancel")


@login_required
@require_POST
def reject(request, id):
    return change(request, id, "reject")
