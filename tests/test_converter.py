from __future__ import annotations

from pathlib import Path
from zipfile import ZipFile

from PIL import Image

from app.services.converter import ConversionError, convert_archive, natural_sort_key


def create_zip(tmp_path: Path, names: list[str]) -> Path:
    archive_path = tmp_path / "images.zip"
    with ZipFile(archive_path, "w") as archive:
        for name in names:
            source = tmp_path / name
            source.parent.mkdir(parents=True, exist_ok=True)
            if name.endswith(".png"):
                Image.new("RGBA", (12, 8), (30, 60, 90, 255)).save(source)
            else:
                Image.new("RGB", (12, 8), (30, 60, 90)).save(source)
            archive.write(source, name)
    return archive_path


def test_natural_sorting() -> None:
    paths = [Path("page10.jpg"), Path("page2.jpg"), Path("page1.jpg")]
    assert sorted(paths, key=natural_sort_key) == [
        Path("page1.jpg"),
        Path("page2.jpg"),
        Path("page10.jpg"),
    ]


def test_convert_to_jpg(tmp_path: Path) -> None:
    archive = create_zip(tmp_path, ["page1.png"])
    output = convert_archive(archive, tmp_path / "output", "JPG", False)
    assert output.suffix == ".zip"
    assert output.exists()


def test_convert_to_pdf(tmp_path: Path) -> None:
    archive = create_zip(tmp_path, ["page2.png", "page10.png", "page1.png"])
    output = convert_archive(archive, tmp_path / "output", "PNG", True)
    assert output.suffix == ".pdf"
    assert output.exists()


def test_empty_archive_fails(tmp_path: Path) -> None:
    archive = tmp_path / "empty.zip"
    with ZipFile(archive, "w"):
        pass

    try:
        convert_archive(archive, tmp_path / "output", "JPG", False)
    except ConversionError:
        return
    raise AssertionError("Empty archive should fail")
