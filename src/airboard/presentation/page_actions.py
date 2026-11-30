"""Page navigation and undoable page commands in the desktop UI."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from uuid import UUID

from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QComboBox, QInputDialog, QMainWindow, QMessageBox

from airboard.application.drawing import DrawingSession
from airboard.domain.canvas import MAX_PAGES


class PageActions:
    """Keep page selection and layout controls synchronized with history."""

    def __init__(
        self,
        window: QMainWindow,
        drawing: DrawingSession,
        cutover: Callable[[], None],
        modal: Callable[[], AbstractContextManager[None]],
        refresh: Callable[[], None],
        notice: Callable[[str], None],
    ) -> None:
        self._window, self._drawing = window, drawing
        self._cutover, self._modal = cutover, modal
        self._refresh, self._notice = refresh, notice
        self._labels: tuple[tuple[UUID, str], ...] = ()
        self.selector = QComboBox(window)
        self.selector.setAccessibleName("Active page")
        self.selector.setMaximumWidth(180)
        self.selector.activated.connect(self._select)
        window.statusBar().addPermanentWidget(self.selector)
        menu = window.menuBar().addMenu("&Page")
        self._actions: list[QAction] = []
        for label, shortcut, callback in (
            ("&Add page", "Ctrl+Shift+N", self._add),
            ("&Rename page…", "F2", self._rename),
            ("Move &earlier", "", lambda: self._move(-1)),
            ("Move &later", "", lambda: self._move(1)),
            ("&Delete page…", "", self._delete),
        ):
            action = menu.addAction(label)
            if shortcut:
                action.setShortcut(QKeySequence(shortcut))
            action.setAutoRepeat(False)
            action.triggered.connect(callback)
            self._actions.append(action)

    def update(self) -> None:
        """Refresh immutable page labels and command availability."""
        board = self._drawing.document
        labels = tuple((page.id, page.name) for page in board.pages)
        if labels != self._labels:
            self.selector.clear()
            for index, (_, name) in enumerate(labels, 1):
                self.selector.addItem(f"{index}. {name}")
            self._labels = labels
        self.selector.setCurrentIndex(board.page_index)
        add, _, earlier, later, delete = self._actions
        add.setEnabled(len(labels) < MAX_PAGES)
        earlier.setEnabled(board.page_index > 0)
        later.setEnabled(board.page_index < len(labels) - 1)
        delete.setEnabled(len(labels) > 1)

    def _edit(self, action: Callable[[], object]) -> None:
        self._cutover()
        try:
            action()
        except ValueError as error:
            self._notice(str(error))
        self._refresh()

    def _select(self, index: int) -> None:
        if 0 <= index < len(self._labels):
            page = self._labels[index][0]
            self._edit(lambda: self._drawing.select_page(page))

    def _add(self) -> None:
        self._edit(self._drawing.add_page)

    def _move(self, offset: int) -> None:
        self._edit(lambda: self._drawing.move_page(offset))

    def _rename(self) -> None:
        with self._modal():
            name, accepted = QInputDialog.getText(
                self._window, "Rename page", "Page name", text=self._drawing.document.page.name
            )
            if accepted:
                self._edit(lambda: self._drawing.rename_page(name.strip()))

    def _delete(self) -> None:
        with self._modal():
            answer = QMessageBox.question(
                self._window,
                "Delete page?",
                "Remove this page and its contents? You can undo this.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if answer == QMessageBox.StandardButton.Yes:
                self._edit(self._drawing.delete_page)
