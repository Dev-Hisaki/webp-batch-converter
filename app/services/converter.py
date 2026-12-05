from __future__ import annotations

import re
import shutil
import stat
import tempfile
from pathlib import Path
from typing import Callable
from zipfile import ZipFile, ZIP_DEFLATED

from PIL import Image


SUPPORTED_EXTENSIONS = {".webp", ".jpg", ".jpeg", ".png"}


class ConversionError(Exception):
    pass


def natural_sort_key(path: Path) -> list[tuple[int, str | int]]:
    return [
        (1, int(part)) if part.isdigit() else (0, part.lower())
        for part in re.split(r"(\d+)", path.name)
    ]


def _safe_output_path(directory: Path, filename: str) -> Path:
    candidate = directory / filename
    if not candidate.exists():
        return candidate

    suffix = candidate.suffix
    stem = candidate.stem
    index = 2
    while True:
        candidate = directory / f"{stem}_{index}{suffix}"
        if not candidate.exists():
            return candidate
        index += 1


def validate_zip_member(member_name: str) -> None:
    normalized = member_name.replace("\\", "/")
    path = Path(normalized)
    if (
        normalized.startswith("/")
        or re.match(r"^[A-Za-z]:", normalized)
        or ".." in path.parts
    ):
        raise ConversionError(f"Unsafe ZIP member: {member_name}")


def extract_archive(archive_path: Path, destination: Path) -> list[Path]:
    destination.mkdir(parents=True, exist_ok=True)
    extracted: list[Path] = []

    with ZipFile(archive_path, "r") as archive:
        for member in archive.infolist():
            validate_zip_member(member.filename)
            if member.is_dir():
                target = destination / member.filename.replace("\\", "/")
                target.mkdir(parents=True, exist_ok=True)
                continue

            mode = member.external_attr >> 16
            if stat.S_ISLNK(mode):
                raise ConversionError(f"Symbolic links are not allowed: {member.filename}")

            target = destination / member.filename.replace("\\", "/")
            if member.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue

            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member) as source, target.open("wb") as output:
                shutil.copyfileobj(source, output)
            extracted.append(target)

    return extracted


def convert_archive(
    archive_path: Path,
    output_directory: Path,
    target_format: str,
    export_pdf: bool,
    cancel_requested: Callable[[], bool] = lambda: False,
) -> Path:
    target_format = target_format.upper()
    if target_format not in {"JPG", "PNG"}:
        raise ConversionError("Target format must be JPG or PNG.")
    if not archive_path.is_file():
        raise ConversionError("ZIP file does not exist.")

    output_directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="convert_") as temporary_name:
        temporary_directory = Path(temporary_name)
        extracted_directory = temporary_directory / "extracted"
        extract_archive(archive_path, extracted_directory)

        images = sorted(
            (
                path
                for path in extracted_directory.rglob("*")
                if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS
            ),
            key=natural_sort_key,
        )
        if not images:
            raise ConversionError("No supported images were found in the ZIP archive.")

        converted_directory = temporary_directory / "converted"
        converted_directory.mkdir()
        converted_paths: list[Path] = []
        pdf_images: list[Image.Image] = []

        for image_path in images:
            if cancel_requested():
                raise ConversionError("Conversion cancelled.")

            try:
                with Image.open(image_path) as source:
                    source.load()
                    if target_format == "JPG":
                        converted = source.convert("RGB")
                        extension = ".jpg"
                        save_format = "JPEG"
                    else:
                        converted = source.convert("RGBA")
                        extension = ".png"
                        save_format = "PNG"

                    output_path = converted_directory / f"{image_path.stem}_converted{extension}"
                    converted.save(output_path, save_format)
                    converted_paths.append(output_path)
                    if export_pdf:
                        pdf_images.append(converted.convert("RGB").copy())
            except Exception as error:
                raise ConversionError(f"Could not convert {image_path.name}: {error}") from error

        if export_pdf and pdf_images:
            pdf_name = f"{archive_path.stem}_merged.pdf"
            pdf_path = _safe_output_path(output_directory, pdf_name)
            first = pdf_images[0]
            first.save(
                pdf_path,
                save_all=True,
                append_images=pdf_images[1:],
                resolution=100,
            )
            return pdf_path

        zip_name = f"result_{archive_path.stem}.zip"
        zip_path = _safe_output_path(output_directory, zip_name)
        with ZipFile(zip_path, "w", ZIP_DEFLATED) as archive:
            for converted_path in converted_paths:
                archive.write(converted_path, converted_path.name)
        return zip_path
