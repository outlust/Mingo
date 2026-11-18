"""The text in a picture (a photo of a receipt, a scanned bill), read by the OCR built into Windows 10 and 11:
offline, nothing to download, in the languages of Windows (Italian on an Italian PC). Through pywinrt.
Without it (another system, an old Windows) a picture simply has no text.
"""
import logging
import threading
from pathlib import Path

from mingo.core.config import IS_WINDOWS

log = logging.getLogger(__name__)

IMAGES = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".gif"}
MAX_BYTES = 25 * 1024 * 1024
TIMEOUT = 15.0


async def _read(path: Path) -> str:
    from winrt.windows.globalization import Language
    from winrt.windows.graphics.imaging import BitmapDecoder
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage import FileAccessMode, StorageFile

    file = await StorageFile.get_file_from_path_async(str(path.resolve()))
    stream = await file.open_async(FileAccessMode.READ)
    decoder = await BitmapDecoder.create_async(stream)
    if max(decoder.pixel_width, decoder.pixel_height) > OcrEngine.max_image_dimension:
        return ""  # a huge scan: Windows refuses it
    bitmap = await decoder.get_software_bitmap_async()
    engine = None
    if OcrEngine.is_language_supported(Language("it")):
        engine = OcrEngine.try_create_from_language(Language("it"))
    engine = engine or OcrEngine.try_create_from_user_profile_languages()
    if engine is None:
        return ""
    result = await engine.recognize_async(bitmap)
    return result.text or ""


def read_image(path: Path) -> str:
    """The words in the picture, "" when there are none or the OCR is not available."""
    if not IS_WINDOWS or path.suffix.lower() not in IMAGES:
        return ""
    try:
        if path.stat().st_size > MAX_BYTES:
            return ""
    except OSError:
        return ""
    out = []

    def run():
        import asyncio  # here, not at the top: it costs time at every start and OCR is rare
        try:
            out.append(asyncio.run(_read(path)))
        except Exception as exc:
            log.info("no OCR for %s: %s", path.name, exc)

    t = threading.Thread(target=run, name="ocr", daemon=True)  # its own event loop and COM apartment
    t.start()
    t.join(TIMEOUT)
    return out[0] if out else ""
