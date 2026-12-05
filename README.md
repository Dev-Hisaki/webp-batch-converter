# WEBP Batch Converter for Windows

A native Windows desktop application for converting image files stored inside ZIP archives.

## Features

- Select or drag-and-drop one or more ZIP archives.
- Convert `.webp`, `.jpg`, `.jpeg`, and `.png` images to JPG or PNG.
- Natural-sort image filenames.
- Export converted images to one PDF per archive.
- Process archives locally with no server or browser.
- Open generated files or their containing folder.
- Cancel active batch processing.

## Run from Source

Install Python 3.10 or later, then run:

```powershell
py -m pip install -r requirements.txt
py main.py
```

## Build a Windows Executable

Install PyInstaller:

```powershell
py -m pip install pyinstaller
py -m PyInstaller --clean build_windows.spec
```

The packaged application is written to:

```text
dist\WebP-Batch-Converter\
```

Launch `dist\WebP-Batch-Converter\WebP-Batch-Converter.exe`. The package includes Python, Qt, and Pillow dependencies and does not require a setup script at runtime.

## Tests

```powershell
py -m pytest
```
