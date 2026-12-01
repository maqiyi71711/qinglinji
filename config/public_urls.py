from django.urls import path
from .urls import urlpatterns as normal_patterns
from .public_views import product_image

# Strip admin and DEBUG media routes; no management interface is public.
urlpatterns = [pattern for pattern in normal_patterns
               if str(pattern.pattern) not in ("admin/",) and not str(pattern.pattern).startswith("^media/")]
urlpatterns += [path("media/<path:name>", product_image, name="public-product-image")]
