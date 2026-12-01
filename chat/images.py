"""Private chat raster validation, normalization and storage, outside public media."""
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.storage import FileSystemStorage
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 20_000_000
MAX_DIMENSION = 8192
MAX_ENCODED_BYTES = 300 * 1024


class PrivateChatStorage(FileSystemStorage):
    @property
    def base_location(self):
        return str(getattr(settings, 'CHAT_IMAGE_ROOT', Path(settings.BASE_DIR)/'handoff_local/private_chat_images'))

    @property
    def location(self):
        return os.path.abspath(self.base_location)

    def url(self, name):
        raise ValueError('Private chat files must use the participant-authorized message image endpoint.')


@dataclass(frozen=True)
class PreparedImage:
    full: bytes
    thumbnail: bytes
    digest: str


def encode(image, side, budget):
    image = image.copy()
    image.thumbnail((side, side))
    while True:
        for quality in (80, 70, 60, 50, 40):
            output = BytesIO()
            image.save(output, format='JPEG', quality=quality, optimize=True)
            if output.tell() <= budget:
                return output.getvalue()
        image.thumbnail((max(1, int(image.width*.8)), max(1, int(image.height*.8))))


def prepare_image(upload):
    if upload.size > MAX_UPLOAD_BYTES:
        raise ValidationError('图片不能超过5MB。')
    suffix = Path(upload.name).suffix.lower()
    extensions = {'JPEG': {'.jpg', '.jpeg'}, 'PNG': {'.png'}, 'WEBP': {'.webp'}}
    try:
        upload.seek(0)
        raw = upload.read(MAX_UPLOAD_BYTES+1)
        if len(raw) > MAX_UPLOAD_BYTES:
            raise ValidationError('图片不能超过5MB。')
        with Image.open(BytesIO(raw)) as source:
            if source.format not in extensions or suffix not in extensions[source.format]:
                raise ValidationError('仅支持内容和扩展名一致的JPEG、PNG、WebP图片。')
            if source.width*source.height > MAX_PIXELS or max(source.size) > MAX_DIMENSION:
                raise ValidationError('图片最多2000万像素，任一边不能超过8192像素。')
            source.verify()
        with Image.open(BytesIO(raw)) as source:
            # Honor orientation, then rebuild pixels; EXIF/GPS/text metadata are discarded.
            oriented = ImageOps.exif_transpose(source)
            image = Image.new('RGB', oriented.size, 'white')
            if 'A' in oriented.getbands():
                image.paste(oriented.convert('RGB'), mask=oriented.getchannel('A'))
            else:
                image.paste(oriented.convert('RGB'))
            full = encode(image, 1600, MAX_ENCODED_BYTES)
            thumb = encode(image, 480, 90*1024)
        return PreparedImage(full, thumb, sha256(full).hexdigest())
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise ValidationError('图片损坏或无法安全读取，请重新选择。') from exc
    finally:
        upload.seek(0)
