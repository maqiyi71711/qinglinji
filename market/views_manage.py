from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import Http404, HttpResponse
from django.db import OperationalError
from django.db.models import Count, OuterRef, Subquery
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import override
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from orders.models import Order
from orders.services import ACTIVE

from .forms import ProductForm
from .models import Product
from .pricing import update_product
from .views_catalog import OFF_SHELF, ON_SALE

EDITABLE_STATUSES = (ON_SALE, OFF_SHELF)


def _seller_products(request):
    return Product.objects.filter(seller=request.user)


def _product_form(request, product=None):
    original_price = product.price if product is not None else None
    with override("zh-hans"):
        is_post = request.method == "POST"
        form = ProductForm(
            request.POST if is_post else None,
            request.FILES if is_post else None,
            instance=product,
        )
        if is_post and form.is_valid():
            proposal = form.save(commit=False)
            if product is not None and proposal.price != original_price and (
                product.status != ON_SALE or product.orders.filter(status__in=("PENDING", "CONFIRMED")).exists()
            ):
                form.add_error("price", "仅无有效预约的在售商品可以改价。")
                return render(request, "market/manage/form.html", {"form": form, "editing": True}, status=409)
            if product is None:
                proposal.seller = request.user
                proposal.status = ON_SALE
                proposal.save()
                messages.success(request, "商品已发布。")
                return redirect("catalog:product_detail", pk=proposal.pk)

            # A conditional UPDATE keeps a concurrent reservation from being overwritten.
            image = proposal.image
            new_image = "image" in request.FILES
            if new_image:
                image.save(image.name, image.file, save=False)
            try:
                update_product(product.pk, request.user, dict(
                    title=proposal.title, price=proposal.price, category=proposal.category,
                    campus=proposal.campus, description=proposal.description, image=image.name or ""), product.updated_at)
                updated = True
            except ValueError:
                updated = False
            except OperationalError as exc:
                if new_image:
                    image.delete(save=False)
                if 'locked' not in str(exc).lower() and 'busy' not in str(exc).lower():
                    raise
                form.add_error(None, '数据库正忙，本次未保存，请保留输入后重试。')
                return render(request, 'market/manage/form.html', {'form': form, 'editing': True}, status=409)
            except Exception:
                if new_image:
                    image.delete(save=False)
                raise
            if updated:
                messages.success(request, "商品修改已保存。")
                return redirect("catalog:product_mine")
            if new_image:
                image.delete(save=False)
            form.add_error(None, "商品已发生变化。请返回我的商品并重新打开编辑页。")
            status = 409
        else:
            status = 200

        return render(request, "market/manage/form.html", {
            "form": form, "editing": product is not None,
        }, status=status)


@login_required
@require_http_methods(["GET", "POST"])
def product_create(request):
    return _product_form(request)


@login_required
@require_safe
def product_mine(request):
    products = _seller_products(request).select_related("seller__account_profile").order_by("-created_at", "-id")
    states = {"active": ("ON_SALE", "RESERVED"), "off": ("OFF_SHELF",), "sold": ("SOLD",)}
    state = request.GET.get("state", "")
    if state in states:
        products = products.filter(status__in=states[state])
    page = Paginator(products, 12).get_page(request.GET.get("page"))
    return render(request, "market/manage/mine.html", {"page_obj": page, "state": state})


@login_required
@require_safe
def product_selling(request):
    products = _seller_products(request).filter(status__in=(ON_SALE, "RESERVED"))
    counts = dict(products.order_by().values("status").annotate(total=Count("pk")).values_list("status", "total"))
    states = {"on-sale": ON_SALE, "reserved": "RESERVED"}
    state = request.GET.get("state", "")
    if state in states:
        products = products.filter(status=states[state])
    else:
        state = ""
    active_orders = Order.objects.filter(product_id=OuterRef("pk"), status__in=ACTIVE).order_by("-pk")
    products = products.annotate(active_order_id=Subquery(active_orders.values("pk")[:1])).order_by("-updated_at", "-pk")
    page = Paginator(products, 12).get_page(request.GET.get("page"))
    return render(request, "market/manage/selling.html", {
        "page_obj": page, "state": state,
        "on_sale_count": counts.get(ON_SALE, 0), "reserved_count": counts.get("RESERVED", 0),
    })


@login_required
@require_http_methods(["GET", "POST"])
def product_edit(request, pk):
    product = get_object_or_404(_seller_products(request), pk=pk)
    if product.status not in EDITABLE_STATUSES:
        return _state_conflict(request)
    return _product_form(request, product)


def _state_conflict(request):
    return render(request, "market/manage/conflict.html", status=409)


def _change_status(request, pk, previous, target, success, destination="catalog:product_mine"):
    products = _seller_products(request)
    get_object_or_404(products.only("pk"), pk=pk)
    if not products.filter(pk=pk, status=previous).update(status=target, updated_at=timezone.now()):
        return _state_conflict(request)
    messages.success(request, success)
    return redirect(destination)


@login_required
@require_POST
def product_off_shelf(request, pk):
    destination = "catalog:product_selling" if request.POST.get("return_to") == "selling" else "catalog:product_mine"
    return _change_status(request, pk, ON_SALE, OFF_SHELF, "商品已下架。", destination)


@login_required
@require_POST
def product_relist(request, pk):
    return _change_status(request, pk, OFF_SHELF, ON_SALE, "商品已重新上架。")


@login_required
@require_POST
def sold_visibility(request, pk):
    visible = request.POST.get("visible")
    if visible not in {"0", "1"}:
        return HttpResponse("无效的公开设置", status=400)
    if not _seller_products(request).filter(pk=pk, status="SOLD").update(show_sold_publicly=visible == "1"):
        raise Http404
    return redirect(reverse("orders:list", query={"tab": "sold"}))
