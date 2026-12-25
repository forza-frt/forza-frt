"""Локальный OCR (Tesseract): бесплатно, изображения не отправляются сторонним сервисам."""
import asyncio
import os
import re
from io import BytesIO

import pytesseract
from PIL import Image, ImageFilter, ImageOps, ImageStat

from app.config import get_settings
from app.errors import DomainError

Image.MAX_IMAGE_PIXELS = 50_000_000
os.environ.setdefault("OMP_THREAD_LIMIT", "1")  # потоки Tesseract мешают друг другу на малом числе ядер
_slot = asyncio.Semaphore(1)  # на недорогом VPS — не более одного распознавания одновременно


def _prepare(content: bytes) -> Image.Image:
    try:
        image = Image.open(BytesIO(content), formats=("JPEG", "PNG", "WEBP", "BMP", "TIFF"))
        if image.width * image.height > Image.MAX_IMAGE_PIXELS:
            raise DomainError("Слишком большое изображение.")
        image = ImageOps.grayscale(ImageOps.exif_transpose(image).convert("RGB"))
    except DomainError:
        raise
    except Exception as error:
        raise DomainError("Не удалось открыть изображение. Подойдут JPG, PNG или WEBP.") from error
    if ImageStat.Stat(image).mean[0] < 110:  # тёмная тема приложения
        image = ImageOps.invert(image)
    if image.width < 1800:
        ratio = min(1800 / image.width, 3)
        image = image.resize((int(image.width * ratio), int(image.height * ratio)), Image.Resampling.LANCZOS)
    elif image.width > 3500:
        image.thumbnail((3500, 7000))
    return ImageOps.autocontrast(image, cutoff=1).filter(ImageFilter.SHARPEN)


def _read(content: bytes) -> str:
    settings = get_settings()
    if settings.tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd
    image = _prepare(content)
    best = ""
    try:
        for mode in (6, 4):
            text = pytesseract.image_to_string(
                image, lang=settings.ocr_languages, config=f"--psm {mode} -c preserve_interword_spaces=1",
                timeout=60)
            if _score(text) > _score(best):
                best = text
            if _score(best) >= 5:
                break
    except pytesseract.TesseractNotFoundError as error:
        raise DomainError("OCR не установлен на сервере (нужен tesseract).") from error
    except RuntimeError as error:  # таймаут
        raise DomainError("Распознавание заняло слишком много времени. Обрежьте фото до таблицы.") from error
    return best.strip()


def _score(text: str) -> int:
    """Число строк, похожих на «название + число»."""
    return sum(1 for line in text.splitlines()
               if re.search(r"[a-zа-я]{3}", line, re.IGNORECASE) and re.search(r"\d", line))


async def recognize(content: bytes) -> str:
    async with _slot:
        return await asyncio.to_thread(_read, content)
