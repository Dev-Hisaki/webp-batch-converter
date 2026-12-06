from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QSettings, QThreadPool, Qt
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import (
    QApplication,
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFrame,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.models import ConversionItemResult
from app.workers import ConversionWorker


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("WEBP Zip to Image Converter")
        self.resize(880, 620)
        self.setAcceptDrops(True)

        self.selected_files: list[Path] = []
        self.results: list[ConversionItemResult] = []
        self.thread_pool = QThreadPool.globalInstance()
        self.active_worker: ConversionWorker | None = None
        self.settings = QSettings(
            "WebP Batch Converter",
            "WebP Batch Converter",
        )

        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)

        title = QLabel("WEBP Zip to Image Converter")
        title.setStyleSheet("font-size: 22px; font-weight: 700;")
        subtitle = QLabel("Select ZIP archives, choose an output format, and convert locally.")
        subtitle.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(subtitle)

        drop_frame = QFrame()
        drop_frame.setFrameShape(QFrame.Shape.StyledPanel)
        drop_layout = QVBoxLayout(drop_frame)
        self.drop_label = QLabel("Drag ZIP files here")
        self.drop_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.drop_label.setStyleSheet("padding: 24px;")
        drop_layout.addWidget(self.drop_label)

        browse_layout = QHBoxLayout()
        browse_layout.addStretch()
        browse_button = QPushButton("Browse ZIP Files")
        browse_button.clicked.connect(self.browse_files)
        browse_layout.addWidget(browse_button)
        browse_layout.addStretch()
        drop_layout.addLayout(browse_layout)
        layout.addWidget(drop_frame)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Output Format:"))
        self.format_combo = QComboBox()
        self.format_combo.addItems(["JPG", "PNG"])
        controls.addWidget(self.format_combo)
        controls.addSpacing(20)
        self.pdf_checkbox = QCheckBox("Export as PDF")
        controls.addStretch()

        self.convert_button = QPushButton("Convert")
        self.convert_button.setEnabled(False)
        self.convert_button.clicked.connect(self.start_conversion)
        controls.addWidget(self.convert_button)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self.cancel_conversion)
        controls.addWidget(self.cancel_button)
        layout.addLayout(controls)

        output_layout = QHBoxLayout()
        output_layout.addWidget(QLabel("Output Folder:"))
        self.output_folder = QLineEdit()
        self.output_folder.setReadOnly(True)
        saved_folder = self.settings.value("output_folder", "")
        if saved_folder:
            self.output_folder.setText(str(saved_folder))
        output_layout.addWidget(self.output_folder)
        choose_folder_button = QPushButton("Choose...")
        choose_folder_button.clicked.connect(self.choose_output_folder)
        output_layout.addWidget(choose_folder_button)
        layout.addLayout(output_layout)

        self.progress = QProgressBar()
        self.progress.setValue(0)
        self.progress.setVisible(False)
        layout.addWidget(self.progress)

        self.status_label = QLabel()
        self.status_label.setSizePolicy(
            QSizePolicy.Policy.Ignored,
            QSizePolicy.Policy.Preferred,
        )
        self._set_status_text("No ZIP files selected.")
        file_list_layout = QHBoxLayout()
        file_list_layout.addWidget(self.status_label)
        self.clear_files_button = QPushButton("Clear")
        self.clear_files_button.setEnabled(False)
        self.clear_files_button.clicked.connect(self.clear_files)
        file_list_layout.addWidget(self.clear_files_button)
        layout.addLayout(file_list_layout)
        file_options_layout = QHBoxLayout()
        file_options_layout.addWidget(self.pdf_checkbox)
        self.delete_originals_checkbox = QCheckBox(
            "Delete file(s) after completion"
        )
        file_options_layout.addWidget(self.delete_originals_checkbox)
        file_options_layout.addStretch()
        layout.addLayout(file_options_layout)

        self.results_table = QTableWidget(0, 5)
        self.results_table.setHorizontalHeaderLabels(
            ["Original", "Status", "Output", "Message", "Actions"]
        )
        self.results_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.results_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.results_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.results_table)

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update_status_label()

    def _set_status_text(self, text: str) -> None:
        self._status_text = text
        self._update_status_label()

    def _update_status_label(self) -> None:
        width = self.status_label.contentsRect().width()
        metrics = QFontMetrics(self.status_label.font())
        display_text = metrics.elidedText(
            self._status_text,
            Qt.TextElideMode.ElideRight,
            width,
        )
        self.status_label.setText(display_text)
        self.status_label.setToolTip(
            self._status_text if display_text != self._status_text else ""
        )

    def dropEvent(self, event) -> None:
        paths = [
            Path(url.toLocalFile())
            for url in event.mimeData().urls()
            if url.toLocalFile()
        ]
        self.add_files(paths)

    def browse_files(self) -> None:
        start_folder = str(self.selected_files[0].parent) if self.selected_files else ""
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Select ZIP Files",
            start_folder,
            "ZIP Archives (*.zip)",
        )
        self.add_files([Path(file) for file in files])

    def add_files(self, paths: list[Path]) -> None:
        zip_files = [path for path in paths if path.is_file() and path.suffix.lower() == ".zip"]
        if not zip_files:
            QMessageBox.warning(self, "Invalid Selection", "Select valid .zip files.")
            return

        existing = {path.resolve() for path in self.selected_files}
        for path in zip_files:
            if path.resolve() not in existing:
                self.selected_files.append(path)

        if len(self.selected_files) > 100:
            QMessageBox.warning(
                self,
                "Too Many Files",
                "No more than 100 ZIP archives can be selected at once.",
            )
            self.selected_files = self.selected_files[:100]

        self.drop_label.setText(
            f"{len(self.selected_files)} ZIP file(s) selected"
        )
        self._set_status_text(
            ", ".join(path.name for path in self.selected_files)
        )
        self.convert_button.setEnabled(bool(self.selected_files))
        self.clear_files_button.setEnabled(
            bool(self.selected_files) and self.active_worker is None
        )

        if not self.output_folder.text() and self.selected_files:
            common_parent = self.selected_files[0].parent
            self.output_folder.setText(str(common_parent / "converted"))

    def clear_files(self) -> None:
        if self.active_worker:
            return

        self.selected_files.clear()
        self.drop_label.setText("Drag ZIP files here")
        self._set_status_text("No ZIP files selected.")
        self.convert_button.setEnabled(False)
        self.clear_files_button.setEnabled(False)

    def choose_output_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self,
            "Choose Output Folder",
            self.output_folder.text(),
        )
        if folder:
            self.output_folder.setText(folder)
            self.settings.setValue("output_folder", folder)

    def start_conversion(self) -> None:
        if not self.selected_files:
            return

        output_text = self.output_folder.text().strip()
        if not output_text:
            QMessageBox.warning(
                self,
                "Output Folder Required",
                "Choose an output folder before converting.",
            )
            return

        output_directory = Path(output_text)
        try:
            output_directory.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            QMessageBox.critical(
                self,
                "Output Folder Error",
                f"Could not create the output folder: {error}",
            )
            return

        self.results = []
        self.results_table.setRowCount(0)
        self.progress.setVisible(True)
        self.progress.setValue(0)
        self.convert_button.setEnabled(False)
        self.clear_files_button.setEnabled(False)
        self.cancel_button.setEnabled(True)
        self._set_status_text("Starting conversion...")

        worker = ConversionWorker(
            list(self.selected_files),
            output_directory,
            self.format_combo.currentText(),
            self.pdf_checkbox.isChecked(),
            self.delete_originals_checkbox.isChecked(),
        )
        self.active_worker = worker
        worker.signals.started.connect(self.on_worker_started)
        worker.signals.progress.connect(self.on_worker_progress)
        worker.signals.finished.connect(self.on_worker_finished)
        worker.signals.error.connect(
            lambda message: self._set_status_text(message)
        )
        self.thread_pool.start(worker)

    def cancel_conversion(self) -> None:
        if self.active_worker:
            self.active_worker.cancel()
            self.cancel_button.setEnabled(False)
            self._set_status_text("Cancellation requested...")

    def on_worker_started(self, name: str) -> None:
        self._set_status_text(f"Processing {name}...")

    def on_worker_progress(self, name: str, percent: int) -> None:
        self.progress.setValue(percent)
        self._set_status_text(f"Processed {name}")

    def on_worker_finished(self, results: list[ConversionItemResult]) -> None:
        self.results = results
        self.active_worker = None
        self.progress.setVisible(False)
        self.convert_button.setEnabled(bool(self.selected_files))
        self.clear_files_button.setEnabled(bool(self.selected_files))
        self.cancel_button.setEnabled(False)

        successful = sum(result.status == "Success" for result in results)
        self._set_status_text(
            f"Finished: {successful} succeeded, {len(results) - successful} failed"
        )
        self.render_results()

    def render_results(self) -> None:
        self.results_table.setRowCount(len(self.results))
        for row, result in enumerate(self.results):
            self.results_table.setItem(
                row, 0, QTableWidgetItem(result.original_name)
            )
            self.results_table.setItem(row, 1, QTableWidgetItem(result.status))
            self.results_table.setItem(
                row,
                2,
                QTableWidgetItem(str(result.output_path) if result.output_path else "-"),
            )
            self.results_table.setItem(
                row, 3, QTableWidgetItem(result.message)
            )

            if result.status == "Success" and result.output_path:
                open_button = QPushButton("Open")
                open_button.clicked.connect(
                    lambda _checked=False, path=result.output_path: self.open_path(path)
                )
                folder_button = QPushButton("Open Folder")
                folder_button.clicked.connect(
                    lambda _checked=False, path=result.output_path: self.open_folder(path)
                )

                container = QWidget()
                actions = QHBoxLayout(container)
                actions.setContentsMargins(4, 2, 4, 2)
                actions.addWidget(open_button)
                actions.addWidget(folder_button)
                self.results_table.setCellWidget(row, 4, container)

    def open_path(self, path: Path) -> None:
        if sys.platform == "win32":
            os.startfile(path)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])

    def open_folder(self, path: Path) -> None:
        if sys.platform == "win32":
            subprocess.Popen(["explorer", "/select,", str(path)])
        else:
            self.open_path(path.parent)
