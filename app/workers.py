from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, Signal

from app.models import ConversionItemResult
from app.services.converter import ConversionError, convert_archive


class WorkerSignals(QObject):
    started = Signal(str)
    progress = Signal(str, int)
    finished = Signal(object)
    error = Signal(str)


class ConversionWorker(QRunnable):
    def __init__(
        self,
        archive_paths: list[Path],
        output_directory: Path,
        target_format: str,
        export_pdf: bool,
        delete_originals: bool = False,
    ) -> None:
        super().__init__()
        self.archive_paths = archive_paths
        self.output_directory = output_directory
        self.target_format = target_format
        self.export_pdf = export_pdf
        self.delete_originals = delete_originals
        self.signals = WorkerSignals()
        self.cancel_event = threading.Event()

    def cancel(self) -> None:
        self.cancel_event.set()

    def run(self) -> None:
        results: list[ConversionItemResult] = []
        total = len(self.archive_paths)

        for index, archive_path in enumerate(self.archive_paths, start=1):
            if self.cancel_event.is_set():
                break

            self.signals.started.emit(archive_path.name)
            try:
                output_path = convert_archive(
                    archive_path,
                    self.output_directory,
                    self.target_format,
                    self.export_pdf,
                    self.cancel_event.is_set,
                )
                message = ""
                if self.delete_originals:
                    try:
                        archive_path.unlink()
                    except OSError as error:
                        message = (
                            "Conversion succeeded, but the original file "
                            f"could not be deleted: {error}"
                        )
                results.append(
                    ConversionItemResult(
                        original_name=archive_path.name,
                        status="Success",
                        output_path=output_path,
                        message=message,
                    )
                )
            except (ConversionError, OSError) as error:
                results.append(
                    ConversionItemResult(
                        original_name=archive_path.name,
                        status="Failed",
                        message=str(error),
                    )
                )

            percent = int(index * 100 / total)
            self.signals.progress.emit(archive_path.name, percent)

        self.signals.finished.emit(results)
