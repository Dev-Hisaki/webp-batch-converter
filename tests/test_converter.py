from __future__ import annotations

from pathlib import Path
from zipfile import ZipFile

from PySide6.QtWidgets import QApplication
from PIL import Image

from app.services.converter import ConversionError, convert_archive, natural_sort_key
from app.window import MainWindow
from app.workers import ConversionWorker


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


def test_delete_originals_only_after_success(tmp_path: Path) -> None:
    successful_archive = create_zip(tmp_path, ["page1.png"])
    failed_archive = tmp_path / "empty.zip"
    with ZipFile(failed_archive, "w"):
        pass

    worker = ConversionWorker(
        [successful_archive, failed_archive],
        tmp_path / "output",
        "JPG",
        False,
        delete_originals=True,
    )
    results = []
    worker.signals.finished.connect(lambda completed: results.extend(completed))
    worker.run()

    assert [result.status for result in results] == ["Success", "Failed"]
    assert not successful_archive.exists()
    assert failed_archive.exists()


def test_file_names_do_not_expand_window_and_pdf_option_follows(
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.show()
    app.processEvents()
    initial_width = window.width()

    paths = []
    for index in range(100):
        path = tmp_path / f"archive_{index:03d}_with_a_very_long_filename.zip"
        path.touch()
        paths.append(path)

    window.add_files(paths)
    app.processEvents()

    assert window.width() == initial_width
    assert window.status_label.text().endswith("\u2026")
    assert window.status_label.toolTip() == ", ".join(path.name for path in paths)
    assert (
        window.status_label.fontMetrics().horizontalAdvance(window.status_label.text())
        <= window.status_label.contentsRect().width()
    )
    assert window.pdf_checkbox.geometry().top() >= window.status_label.geometry().bottom()
    assert window.delete_originals_checkbox.geometry().left() > window.pdf_checkbox.geometry().right()
    window.close()


def test_clear_button_removes_all_selected_files(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.show()
    app.processEvents()
    archive = create_zip(tmp_path, ["page1.png"])

    window.add_files([archive])
    assert window.selected_files == [archive]
    assert window.convert_button.isEnabled()
    assert window.clear_files_button.isEnabled()

    window.clear_files_button.click()

    assert window.selected_files == []
    assert window.drop_label.text() == "Drag ZIP files here"
    assert window.status_label.text() == "No ZIP files selected."
    assert not window.convert_button.isEnabled()
    assert not window.clear_files_button.isEnabled()
    assert archive.exists()
    window.close()
