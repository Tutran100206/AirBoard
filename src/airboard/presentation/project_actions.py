"""File menu workflows. Widgets own dialogs and a single worker owns file I/O."""

import logging
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import AbstractContextManager
from pathlib import Path
from typing import cast

from PySide6.QtCore import QObject, QTimer
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QMainWindow,
    QMessageBox,
)

from airboard.application.drawing import DrawingSession
from airboard.application.projects import (
    ExportImage,
    FileRevision,
    ImageFormat,
    LoadedProject,
    ProjectConflictError,
    ProjectError,
    ProjectStore,
    Rasterizer,
)
from airboard.domain.canvas import CanvasDocument

_PROJECT_FILTER = "AirBoard project (*.airboard)"
_IMAGE_FILTER = "PNG image (*.png);;JPEG image (*.jpg *.jpeg)"


class ProjectActions(QObject):
    """Keep the project path and file revision on the Qt owner thread."""

    def __init__(
        self,
        window: QMainWindow,
        drawing: DrawingSession,
        store: ProjectStore,
        rasterize: Rasterizer,
        modal: Callable[[], AbstractContextManager[None]],
        available: Callable[[], bool],
        notice: Callable[[str], None],
        changed: Callable[[], None],
    ) -> None:
        super().__init__(window)
        self._window, self._drawing = window, drawing
        self._store, self._rasterize = store, rasterize
        self._modal, self._notice, self._changed = modal, notice, changed
        self._available = available
        self._path: Path | None = None
        self._revision: FileRevision | None = None
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="airboard-file")
        self._pending: Future[Callable[[], None]] | None = None
        self._timer = QTimer(self)
        self._timer.setInterval(25)
        self._timer.timeout.connect(self._complete)
        menu = window.menuBar().addMenu("&File")
        self._actions: list[QAction] = []
        for label, key, callback in (
            ("&New", "Ctrl+N", self.new),
            ("&Open…", "Ctrl+O", self.open),
            ("&Save", "Ctrl+S", self.save),
            ("Save &As…", "Ctrl+Shift+S", self.save_as),
            ("&Export image…", "Ctrl+Shift+E", self.export),
        ):
            action = menu.addAction(label)
            action.setShortcut(QKeySequence(key))
            action.setAutoRepeat(False)
            action.triggered.connect(callback)
            self._actions.append(action)

    @property
    def name(self) -> str:
        """Display name of the loaded project."""
        return self._path.stem if self._path is not None else "Untitled board"

    @property
    def busy(self) -> bool:
        """Only one operation may own a file snapshot at a time."""
        return self._pending is not None

    def _submit[T](self, operation: Callable[[], T], success: Callable[[T], None]) -> None:
        def run() -> Callable[[], None]:
            result = operation()
            return lambda: success(result)

        self._pending = self._executor.submit(run)
        self._enable_actions(False)
        self._timer.start()

    def _enable_actions(self, enabled: bool) -> None:
        for action in self._actions:
            action.setEnabled(enabled)

    def _complete(self) -> None:
        pending = self._pending
        if pending is None or not pending.done() or not self._available():
            return
        self._pending = None
        self._timer.stop()
        self._enable_actions(True)
        try:
            pending.result()()
        except ProjectError as error:
            self._notice(str(error))
        except Exception:
            logging.getLogger("airboard").exception("project.operation_failed")
            self._notice("The file operation failed.")

    def _destination(
        self,
        title: str,
        default_name: str,
        filter_text: str,
    ) -> tuple[Path, FileRevision | None, ImageFormat | None] | None:
        path_text, selected = QFileDialog.getSaveFileName(
            self._window,
            title,
            default_name,
            filter_text,
            options=QFileDialog.Option.DontConfirmOverwrite,
        )
        if not path_text:
            return None
        path = Path(path_text).absolute()
        if filter_text == _PROJECT_FILTER:
            suffix, format_ = ".airboard", None
            extensions = {suffix}
        elif selected.startswith("JPEG"):
            suffix, format_ = ".jpg", ImageFormat.JPEG
            extensions = {".jpg", ".jpeg"}
        else:
            suffix, format_ = ".png", ImageFormat.PNG
            extensions = {suffix}
        if path.suffix.lower() not in extensions:
            path = path.with_suffix(suffix)
        revision = self._store.revision(path)
        if (
            revision is not None
            and QMessageBox.question(
                self._window,
                "Replace existing file?",
                f"Replace {path.name}?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            != QMessageBox.StandardButton.Yes
        ):
            return None
        return path, revision, format_

    def _save(self, choose_path: bool, continuation: Callable[[], None] | None = None) -> None:
        path, expected = self._path, self._revision
        if choose_path or path is None:
            target = self._destination(
                "Save AirBoard project", f"{self.name}.airboard", _PROJECT_FILTER
            )
            if target is None:
                return
            path, expected, _ = target
        document, captured = self._drawing.document, self._drawing.history.revision

        def write() -> FileRevision:
            return self._store.save(path, document, expected)

        def saved(revision: FileRevision) -> None:
            self._path, self._revision = path, revision
            if continuation is not None:
                with self._modal():
                    current = self._drawing.mark_saved(captured)
            else:
                current = self._drawing.mark_saved(captured)
            self._changed()
            self._notice(
                "Project saved." if current else "Earlier revision saved. New edits are unsaved."
            )
            if current and continuation is not None:
                continuation()

        self._submit(write, saved)

    def _with_dialog(self, action: Callable[[], None]) -> None:
        if self.busy or not self._available():
            return
        try:
            with self._modal():
                action()
        except ProjectError as error:
            self._notice(str(error))

    def save(self) -> None:
        """Save to the current path or ask for one."""
        self._with_dialog(lambda: self._save(False))

    def save_as(self) -> None:
        """Save to a chosen path with explicit overwrite consent."""
        self._with_dialog(lambda: self._save(True))

    def _guard(self, title: str, continuation: Callable[[], None]) -> bool:
        if not self._drawing.history.dirty:
            return True
        answer = QMessageBox.question(
            self._window,
            title,
            "Save your changes to the current board?",
            (
                QMessageBox.StandardButton.Save
                | QMessageBox.StandardButton.Discard
                | QMessageBox.StandardButton.Cancel
            ),
            QMessageBox.StandardButton.Save,
        )
        if answer == QMessageBox.StandardButton.Save:
            self._save(False, continuation)
        return answer == QMessageBox.StandardButton.Discard

    def _install(
        self, document: CanvasDocument, path: Path | None, token: FileRevision | None
    ) -> None:
        self._drawing.replace_document(document)
        self._path, self._revision = path, token
        self._changed()

    def new(self) -> None:
        """Replace the current board after the dirty-document decision."""

        def fresh() -> None:
            self._install(CanvasDocument.blank(), None, None)

        def choose() -> None:
            if self._guard("New board", fresh):
                fresh()

        self._with_dialog(choose)

    def open(self) -> None:
        """Validate a selected project before asking to replace the current board."""

        def choose() -> None:
            text, _ = QFileDialog.getOpenFileName(
                self._window, "Open AirBoard project", "", _PROJECT_FILTER
            )
            if not text:
                return
            path = Path(text).absolute()

            def loaded(project: LoadedProject) -> None:
                def install() -> None:
                    current = self._store.revision(path)
                    if current == project.revision:
                        self._install(project.document, path, project.revision)
                    elif current is not None and path == self._path and current == self._revision:
                        # Saving before reopening the same file supersedes the loaded snapshot.
                        self._install(self._drawing.document, path, current)
                    else:
                        raise ProjectConflictError("The selected project changed. Open it again.")
                    self._notice("Project opened.")

                with self._modal():
                    if self._guard("Open board", install):
                        install()

            self._submit(lambda: self._store.load(path), loaded)

        self._with_dialog(choose)

    def prepare_close(self, resume: Callable[[], None]) -> bool:
        """Allow close, or resume it only after the current revision is saved."""
        if self.busy:
            self._notice("Wait for the file operation to finish before closing.")
            return False
        if not self._drawing.history.dirty:
            return True
        try:
            with self._modal():
                return self._guard("Close the whiteboard?", resume)
        except ProjectError as error:
            self._notice(str(error))
            return False

    def export(self) -> None:
        """Export the active page's committed graphics."""

        def choose() -> None:
            options = QDialog(self._window)
            options.setWindowTitle("Export page")
            form = QFormLayout(options)
            scale = QComboBox(options)
            for value in range(1, 5):
                scale.addItem(f"{value}x", value)
            background = QCheckBox("Include page background", options)
            background.setChecked(True)
            form.addRow("Scale", scale)
            form.addRow(background)
            buttons = QDialogButtonBox(
                QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, options
            )
            buttons.accepted.connect(options.accept)
            buttons.rejected.connect(options.reject)
            form.addRow(buttons)
            try:
                if options.exec() != QDialog.DialogCode.Accepted:
                    return
                target = self._destination("Export page", f"{self.name}.png", _IMAGE_FILTER)
                if target is None:
                    return
                path, revision, format_ = target
                assert format_ is not None
                request = ExportImage(
                    self._drawing.document.page,
                    format_,
                    cast(int, scale.currentData()),
                    background.isChecked(),
                )
                self._submit(
                    lambda: self._store.save_image(path, self._rasterize(request), revision),
                    lambda _: self._notice("Page exported."),
                )
            finally:
                options.deleteLater()

        self._with_dialog(choose)

    def cleanup(self) -> None:
        """Retire the bounded worker on application shutdown."""
        self._timer.stop()
        self._executor.shutdown(wait=True, cancel_futures=True)
