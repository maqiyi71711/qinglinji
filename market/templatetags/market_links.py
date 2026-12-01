from django import template
from django.urls import NoReverseMatch, Resolver404, resolve, reverse

register = template.Library()


@register.simple_tag
def order_url(action, product_id=None):
    if action == "create":
        name = "orders:create"
        args = [product_id]
        path = f"/orders/create/{product_id}/"
    else:
        name = "orders:list"
        args = []
        path = "/orders/"
    try:
        return reverse(name, args=args)
    except NoReverseMatch:
        try:
            resolve(path)
        except Resolver404:
            return ""
        return path
