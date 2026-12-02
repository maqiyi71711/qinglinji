from io import BytesIO
import hashlib
from pathlib import Path
from django.conf import settings
from django.db.models import Q
from django.http import Http404, HttpResponse, HttpResponseNotModified
from django.views.decorators.http import require_safe
from PIL import Image, UnidentifiedImageError
from market.models import Product
from accounts.models import Profile


@require_safe
def product_image(request, name, product_prefix=False):
    if product_prefix:
        name = f"products/{name}"
    # Only a currently referenced product image, with the same off-shelf visibility.
    visible = Q(status__in=("ON_SALE", "RESERVED")) | Q(status="SOLD", show_sold_publicly=True)
    if request.user.is_authenticated:
        visible |= Q(seller=request.user) | Q(status="SOLD", orders__status="COMPLETED", orders__buyer=request.user)
    if not (
        Product.objects.filter(visible, image=name).exists()
        or Profile.objects.filter(avatar=name, user__is_active=True).exists()
    ):
        raise Http404
    root = Path(settings.MEDIA_ROOT).resolve()
    path = (root / name).resolve()
    if root not in path.parents or path.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
        raise Http404
    try:
        stat = path.stat()
        if stat.st_size > 5 * 1024 * 1024:
            raise Http404
        width = 480 if request.GET.get("w") == "480" else 1280
        etag = '"' + hashlib.sha256(f"{name}:{stat.st_mtime_ns}:{stat.st_size}:{width}:v1".encode()).hexdigest() + '"'
        if request.headers.get("If-None-Match") == etag:
            response = HttpResponseNotModified()
            response["ETag"] = etag
            response["Cache-Control"] = "private, no-cache, max-age=0, must-revalidate"
            return response
        with Image.open(path) as source:
            if source.format not in ("JPEG", "PNG", "WEBP") or source.width * source.height > 20_000_000:
                raise Http404
            # Re-encode raster content, so uploaded metadata/polyglot tails cannot execute.
            output = BytesIO()
            image = source.convert("RGB")
            image.thumbnail((width, width))
            image.save(output, format="JPEG", quality=78, optimize=True)
    except (OSError, UnidentifiedImageError, Image.DecompressionBombError):
        raise Http404
    response = HttpResponse(output.getvalue(), content_type="image/jpeg")
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "default-src 'none'; sandbox"
    response["Cache-Control"] = "private, no-cache, max-age=0, must-revalidate"
    response["ETag"] = etag
    return response
