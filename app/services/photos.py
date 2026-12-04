"""Validated, orientation-safe storage for report photos."""

from dataclasses import dataclass
from pathlib import Path
import shutil
import uuid

from PIL import Image, ImageOps, UnidentifiedImageError
from werkzeug.utils import secure_filename


PHOTO_TYPES = {
    ".jpg": {"JPEG"},
    ".jpeg": {"JPEG"},
    ".png": {"PNG"},
    ".webp": {"WEBP"},
    ".heic": {"HEIC", "HEIF"},
    ".heif": {"HEIC", "HEIF"},
}
PHOTO_MIME_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".heic": "image/heic",
    ".heif": "image/heif",
}
MAX_PHOTO_PIXELS = 20_000_000


@dataclass(frozen=True)
class PhotoAsset:
    original_path: str
    display_path: str
    width: int
    height: int
    mime_type: str
    source_path: str | None = None


def _register_heif_opener():
    try:
        from pillow_heif import register_heif_opener
    except ImportError:
        return False
    register_heif_opener()
    return True


def _safe_filename(photo_path):
    return Path(str(photo_path).replace("\\", "/")).name


def find_photo(photo_path, upload_folder, legacy_folder=None):
    """Find a photo by its stored basename without allowing path traversal."""
    if not photo_path:
        return None
    filename = _safe_filename(photo_path)
    if not filename:
        return None
    directories = [Path(upload_folder)]
    if legacy_folder:
        directories.append(Path(legacy_folder))
    seen = set()
    for directory in directories:
        directory = directory.resolve()
        if directory in seen:
            continue
        seen.add(directory)
        candidate = directory / filename
        if candidate.is_file():
            return directory, filename
    return None


def display_filename(original_path):
    if not original_path:
        return None
    return f"{_safe_filename(original_path)}.display.png"


def delete_photo(asset, upload_folder):
    """Remove only files created by a failed new upload."""
    if not asset:
        return
    folder = Path(upload_folder).resolve()
    for filename in (asset.original_path, asset.display_path, asset.source_path):
        if not filename:
            continue
        candidate = folder / _safe_filename(filename)
        if candidate.is_file():
            candidate.unlink()


def _validate_image(path, extension):
    if extension in {".heic", ".heif"} and not _register_heif_opener():
        raise RuntimeError("HEIC/HEIF kërkon paketën pillow-heif.")
    with Image.open(path) as image:
        if image.format not in PHOTO_TYPES[extension]:
            raise ValueError("Përmbajtja e fotos nuk përputhet me formatin e deklaruar.")
        image.verify()
    with Image.open(path) as image:
        image.load()
        if image.width < 1 or image.height < 1 or image.width * image.height > MAX_PHOTO_PIXELS:
            raise ValueError("Fotoja ka përmasa të palejuara.")
        return image.copy()


def save_photo(uploaded, upload_folder, max_bytes):
    """Save the exact upload and create a lossless, auto-oriented display copy."""
    if not uploaded or not uploaded.filename:
        return None, None
    name = secure_filename(uploaded.filename)
    extension = Path(name).suffix.lower()
    if extension not in PHOTO_TYPES:
        return None, "Fotoja duhet të jetë JPG, PNG, WEBP, HEIC ose HEIF."
    uploaded.stream.seek(0, 2)
    size = uploaded.stream.tell()
    uploaded.stream.seek(0)
    if size > max_bytes:
        return None, f"Fotoja duhet të jetë më e vogël se {max_bytes // (1024 * 1024)} MB."

    upload_folder = Path(upload_folder)
    upload_folder.mkdir(parents=True, exist_ok=True)
    source_name = f"{uuid.uuid4().hex}{extension}"
    source_path = upload_folder / source_name
    browser_name = source_name
    browser_path = source_path
    converted_heic = extension in {".heic", ".heif"}
    if converted_heic:
        browser_name = f"{Path(source_name).stem}.jpg"
        browser_path = upload_folder / browser_name
    display_name = display_filename(browser_name)
    display_path = upload_folder / display_name
    try:
        uploaded.stream.seek(0)
        with source_path.open("wb") as destination:
            shutil.copyfileobj(uploaded.stream, destination)
        image = _validate_image(source_path, extension)
        oriented = ImageOps.exif_transpose(image)
        if converted_heic:
            # Browsers cannot reliably render HEIC/HEIF. Keep the exact upload
            # as source_path, and expose a full-size, auto-oriented JPEG.
            oriented.save(browser_path, format="JPEG", quality=100, subsampling=0, optimize=True)
        oriented.save(display_path, format="PNG", optimize=True)
        asset = PhotoAsset(
            original_path=browser_name,
            display_path=display_name,
            width=oriented.width,
            height=oriented.height,
            mime_type="image/jpeg" if converted_heic else PHOTO_MIME_TYPES[extension],
            source_path=source_name if converted_heic else None,
        )
        return asset, None
    except (Image.DecompressionBombError, UnidentifiedImageError, OSError, RuntimeError, ValueError):
        for path in (source_path, browser_path, display_path):
            if path.exists():
                path.unlink()
        if extension in {".heic", ".heif"}:
            return None, "HEIC/HEIF nuk mund të përpunohet në këtë server."
        return None, "Fotoja nuk është një imazh i vlefshëm."


def create_display_copy(original_path, display_path):
    """Create or refresh a display copy for a previously stored original."""
    extension = Path(original_path).suffix.lower()
    if extension not in PHOTO_TYPES:
        raise ValueError("Lloji i fotos nuk mbështetet.")
    image = _validate_image(original_path, extension)
    oriented = ImageOps.exif_transpose(image)
    oriented.save(display_path, format="PNG", optimize=True)
    return oriented.width, oriented.height


def convert_heic_to_jpeg(source_path, target_path):
    """Convert a legacy HEIC/HEIF source to a browser-compatible JPEG."""
    extension = Path(source_path).suffix.lower()
    if extension not in {".heic", ".heif"}:
        raise ValueError("Skedari nuk është HEIC/HEIF.")
    image = _validate_image(source_path, extension)
    oriented = ImageOps.exif_transpose(image)
    oriented.save(target_path, format="JPEG", quality=100, subsampling=0, optimize=True)
    return oriented.width, oriented.height
