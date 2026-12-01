from decimal import Decimal
from pathlib import Path

from django import forms

from .models import Product

MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000
IMAGE_EXTENSIONS = {
    "JPEG": {".jpg", ".jpeg"},
    "PNG": {".png"},
    "WEBP": {".webp"},
}


class ProductImageInput(forms.ClearableFileInput):
    template_name = "market/manage/_image_widget.html"


class ProductImageField(forms.ImageField):
    def to_python(self, data):
        if data and data.size > MAX_IMAGE_BYTES:
            raise forms.ValidationError("图片大小不能超过 5 MB。")
        image = super().to_python(data)
        if image is not None:
            suffix = Path(image.name).suffix.lower()
            if suffix not in IMAGE_EXTENSIONS.get(image.image.format, set()):
                raise forms.ValidationError("请上传扩展名与格式一致的 JPEG、PNG 或 WebP 图片。")
            width, height = image.image.size
            if width * height > MAX_IMAGE_PIXELS:
                raise forms.ValidationError("图片像素总数不能超过 2000 万。")
        return image


class ProductForm(forms.ModelForm):
    price = forms.DecimalField(
        label="商品价格（元）", min_value=Decimal("0.01"),
        max_digits=10, decimal_places=2,
    )
    image = ProductImageField(
        label="商品图片", required=False,
        help_text="支持 JPEG、PNG 或 WebP，单张最多 5 MB。",
        widget=ProductImageInput(attrs={
            "accept": ".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp",
            "data-image-input": "",
            "data-max-bytes": MAX_IMAGE_BYTES,
            "data-max-pixels": MAX_IMAGE_PIXELS,
        }),
    )

    class Meta:
        model = Product
        fields = ("title", "price", "category", "campus", "description", "image")
        widgets = {
            "campus": forms.TextInput(attrs={"placeholder": "例如：东校区"}),
            "description": forms.Textarea(attrs={"rows": 5}),
        }
