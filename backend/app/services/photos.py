"""Перевірка та збереження фото екскурсій."""

import io
import uuid

from PIL import Image, ImageOps

from app import config

MAX_PHOTOS = 5
MAX_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 40_000_000  # захист від "бомби": малий файл, величезна картинка
# формат за вмістом -> (розширення, Content-Type)
TYPES = {
    "JPEG": (".jpg", "image/jpeg"),
    "PNG": (".png", "image/png"),
    "WEBP": (".webp", "image/webp"),
}
MEDIA_TYPES = dict(TYPES.values())


class BadImage(Exception):
    pass


def clean(data: bytes) -> tuple[bytes, str]:
    """(вміст без метаданих, розширення). Тип визначається лише за вмістом.

    Картинка декодується й записується наново: так відсіюються файли, що тільки
    прикидаються фото, а з фото зникають EXIF (зокрема GPS) і все дописане.
    """
    try:
        # MPO: JPEG із кількома кадрами, такі створюють деякі телефони
        with Image.open(io.BytesIO(data), formats=("JPEG", "PNG", "WEBP")) as source:
            kind = "JPEG" if source.format == "MPO" else source.format
            if source.width * source.height > MAX_PIXELS:
                raise BadImage("Занадто великі розміри зображення")
            image = ImageOps.exif_transpose(source)  # зберегти поворот із телефона
            if kind == "JPEG":
                image = image.convert("RGB")
            image.info = {
                k: v for k, v in image.info.items() if k == "transparency"
            }
            out = io.BytesIO()
            image.save(out, kind, quality=90)
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as error:
        raise BadImage("Файл має бути зображенням JPG, PNG або WebP") from error
    return out.getvalue(), TYPES[kind][0]


def store(content: bytes, extension: str) -> str:
    """Записує файл під випадковим іменем і повертає це ім'я."""
    config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    filename = uuid.uuid4().hex + extension
    (config.UPLOAD_DIR / filename).write_bytes(content)
    return filename


def remove(*filenames: str) -> None:
    for filename in filenames:
        (config.UPLOAD_DIR / filename).unlink(missing_ok=True)
