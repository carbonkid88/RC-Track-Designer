"""Hauptfenster und Qt-Bedienelemente."""

from __future__ import annotations

from importlib.metadata import files as distribution_files
from pathlib import Path

from PySide6.QtCore import QSettings, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import (
    QAction, QActionGroup, QCloseEvent, QDesktopServices, QIcon, QKeySequence, QPixmap,
)
from PySide6.QtPrintSupport import QPrintDialog, QPrinter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (
    QAbstractSpinBox, QApplication, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
    QDockWidget, QFileDialog, QFormLayout, QFrame, QGroupBox, QHBoxLayout, QLabel, QMainWindow,
    QCheckBox, QMenu, QMessageBox, QTabWidget, QTextBrowser, QToolBar, QToolButton,
    QVBoxLayout, QWidget,
)

from . import __release_name__
from .canvas import TrackCanvas
from .i18n import TranslationManager
from .model import PlanningObject, RaceLine, TrackElement, TrackProject
from .printing import (
    LayoutPrintPreviewDialog,
    PrintOptions,
    PrintOptionsDialog,
    configure_printer,
    pdf_printer,
    render_project_to_printer,
)
from .storage import load_project, save_project
from .themes import apply_theme


def _rotation_icon(clockwise: bool) -> QIcon:
    transform = "" if clockwise else "translate(16 0) scale(-1 1)"
    icon = QIcon()
    for mode, color in ((QIcon.Mode.Normal, "#ffffff"),
                        (QIcon.Mode.Disabled, "#81858a")):
        svg = QSvgRenderer(f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">
          <path transform="{transform}" d="M3 9a5 5 0 1 1 10 0 M10 7l3 3 2-3"
                fill="none" stroke="{color}" stroke-width="1.6" stroke-linecap="round"
                stroke-linejoin="round"/></svg>'''.encode())
        pixmap = QPixmap(32, 32)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        svg.render(painter)
        painter.end()
        pixmap.setDevicePixelRatio(2)
        icon.addPixmap(pixmap, mode)
    return icon


class NewProjectDialog(QDialog):
    def __init__(self, tr, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("New layout"))
        form = QFormLayout(self)
        self.length = QDoubleSpinBox(); self.length.setRange(1, 1000); self.length.setValue(30); self.length.setSuffix(" m")
        self.width = QDoubleSpinBox(); self.width.setRange(1, 1000); self.width.setValue(20); self.width.setSuffix(" m")
        form.addRow(tr("Track area length:"), self.length)
        form.addRow(tr("Track area width:"), self.width)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject)
        form.addRow(buttons)


class SettingsDialog(QDialog):
    def __init__(self, translations: TranslationManager, theme: str, parent=None) -> None:
        super().__init__(parent)
        tr = translations.tr
        self.setWindowTitle(tr("Settings"))
        self.setMinimumWidth(480)
        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        appearance = QWidget(); appearance_form = QFormLayout(appearance)
        self.theme_combo = QComboBox()
        self.theme_combo.addItem(tr("Dark"), "dark"); self.theme_combo.addItem(tr("Light"), "light")
        self.theme_combo.setCurrentIndex(max(0, self.theme_combo.findData(theme)))
        appearance_form.addRow(tr("Theme:"), self.theme_combo)
        tabs.addTab(appearance, tr("Appearance"))
        language = QWidget(); language_layout = QVBoxLayout(language)
        language_form = QFormLayout(); self.language_combo = QComboBox()
        for item in translations.available_languages(): self.language_combo.addItem(item.name, item.code)
        self.language_combo.setCurrentIndex(max(0, self.language_combo.findData(translations.language)))
        language_form.addRow(tr("Language:"), self.language_combo); language_layout.addLayout(language_form)
        hint = QLabel(tr("Additional languages can be added as JSON files in:") + f"\n{translations.user_locale_dir()}")
        hint.setWordWrap(True); hint.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        language_layout.addWidget(hint); language_layout.addStretch()
        tabs.addTab(language, tr("Language")); layout.addWidget(tabs)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject); layout.addWidget(buttons)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowIcon(QIcon(str(Path(__file__).with_name("assets") / "software_icon_candidate.png")))
        self.settings = QSettings()
        self.translations = TranslationManager(str(self.settings.value("language", "de")))
        self.theme = str(self.settings.value("theme", "dark"))
        self.tr_text = self.translations.tr
        self.resize(1200, 800)
        self.current_path: Path | None = None
        self.dirty = False
        self.print_options = PrintOptions()
        self.canvas = TrackCanvas()
        # Carpet Mode is the application default for a fresh, untitled
        # workspace. Persisted projects still restore their saved mode.
        self.canvas.set_project(TrackProject(editor_mode="indoor"))
        self.setCentralWidget(self.canvas)
        self._create_actions()
        self._create_menu()
        self._create_toolbars()
        self._create_properties_dock()
        self.apply_appearance()
        self._size_planning_buttons()
        self.canvas.project_changed.connect(self._project_changed)
        self.canvas.selection_changed.connect(self._selection_changed)
        self.canvas.status_message.connect(self.statusBar().showMessage)
        self.canvas.closure_connectors_changed.connect(
            lambda count: self.close_track_action.setEnabled(count == 2)
        )
        self.canvas.close_track_requested.connect(self.close_track)
        self._update_race_line_ui()
        self.statusBar().showMessage(self.tr_text("Ready — choose an element or click an existing track"))
        self._update_title()

    def _action(self, text, slot, shortcut=None, icon_text=None) -> QAction:
        action = QAction(text, self)
        action.triggered.connect(slot)
        if shortcut: action.setShortcut(shortcut)
        if icon_text: action.setIconText(icon_text)
        return action

    def _create_actions(self) -> None:
        tr = self.tr_text
        self.new_action = self._action(tr("New…"), self.new_project, QKeySequence.StandardKey.New)
        self.open_action = self._action(tr("Open…"), self.open_project, QKeySequence.StandardKey.Open)
        self.save_action = self._action(tr("Save"), self.save, QKeySequence.StandardKey.Save)
        self.save_as_action = self._action(tr("Save as…"), self.save_as, QKeySequence.StandardKey.SaveAs)
        self.print_preview_action = self._action(
            tr("Print preview"), self.show_print_preview
        )
        self.print_action = self._action(
            tr("Print…"), self.print_project, QKeySequence.StandardKey.Print
        )
        self.export_pdf_action = self._action(
            tr("Export as PDF…"), self.export_pdf
        )
        self.exit_action = self._action(tr("Exit"), self.close, QKeySequence.StandardKey.Quit)
        self.delete_action = self._action(tr("Delete selection"), self.canvas.delete_selected, QKeySequence.StandardKey.Delete)
        self.delete_action.setEnabled(False)
        self.copy_action = self._action(tr("Copy selection"), self.canvas.copy_selected,
                                        QKeySequence.StandardKey.Copy)
        self.copy_action.setEnabled(False)
        self.paste_action = self._action(tr("Paste"), self.canvas.paste_copied,
                                         QKeySequence.StandardKey.Paste)
        self.close_track_action = self._action(tr("Close track…"), self.close_track)
        self.close_track_action.setEnabled(False)
        self.rotate_left_action = self._action(tr("Rotate 5° left"), lambda: self.canvas.rotate_selected(5), "Ctrl+Left")
        self.rotate_right_action = self._action(tr("Rotate 5° right"), lambda: self.canvas.rotate_selected(-5), "Ctrl+Right")
        self.fit_action = self._action(tr("Fit track area"), self.canvas.fit_to_view, "F")
        self.fit_action.setIcon(QIcon(str(Path(__file__).with_name("assets") / "fit_view.svg")))
        self.measure_action = self._action(tr("Measure"), self.canvas.set_measurement_mode)
        self.measure_action.setCheckable(True)
        self.canvas.measurement_mode_changed.connect(self.measure_action.setChecked)
        self.start_finish_action = self._action(
            tr("Start/finish line"),
            lambda: self.canvas.set_planning_placement(
                "start_finish", self._planning_default_length()
            ),
        )
        self.timing_loop_action = self._action(
            tr("Timing loop"),
            lambda: self.canvas.set_planning_placement(
                "timing_loop", self._planning_default_length()
            ),
        )
        self.starting_grid_action = self._action(
            tr("Add starting grid position"),
            lambda: self.canvas.set_planning_placement("starting_grid", 0.5),
        )
        self.drivers_stand_action = self._action(
            tr("Add drivers' stand"),
            lambda: self.canvas.set_planning_placement("drivers_stand", 4.0),
        )
        self.restricted_rectangle_action = self._action(
            tr("Add rectangular restricted area"),
            lambda: self.canvas.set_restricted_placement("rectangle"),
        )
        self.restricted_circle_action = self._action(
            tr("Add circular restricted area"),
            lambda: self.canvas.set_restricted_placement("circle"),
        )
        self.restricted_polygon_action = self._action(
            tr("Draw polygon restricted area"),
            lambda: self.canvas.set_restricted_placement("polygon"),
        )
        self.manual_race_line_action = self._action(
            tr("Draw Race Line manually"), self.canvas.start_manual_race_line
        )
        self.settings_action = self._action(tr("Settings…"), self.show_settings, "Ctrl+,")
        self.dismiss_action = self._action("", self.dismiss_current, "Esc")
        self.dismiss_action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.addAction(self.dismiss_action)
        self.guide_action = self._action(tr("User guide"), self.show_user_guide, "F1")
        self.license_action = self._action(tr("License"), self.show_license)
        self.feedback_action = self._action(
            "Feedback: rctrackdesigner@web.de",
            lambda: QDesktopServices.openUrl(QUrl("mailto:rctrackdesigner@web.de")),
        )
        self.about_action = self._action(tr("About RC Track Designer"), self.about)
        self.undo_action = self.canvas.undo_stack.createUndoAction(self, tr("Undo")); self.undo_action.setShortcut(QKeySequence.StandardKey.Undo)
        self.redo_action = self.canvas.undo_stack.createRedoAction(self, tr("Redo")); self.redo_action.setShortcut("Ctrl+Y")

    def _create_menu(self) -> None:
        tr = self.tr_text
        self.file_menu = self.menuBar().addMenu(tr("File"))
        file_menu = self.file_menu
        file_menu.addActions([self.new_action, self.open_action, self.save_action, self.save_as_action])
        file_menu.addSeparator()
        file_menu.addActions([
            self.print_preview_action,
            self.print_action,
            self.export_pdf_action,
        ])
        file_menu.addSeparator(); file_menu.addAction(self.exit_action)
        self.edit_menu = self.menuBar().addMenu(tr("Edit")); edit = self.edit_menu
        edit.addActions([self.undo_action, self.redo_action]); edit.addSeparator()
        edit.addActions([self.copy_action, self.paste_action]); edit.addSeparator()
        edit.addActions([
            self.close_track_action,
            self.measure_action,
            self.start_finish_action,
            self.timing_loop_action,
            self.starting_grid_action,
            self.drivers_stand_action,
            self.restricted_rectangle_action,
            self.restricted_circle_action,
            self.restricted_polygon_action,
            self.manual_race_line_action,
        ]); edit.addSeparator()
        edit.addActions([self.rotate_left_action, self.rotate_right_action, self.delete_action])
        self.view_menu = self.menuBar().addMenu(tr("Settings")); self.view_menu.addAction(self.fit_action); self.view_menu.addAction(self.settings_action)
        self.help_menu = self.menuBar().addMenu(tr("Help"))
        self.help_menu.addAction(self.guide_action)
        self.help_menu.addAction(self.license_action)
        self.help_menu.addAction(self.feedback_action)
        self.help_menu.addSeparator()
        self.help_menu.addAction(self.about_action)

    def _spin(self, value, minimum, maximum, suffix) -> QDoubleSpinBox:
        spin = QDoubleSpinBox(); spin.setRange(minimum, maximum); spin.setValue(value); spin.setSuffix(suffix); spin.setDecimals(2)
        spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus)
        spin.setMinimumWidth(105)
        return spin

    def _create_toolbars(self) -> None:
        tr = self.tr_text
        main = QToolBar(tr("File and editing"), self); main.setMovable(False)
        self.main_toolbar = main
        main.setContentsMargins(0, 0, 198, 0)
        self.addToolBar(main)
        main.addActions([self.new_action, self.open_action, self.save_action]); main.addSeparator()
        main.addAction(self.fit_action)
        self.fit_action.setToolTip(tr("Reset zoom and pan so the complete track area is centred in the workspace."))
        main.addSeparator()
        self.mode_label = QLabel(f" {tr('Editing mode:')} ")
        self.mode_combo = QComboBox()
        self.mode_combo.addItem(tr("Track Mode"), "normal")
        self.mode_combo.addItem(tr("Carpet Mode"), "indoor")
        self.mode_combo.setMinimumWidth(135)
        self.mode_combo.setCurrentIndex(self.mode_combo.findData(self.canvas.project.editor_mode))
        self.mode_combo.currentIndexChanged.connect(self._mode_changed)
        self.hall_length_spin = self._spin(self.canvas.project.hall_length, 1, 1000, " m")
        self.hall_width_spin = self._spin(self.canvas.project.hall_width, 1, 1000, " m")
        self.hall_length_spin.setMinimumWidth(78); self.hall_length_spin.setMaximumWidth(82)
        self.hall_width_spin.setMinimumWidth(78); self.hall_width_spin.setMaximumWidth(82)
        self.hall_length_label = QLabel(f" {tr('L:')} ")
        self.hall_width_label = QLabel(f" {tr('W:')} ")
        self.hall_length_label.setToolTip(tr("Track area length:"))
        self.hall_width_label.setToolTip(tr("Track area width:"))
        self.hall_length_spin.setToolTip(tr("Track area length:"))
        self.hall_width_spin.setToolTip(tr("Track area width:"))
        self.area_dimensions_widget = QWidget()
        area_layout = QVBoxLayout(self.area_dimensions_widget)
        area_layout.setContentsMargins(2, 1, 2, 1)
        area_layout.setSpacing(0)
        self.area_dimensions_label = QLabel(tr("Track area"))
        self.area_dimensions_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        area_layout.addWidget(self.area_dimensions_label)
        area_inputs = QHBoxLayout()
        area_inputs.setContentsMargins(0, 0, 0, 0)
        area_inputs.setSpacing(2)
        area_inputs.addWidget(self.hall_length_label)
        area_inputs.addWidget(self.hall_length_spin)
        area_inputs.addWidget(self.hall_width_label)
        area_inputs.addWidget(self.hall_width_spin)
        area_layout.addLayout(area_inputs)
        main.addWidget(self.area_dimensions_widget)
        self.hall_length_spin.valueChanged.connect(self._hall_length_changed)
        self.hall_width_spin.valueChanged.connect(self._hall_width_changed)
        main.addSeparator()
        self.rotate_left_button = QToolButton()
        self.rotate_left_button.setText(tr("5° left"))
        self.rotate_left_button.setToolTip(tr("Rotate 5° left"))
        self.rotate_left_button.setIcon(_rotation_icon(False))
        self.rotate_left_button.setIconSize(QSize(16, 16))
        self.rotate_left_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.rotate_left_button.clicked.connect(self.rotate_left_action.trigger)
        self.rotate_right_button = QToolButton()
        self.rotate_right_button.setText(tr("5° right"))
        self.rotate_right_button.setToolTip(tr("Rotate 5° right"))
        self.rotate_right_button.setIcon(_rotation_icon(True))
        self.rotate_right_button.setIconSize(QSize(16, 16))
        self.rotate_right_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.rotate_right_button.clicked.connect(self.rotate_right_action.trigger)
        self.delete_button = QToolButton()
        self.delete_button.setText(tr("Delete selection"))
        self.delete_button.clicked.connect(self.delete_action.trigger)
        for action, button in ((self.rotate_left_action, self.rotate_left_button),
                               (self.rotate_right_action, self.rotate_right_button),
                               (self.delete_action, self.delete_button)):
            button.setEnabled(action.isEnabled())
            action.changed.connect(lambda a=action, b=button: b.setEnabled(a.isEnabled()))
        main.addWidget(self.rotate_left_button)
        main.addWidget(self.rotate_right_button)
        main.addWidget(self.delete_button)
        palette = QToolBar(tr("Element palette"), self); palette.setMovable(False)
        self.palette_toolbar = palette
        palette.setContentsMargins(0, 0, 198, 0)
        self.addToolBarBreak(); self.addToolBar(palette)
        self.elements_label = QLabel(f" {tr('Elements:')} ")
        self.straight_action = QAction(tr("Straight"), self); self.straight_action.triggered.connect(lambda: self.canvas.set_placement("straight"))
        palette_widget = QWidget()
        palette_widget.setObjectName("elementPalette")
        palette_layout = QVBoxLayout(palette_widget)
        palette_layout.setContentsMargins(4, 1, 2, 2); palette_layout.setSpacing(1)
        self.palette_mode_label = QLabel(tr("Carpet Mode"))
        self.palette_mode_label.setObjectName("paletteModeLabel")
        self.palette_mode_label.setFixedHeight(18)
        palette_layout.addWidget(self.palette_mode_label)
        element_row = QHBoxLayout()
        element_row.setContentsMargins(0, 0, 0, 0); element_row.setSpacing(3)
        self.straight_button = QToolButton()
        self.straight_button.setDefaultAction(self.straight_action)
        self.straight_button.setFixedWidth(78)
        element_row.addWidget(self.straight_button)
        self.curve_label = QLabel(f" {tr('Curves:')} ")
        element_row.addWidget(self.curve_label)
        self.curve_actions = []
        self.curve_buttons = []
        for angle in range(5, 91, 5):
            action = QAction(f"{angle}°", self)
            action.triggered.connect(
                lambda checked=False, a=angle: self.canvas.set_placement("curve", a)
            )
            self.curve_actions.append(action)
            button = QToolButton(); button.setFixedWidth(34); button.setDefaultAction(action)
            self.curve_buttons.append(button)
            element_row.addWidget(button)
        element_row.addStretch()
        palette_layout.addLayout(element_row)
        planning_row = QHBoxLayout()
        planning_row.setContentsMargins(0, 0, 0, 0)
        planning_row.setSpacing(3)
        self.planning_label = QLabel(f" {tr('Markers:')} ")
        planning_row.addWidget(self.planning_label)
        self.start_finish_button = QToolButton()
        self.start_finish_button.setDefaultAction(self.start_finish_action)
        planning_row.addWidget(self.start_finish_button)
        self.timing_loop_button = QToolButton()
        self.timing_loop_button.setDefaultAction(self.timing_loop_action)
        planning_row.addWidget(self.timing_loop_button)
        self.starting_grid_button = QToolButton()
        self.starting_grid_button.setDefaultAction(self.starting_grid_action)
        self.starting_grid_button.setText(tr("Starting positions"))
        planning_row.addWidget(self.starting_grid_button)
        self.drivers_stand_button = QToolButton()
        self.drivers_stand_button.setDefaultAction(self.drivers_stand_action)
        self.drivers_stand_button.setText(tr("Drivers' Stand"))
        planning_row.addWidget(self.drivers_stand_button)
        self.restricted_areas_button = QToolButton()
        self.restricted_areas_button.setText(tr("Restricted areas"))
        self.restricted_areas_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        restricted_menu = QMenu(self.restricted_areas_button)
        restricted_menu.addActions([
            self.restricted_rectangle_action,
            self.restricted_circle_action,
            self.restricted_polygon_action,
        ])
        self.restricted_areas_button.setMenu(restricted_menu)
        planning_row.addWidget(self.restricted_areas_button)
        self.measure_palette_button = QToolButton()
        self.measure_palette_button.setDefaultAction(self.measure_action)
        planning_row.addWidget(self.measure_palette_button)
        self.race_line_button = QToolButton()
        self.race_line_button.setDefaultAction(self.manual_race_line_action)
        self.race_line_button.setText(tr("Raceline"))
        planning_row.addWidget(self.race_line_button)
        planning_row.addStretch()
        palette_layout.addLayout(planning_row)
        palette.addWidget(palette_widget)
        palette.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.logo_panel = QFrame(self)
        self.logo_panel.setObjectName("applicationLogoPanel")
        self.logo_panel.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        logo_layout = QHBoxLayout(self.logo_panel)
        logo_layout.setContentsMargins(12, 8, 12, 8)
        self.logo_label = QLabel()
        self.logo_label.setObjectName("applicationLogo")
        self.logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.logo_label.setToolTip("carbonKID")
        self.logo_source = QPixmap(str(Path(__file__).with_name("assets") / "carbonkid_logo.png"))
        logo_layout.addWidget(self.logo_label)
        options = QToolBar(tr("Element dimensions"), self); options.setMovable(False); self.addToolBarBreak(); self.addToolBar(options)
        options.addWidget(self.mode_label)
        options.addWidget(self.mode_combo)
        options.addSeparator()
        self.width_spin = self._spin(2, 0.1, 20, " m")
        self.length_spin = self._spin(5, 0.1, 200, " m")
        self.length_spin.setSingleStep(0.5)
        self.radius_spin = self._spin(5, 0.1, 200, " m")
        self.radius_spin.setSingleStep(0.5)
        self.width_label = QLabel(f" {tr('Track width:')} "); self.length_label = QLabel(f" {tr('Straight length:')} "); self.radius_label = QLabel(f" {tr('Centerline radius:')} ")
        for label, spin in ((self.width_label, self.width_spin), (self.length_label, self.length_spin), (self.radius_label, self.radius_spin)):
            options.addWidget(label); options.addWidget(spin)
        self.width_spin.valueChanged.connect(self._width_changed)
        self.length_spin.valueChanged.connect(self._length_changed)
        self.radius_spin.valueChanged.connect(self._radius_changed)
        self.race_line_checkbox = QCheckBox(tr("Race Line"))
        self.race_line_checkbox.setEnabled(False)
        self.race_line_checkbox.toggled.connect(
            self.canvas.set_race_line_visible
        )
        self.race_line_status_label = QLabel(tr("No Race Line"))
        self.race_line_status_label.setMinimumWidth(210)
        self.statusBar().addPermanentWidget(self.race_line_checkbox)
        self.statusBar().addPermanentWidget(self.race_line_status_label)
        self._apply_mode_ui()
        QTimer.singleShot(0, self._position_logo_panel)

    def _position_logo_panel(self) -> None:
        if not hasattr(self, "logo_panel"):
            return
        top = self.main_toolbar.geometry().top()
        bottom = self.palette_toolbar.geometry().bottom()
        panel_width = 190
        self.logo_panel.setGeometry(self.width() - panel_width, top,
                                    panel_width, max(1, bottom - top + 1))
        buttons = (self.delete_button, self.race_line_button)
        fits = all(
            not button.isVisible() or
            button.mapTo(self, button.rect().topRight()).x() < self.logo_panel.x()
            for button in buttons
        )
        self.logo_panel.setVisible(fits)
        margins = self.logo_panel.layout().contentsMargins()
        available = QSize(
            max(1, self.logo_panel.width() - margins.left() - margins.right()),
            max(1, self.logo_panel.height() - margins.top() - margins.bottom()),
        )
        self.logo_label.setPixmap(self.logo_source.scaled(
            available, Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation
        ))
        self.logo_panel.raise_()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        QTimer.singleShot(0, self._position_logo_panel)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        QTimer.singleShot(0, self._position_logo_panel)

    def _create_properties_dock(self) -> None:
        tr = self.tr_text
        self.properties_dock = QDockWidget(tr("Properties"), self)
        self.properties_dock.setObjectName("propertiesDock")
        panel = QWidget(); form = QFormLayout(panel)
        self.element_type_label = QLabel(tr("Element type:"))
        self.element_type_value = QLabel("—")
        form.addRow(self.element_type_label, self.element_type_value)
        self.property_spins = {}
        definitions = (
            ("angle_deg", tr("Curve angle:"), 0.0, 0, 90, "°"),
            ("x", tr("X position:"), 0.0, -10000, 10000, " m"),
            ("y", tr("Y position:"), 0.0, -10000, 10000, " m"),
            ("heading_deg", tr("Rotation:"), 0.0, -3600, 3600, "°"),
            ("width", tr("Track width:"), 2.0, 0.1, 20, " m"),
            ("length", tr("Length:"), 5.0, 0.1, 200, " m"),
            ("radius", tr("Radius:"), 5.0, 0.1, 200, " m"),
        )
        self.property_labels = {}
        for name, label_text, value, minimum, maximum, suffix in definitions:
            label = QLabel(label_text); label.setFixedWidth(125)
            spin = self._spin(value, minimum, maximum, suffix)
            if name in {"length", "radius"}:
                spin.setSingleStep(0.5)
            spin.valueChanged.connect(lambda new_value, key=name: self._property_changed(key, new_value))
            self.property_labels[name] = label; self.property_spins[name] = spin
            form.addRow(label, spin)
        self.properties_dock.setWidget(panel); self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.properties_dock)
        self.properties_dock.setMinimumWidth(285)
        self.properties_dock.setMaximumWidth(285)
        panel.setEnabled(False)
        self.properties_toggle_action = self.properties_dock.toggleViewAction()
        self.properties_toggle_action.setText(tr("Properties"))
        self.view_menu.insertAction(self.settings_action, self.properties_toggle_action)
        self.view_menu.insertSeparator(self.settings_action)

    def _property_changed(self, name: str, value: float) -> None:
        element = self.canvas.selected
        if self.canvas.selected_planning:
            if name in {"x", "y", "heading_deg", "length", "width"}:
                self.canvas.change_selected(self.tr_text("Change marker properties"),
                                            **{name: value})
            return
        if name == "width" and element and element.element_type == "boundary":
            allowed = (5.0, 10.0, 15.0, 20.0, 25.0)
            value = min(allowed, key=lambda item: abs(item - value)) / 100.0
        values = {name: value}
        if name == "width" and element and element.kind != "straight":
            values["radius"] = max(element.radius, value / 2)
        self.canvas.change_selected(self.tr_text("Change properties"), **values)

    def _sync_properties(self, element: TrackElement | PlanningObject | RaceLine | None) -> None:
        panel = self.properties_dock.widget(); panel.setEnabled(element is not None)
        if not element:
            self.element_type_value.setText("—")
            angle_spin = self.property_spins["angle_deg"]
            angle_spin.blockSignals(True)
            angle_spin.setValue(0)
            angle_spin.blockSignals(False)
            self.property_spins["radius"].setMinimum(0.1)
            return
        if isinstance(element, RaceLine):
            self.element_type_value.setText(self.tr_text("Race Line"))
            for spin in self.property_spins.values():
                spin.blockSignals(True)
                spin.setValue(0)
                spin.setEnabled(False)
                spin.blockSignals(False)
            return
        if isinstance(element, PlanningObject):
            type_source = {
                "start_finish": "Start/finish line",
                "timing_loop": "Timing loop",
                "starting_grid": "Starting grid position",
                "drivers_stand": "Drivers' Stand",
                "restricted_rectangle": "Rectangular restricted area",
                "restricted_circle": "Circular restricted area",
                "restricted_polygon": "Polygon restricted area",
            }[element.kind]
            self.element_type_value.setText(self.tr_text(type_source))
            values = {
                "angle_deg": 0.0,
                "x": element.center.x,
                "y": element.center.y,
                "heading_deg": element.heading_deg,
                "width": element.width,
                "length": element.length,
                "radius": 0.1,
            }
            for name, spin in self.property_spins.items():
                if name in {"length", "width"}:
                    spin.blockSignals(True)
                    spin.setRange(0.1, 200)
                    spin.setSingleStep(0.1)
                    spin.setDecimals(2)
                    spin.setSuffix(" m")
                spin.blockSignals(True)
                spin.setValue(values[name])
                spin.blockSignals(False)
                editable = {"x", "y", "heading_deg"}
                if element.kind != "starting_grid":
                    editable.add("length")
                if element.kind in {"drivers_stand", "restricted_rectangle"}:
                    editable.add("width")
                if element.kind == "restricted_polygon":
                    editable.discard("length")
                if element.kind == "restricted_circle":
                    editable.discard("heading_deg")
                spin.setEnabled(not element.locked and name in editable)
            self.property_labels["width"].setText(self.tr_text("Marker width:"))
            self.property_labels["length"].setText(self.tr_text(
                "Diameter:" if element.kind == "restricted_circle" else "Length:"
            ))
            return
        width_spin = self.property_spins["width"]
        self.property_labels["length"].setText(self.tr_text("Length:"))
        for name in ("x", "y", "width"):
            self.property_spins[name].setEnabled(True)
        width_spin.blockSignals(True)
        if element.element_type == "boundary":
            width_spin.setRange(5, 25); width_spin.setSingleStep(5)
            width_spin.setDecimals(0); width_spin.setSuffix(" cm")
        else:
            width_spin.setRange(0.1, 20); width_spin.setSingleStep(0.1)
            width_spin.setDecimals(2); width_spin.setSuffix(" m")
        width_spin.blockSignals(False)
        self.property_labels["width"].setText(self.tr_text(
            "Boundary width:" if element.element_type == "boundary" else "Track width:"
        ))
        self.element_type_value.setText(
            self.tr_text(("Boundary straight" if element.kind == "straight" else "Boundary curve")
                         if element.element_type == "boundary"
                         else ("Straight" if element.kind == "straight" else "Curve"))
        )
        values = {"x": element.start.x, "y": element.start.y, "heading_deg": element.heading_deg,
                  "width": element.width * 100 if element.element_type == "boundary" else element.width,
                  "length": element.length, "radius": element.radius,
                  "angle_deg": element.angle_deg if element.kind != "straight" else 0.0}
        self.property_spins["radius"].setMinimum(
            element.minimum_centerline_radius if element.kind != "straight" else 0.1
        )
        for name, spin in self.property_spins.items():
            spin.blockSignals(True); spin.setValue(values[name]); spin.blockSignals(False)
        is_curve = element.kind != "straight"
        self.property_spins["heading_deg"].setEnabled(True)
        self.property_spins["length"].setEnabled(not is_curve)
        self.property_spins["radius"].setEnabled(is_curve)
        self.property_spins["angle_deg"].setEnabled(is_curve)

    def _selection_changed(self, element: TrackElement | PlanningObject | RaceLine | None) -> None:
        self.delete_action.setEnabled(element is not None)
        self.copy_action.setEnabled(isinstance(element, TrackElement))
        self.rotate_left_action.setEnabled(self.canvas.can_rotate_selected(5))
        self.rotate_right_action.setEnabled(self.canvas.can_rotate_selected(-5))
        expected_type = "boundary" if self.canvas.project.editor_mode == "indoor" else "track"
        if isinstance(element, TrackElement) and element.element_type == expected_type:
            width_value = element.width * 100 if element.element_type == "boundary" else element.width
            for spin, value in ((self.width_spin, width_value), (self.length_spin, element.length), (self.radius_spin, element.radius)):
                spin.blockSignals(True); spin.setValue(value); spin.blockSignals(False)
        self._sync_properties(element)

    def _width_changed(self, value: float) -> None:
        if self.canvas.project.editor_mode == "indoor":
            allowed = (5.0, 10.0, 15.0, 20.0, 25.0)
            snapped = min(allowed, key=lambda item: abs(item - value))
            if abs(snapped - value) > 1e-9:
                self.width_spin.blockSignals(True); self.width_spin.setValue(snapped); self.width_spin.blockSignals(False)
            value_metres = snapped / 100.0
        else:
            value_metres = value
        self.canvas.default_width = value_metres
        minimum_radius = value_metres / 2
        self.radius_spin.setMinimum(minimum_radius)
        radius = max(self.radius_spin.value(), minimum_radius)
        if radius != self.radius_spin.value():
            self.radius_spin.blockSignals(True)
            self.radius_spin.setValue(radius)
            self.radius_spin.blockSignals(False)
        self.canvas.default_radius = radius
        if isinstance(self.canvas.selected, TrackElement):
            values = {"width": value_metres}
            if self.canvas.selected.kind != "straight":
                values["radius"] = max(self.canvas.selected.radius, minimum_radius)
            self.canvas.change_selected(self.tr_text("Change track width"), **values)

    def _length_changed(self, value: float) -> None:
        self.canvas.default_length = value
        if self.canvas.selected: self.canvas.change_selected(self.tr_text("Change length"), length=value)

    def _radius_changed(self, value: float) -> None:
        self.canvas.default_radius = value
        if self.canvas.selected: self.canvas.change_selected(self.tr_text("Change radius"), radius=value)

    def _planning_default_length(self) -> float:
        return (self.canvas.default_width
                if self.canvas.project.editor_mode == "normal" else 2.0)

    def _hall_length_changed(self, value: float) -> None:
        previous = self.canvas.project.hall_length
        self.canvas.project.hall_length = value
        if (not self.canvas.project.all_elements_fit_hall()
                or not all(item.fits_hall(value, self.canvas.project.hall_width)
                           for item in self.canvas.project.planning_objects)
                or any(guide > value for guide in self.canvas.project.guides_x)):
            self.canvas.project.hall_length = previous
            self.hall_length_spin.blockSignals(True); self.hall_length_spin.setValue(previous); self.hall_length_spin.blockSignals(False)
            self.statusBar().showMessage(self.tr_text("The track area would be too small for existing elements or guides."), 4000)
            return
        self.canvas.fit_to_view()
        self.canvas.project_changed.emit()

    def _hall_width_changed(self, value: float) -> None:
        previous = self.canvas.project.hall_width
        self.canvas.project.hall_width = value
        if (not self.canvas.project.all_elements_fit_hall()
                or not all(item.fits_hall(self.canvas.project.hall_length, value)
                           for item in self.canvas.project.planning_objects)
                or any(guide > value for guide in self.canvas.project.guides_y)):
            self.canvas.project.hall_width = previous
            self.hall_width_spin.blockSignals(True); self.hall_width_spin.setValue(previous); self.hall_width_spin.blockSignals(False)
            self.statusBar().showMessage(self.tr_text("The track area would be too small for existing elements or guides."), 4000)
            return
        self.canvas.fit_to_view()
        self.canvas.project_changed.emit()

    def _sync_hall_controls(self) -> None:
        for spin, value in ((self.hall_length_spin, self.canvas.project.hall_length),
                            (self.hall_width_spin, self.canvas.project.hall_width)):
            spin.blockSignals(True); spin.setValue(value); spin.blockSignals(False)

    def _mode_changed(self) -> None:
        mode = str(self.mode_combo.currentData())
        if mode == self.canvas.project.editor_mode:
            return
        if self.dirty:
            box = QMessageBox(
                QMessageBox.Icon.Question,
                self.tr_text("Unsaved changes"),
                self.tr_text("Save changes before continuing?"),
                QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Cancel,
                self,
            )
            box.button(QMessageBox.StandardButton.Save).setText(self.tr_text("Save"))
            box.button(QMessageBox.StandardButton.Cancel).setText(self.tr_text("Cancel"))
            if (QMessageBox.StandardButton(box.exec()) != QMessageBox.StandardButton.Save
                    or not self.save()):
                self._apply_mode_ui()
                return
        length = self.canvas.project.hall_length
        width = self.canvas.project.hall_width
        self.canvas.set_project(TrackProject(length, width, editor_mode=mode))
        self.current_path = None
        self.dirty = False
        self._sync_hall_controls()
        self._apply_mode_ui()
        self._update_title()

    def _apply_mode_ui(self) -> None:
        indoor = self.canvas.project.editor_mode == "indoor"
        self.race_line_button.setEnabled(True)
        self.race_line_button.setText(self.tr_text("Raceline"))
        for action in (self.restricted_rectangle_action, self.restricted_circle_action,
                       self.restricted_polygon_action):
            action.setVisible(True)
            action.setEnabled(indoor)
        # Keep the toolbar row stable across mode changes. In Track Mode the
        # button remains visible but disabled because restricted areas are a
        # Carpet Mode-only planning tool.
        self.restricted_areas_button.setVisible(True)
        self.restricted_areas_button.setEnabled(indoor)
        if hasattr(self, "mode_combo"):
            self.mode_combo.blockSignals(True)
            self.mode_combo.setCurrentIndex(max(0, self.mode_combo.findData(self.canvas.project.editor_mode)))
            self.mode_combo.blockSignals(False)
        self.palette_mode_label.setText(self.tr_text("Carpet Mode" if indoor else "Track Mode"))
        self.straight_action.setText(self.tr_text("Straight"))
        self.curve_label.setText(f" {self.tr_text('Curves:')} ")
        self.width_label.setText(f" {self.tr_text('Boundary width:' if indoor else 'Track width:')} ")
        self.width_spin.blockSignals(True)
        if indoor:
            self.width_spin.setRange(5, 25); self.width_spin.setSingleStep(5)
            self.width_spin.setDecimals(0); self.width_spin.setSuffix(" cm"); self.width_spin.setValue(10)
            self.canvas.default_width = 0.10
        else:
            self.width_spin.setRange(0.1, 20); self.width_spin.setSingleStep(0.1)
            self.width_spin.setDecimals(2); self.width_spin.setSuffix(" m"); self.width_spin.setValue(2)
            self.canvas.default_width = 2.0
        self.width_spin.blockSignals(False)
        if hasattr(self, "property_labels") and self.canvas.selected is None:
            self.property_labels["width"].setText(self.tr_text(
                "Boundary width:" if indoor else "Track width:"
            ))
            property_width = self.property_spins["width"]
            property_width.blockSignals(True)
            if indoor:
                property_width.setRange(5, 25); property_width.setSingleStep(5)
                property_width.setDecimals(0); property_width.setSuffix(" cm")
                property_width.setValue(10)
            else:
                property_width.setRange(0.1, 20); property_width.setSingleStep(0.1)
                property_width.setDecimals(2); property_width.setSuffix(" m")
                property_width.setValue(2)
            property_width.blockSignals(False)
        self._update_race_line_ui()
        self.canvas.update()

    def _mark_dirty(self) -> None:
        self.dirty = True; self._update_title()

    def _project_changed(self) -> None:
        self._mark_dirty()
        if (hasattr(self, "mode_combo")
                and self.mode_combo.currentData() != self.canvas.project.editor_mode):
            self._apply_mode_ui()
        self._update_race_line_ui()

    def _update_race_line_ui(self) -> None:
        if not hasattr(self, "race_line_checkbox"):
            return
        line = self.canvas.project.race_line
        self.race_line_checkbox.blockSignals(True)
        self.race_line_checkbox.setEnabled(line is not None)
        self.race_line_checkbox.setChecked(bool(line and line.visible))
        self.race_line_checkbox.blockSignals(False)
        if line is None:
            self.race_line_status_label.setText(self.tr_text("No Race Line"))
            return
        analysis = self.canvas.race_line_analysis()
        if analysis is None:
            self.race_line_status_label.setText(self.tr_text("No Race Line"))
            return
        number = f"{analysis.length:.2f}"
        if self.translations.language == "de":
            number = number.replace(".", ",")
        if analysis.status == "invalid":
            text = self.tr_text(
                "Race Line invalid — geometric length: {length} m",
                length=number,
            )
        else:
            source = "Track Length: {length} m" if line.closed else "Line Length: {length} m"
            text = self.tr_text(source, length=number)
            if analysis.status == "unchecked":
                text += " · " + self.tr_text("Validity not fully checked")
        self.race_line_status_label.setText(text)

    def _update_title(self) -> None:
        self.setWindowTitle(f"RC Track Designer {__release_name__}")
        project_name = ""
        if self.current_path:
            filename = self.current_path.name
            project_name = filename[:-9] if filename.lower().endswith(".rct.json") else self.current_path.stem
        self.canvas.set_project_name(project_name)

    def apply_appearance(self) -> None:
        app = QApplication.instance()
        if app:
            colors = apply_theme(app, self.theme)
            self.canvas.set_appearance(colors, self.tr_text, self.translations.language)

    def show_settings(self) -> None:
        dialog = SettingsDialog(self.translations, self.theme, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        new_theme = str(dialog.theme_combo.currentData())
        new_language = str(dialog.language_combo.currentData())
        language_changed = new_language != self.translations.language
        self.theme = new_theme
        self.translations.set_language(new_language)
        self.tr_text = self.translations.tr
        self.settings.setValue("theme", new_theme)
        self.settings.setValue("language", new_language)
        if language_changed:
            self.retranslate_ui()
        self.apply_appearance()
        self._size_planning_buttons()
        self.statusBar().showMessage(self.tr_text("Ready — choose an element or click an existing track"), 4000)

    def dismiss_current(self) -> None:
        if self.canvas.measurement.active:
            self.canvas.clear_measurement()
        elif self.canvas.race_line_creation is not None:
            self.canvas.cancel_race_line_creation()
        elif self.canvas.planning_placement:
            self.canvas.cancel_planning_placement()
        elif self.canvas.placement:
            self.canvas.cancel_placement()
        else:
            self.canvas.clear_selection()
        self.canvas.setFocus()

    def close_track(self) -> None:
        tr = self.tr_text
        proposal = self.canvas.prepare_track_closure()
        if proposal is None:
            QMessageBox.information(
                self, tr("Close track"),
                tr("No valid local solution was found. Select two free connectors on the same open track with Ctrl+click, or add a suitable straight or curve."),
            )
            return
        parameter_names = {
            "length": tr("Length"), "radius": tr("Radius"),
            "angle_deg": tr("Curve angle"),
        }
        lines = []
        for element_id, name, before, after in proposal.changed:
            element = self.canvas.project.element_by_id(element_id)
            element_name = tr("Straight" if element.kind == "straight" else "Curve")
            unit = "°" if name == "angle_deg" else " m"
            lines.append(
                f"• {element_name} — {parameter_names[name]}: "
                f"{before:.3f}{unit} → {after:.3f}{unit}"
            )
        details = "\n".join(lines) or tr("Only the final connection is required.")
        box = QMessageBox(
            QMessageBox.Icon.Question,
            tr("Close track"),
            tr("The following local adjustments close the track exactly:")
            + "\n\n" + details + "\n\n"
            + tr("Apply these changes?"),
            QMessageBox.StandardButton.Apply | QMessageBox.StandardButton.Cancel,
            self,
        )
        box.button(QMessageBox.StandardButton.Apply).setText(tr("Apply"))
        box.button(QMessageBox.StandardButton.Cancel).setText(tr("Cancel"))
        if QMessageBox.StandardButton(box.exec()) == QMessageBox.StandardButton.Apply:
            self.canvas.apply_track_closure(proposal)
            self.statusBar().showMessage(tr("Track closed successfully."), 5000)

    def show_user_guide(self) -> None:
        tr = self.tr_text
        dialog = QDialog(self)
        dialog.setWindowTitle(tr("Using RC Track Designer"))
        dialog.resize(720, 620)
        layout = QVBoxLayout(dialog)
        browser = QTextBrowser(dialog)
        browser.setOpenExternalLinks(True)
        sections = (
            ("Create a track area", "Create a new project and enter the length and width of the available track area. The internal unit is metres."),
            ("Choose an editing mode", "Track Mode creates filled track elements. Carpet Mode replaces the palette with solid yellow barriers on an anthracite carpet. Before switching modes, unsaved work must be saved. The selected mode then starts with an empty track area using the same dimensions."),
            ("Add magnet points", "In Carpet Mode, right-click a straight barrier to add a magnet point. Multiple straights and curves may meet at every barrier connector, including already connected endpoints. Drag a connected endpoint to move the joint; adjacent elements adjust their geometry while their opposite connectors stay fixed. Added points can be dragged along their straight. Right-click an added magnet point to remove it."),
            ("Place and connect elements", "Choose a straight or neutral curve angle from the upper palette. Click an empty position for a free element, or click a blue free connector to continue the track automatically. Curves rotate through 360 degrees and can snap using either endpoint. Green connectors are connected; the orange connector is active."),
            ("Select and edit", "Click an element to select and drag it. Hold Shift while clicking, or draw a selection rectangle, to select several elements. Use the properties panel for exact dimensions and positions. A selected segment rotates 5 degrees with the Left and Right arrow keys; hold a key down for continuous rotation. Right-click a selected segment to delete the selection. Esc cancels placement or clears the selection."),
            ("Close gaps and move groups", "Drag the free connector of a one-sided connected element to change its length, radius or curve angle. Release it near a compatible connector to close the gap. A selected connected group moves as one rigid unit and can snap to an external free connector."),
            ("Close an open track", "Select the two free connectors of one open track with Ctrl+click. Choose Edit > Close track or use the right-click menu. The preview lists local length, radius and angle adjustments; nothing changes until you confirm."),
            ("Create and edit a Race Line", "In either mode, place control points and click the first point to close the Race Line, or finish it open from the right-click menu. In Track Mode, sections outside the road are marked invalid. Select the light-blue line to edit its points. Use the right-click menu to insert or remove points, open, close or delete the line. The checkbox controls visibility. Open lines show a line length."),
            ("Navigate and organise", "Zoom with the mouse wheel. Pan with the middle mouse button or Space plus the left mouse button. Drag guides from the rulers; remove a guide with the right mouse button."),
            ("Correct mistakes and save", "Use Ctrl+Z and Ctrl+Y for undo and redo. Ctrl+C and Ctrl+V copy and paste selected elements. Save projects as JSON files from the File menu. Older projects remain loadable; stale connection references are released without removing track elements."),
        )
        html = [f"<h1>{tr('Using RC Track Designer')}</h1>"]
        for heading, body in sections:
            html.append(f"<h2>{tr(heading)}</h2><p>{tr(body)}</p>")
        browser.setHtml("".join(html))
        layout.addWidget(browser)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(dialog.reject)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText(tr("Close"))
        layout.addWidget(buttons)
        dialog.exec()

    @staticmethod
    def _license_text() -> str:
        source_license = Path(__file__).resolve().parents[2] / "LICENSE.txt"
        if source_license.is_file():
            return source_license.read_text(encoding="utf-8")
        try:
            candidates = distribution_files("rc-track-designer") or ()
            for candidate in candidates:
                if candidate.name == "LICENSE.txt":
                    installed_license = Path(candidate.locate())
                    if installed_license.is_file():
                        return installed_license.read_text(encoding="utf-8")
        except (FileNotFoundError, OSError):
            pass
        return "License file LICENSE.txt was not found."

    def show_license(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle(self.tr_text("License"))
        dialog.resize(760, 650)
        layout = QVBoxLayout(dialog)
        browser = QTextBrowser(dialog)
        browser.setObjectName("licenseText")
        browser.setPlainText(self._license_text())
        layout.addWidget(browser)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(dialog.reject)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText(
            self.tr_text("Close")
        )
        layout.addWidget(buttons)
        dialog.exec()

    def retranslate_ui(self) -> None:
        tr = self.tr_text
        actions = (
            (self.new_action, "New…"), (self.open_action, "Open…"), (self.save_action, "Save"),
            (self.save_as_action, "Save as…"), (self.exit_action, "Exit"),
            (self.delete_action, "Delete selection"), (self.rotate_left_action, "Rotate 5° left"),
            (self.rotate_right_action, "Rotate 5° right"), (self.fit_action, "Fit track area"),
            (self.copy_action, "Copy selection"), (self.paste_action, "Paste"),
            (self.close_track_action, "Close track…"),
            (self.measure_action, "Measure"),
            (self.start_finish_action, "Start/finish line"),
            (self.timing_loop_action, "Timing loop"),
            (self.starting_grid_action, "Add starting grid position"),
            (self.drivers_stand_action, "Add drivers' stand"),
            (self.restricted_rectangle_action, "Add rectangular restricted area"),
            (self.restricted_circle_action, "Add circular restricted area"),
            (self.restricted_polygon_action, "Draw polygon restricted area"),
            (self.manual_race_line_action, "Draw Race Line manually"),
            (self.settings_action, "Settings…"), (self.guide_action, "User guide"),
            (self.license_action, "License"),
            (self.feedback_action, "Feedback: rctrackdesigner@web.de"),
            (self.about_action, "About RC Track Designer"),
            (self.straight_action, "Straight"), (self.undo_action, "Undo"), (self.redo_action, "Redo"),
        )
        actions += (
            (self.print_preview_action, "Print preview"),
            (self.print_action, "Print…"),
            (self.export_pdf_action, "Export as PDF…"),
        )
        for action, source in actions: action.setText(tr(source))
        self.mode_label.setText(f" {tr('Editing mode:')} ")
        current_mode = self.canvas.project.editor_mode
        self.mode_combo.blockSignals(True)
        self.mode_combo.setItemText(self.mode_combo.findData("normal"), tr("Track Mode"))
        self.mode_combo.setItemText(self.mode_combo.findData("indoor"), tr("Carpet Mode"))
        self.mode_combo.setCurrentIndex(self.mode_combo.findData(current_mode))
        self.mode_combo.blockSignals(False)
        self.rotate_left_button.setText(tr("5° left"))
        self.rotate_left_button.setToolTip(tr("Rotate 5° left"))
        self.rotate_right_button.setText(tr("5° right"))
        self.rotate_right_button.setToolTip(tr("Rotate 5° right"))
        self.delete_button.setText(tr("Delete selection"))
        for menu, source in ((self.file_menu, "File"), (self.edit_menu, "Edit"),
                             (self.view_menu, "Settings"), (self.help_menu, "Help")):
            menu.setTitle(tr(source))
        self.elements_label.setText(f" {tr('Elements:')} ")
        self.planning_label.setText(f" {tr('Markers:')} ")
        self.starting_grid_button.setText(tr("Starting positions"))
        self.drivers_stand_button.setText(tr("Drivers' Stand"))
        self.restricted_areas_button.setText(tr("Restricted areas"))
        self.race_line_button.setText(tr("Raceline"))
        self.race_line_checkbox.setText(tr("Race Line"))
        self._size_planning_buttons()
        self.length_label.setText(f" {tr('Straight length:')} ")
        self.radius_label.setText(f" {tr('Centerline radius:')} ")
        self.hall_length_label.setText(f" {tr('L:')} ")
        self.hall_width_label.setText(f" {tr('W:')} ")
        self.area_dimensions_label.setText(tr("Track area"))
        self.hall_length_label.setToolTip(tr("Track area length:"))
        self.hall_width_label.setToolTip(tr("Track area width:"))
        self.hall_length_spin.setToolTip(tr("Track area length:"))
        self.hall_width_spin.setToolTip(tr("Track area width:"))
        self.fit_action.setToolTip(tr("Reset zoom and pan so the complete track area is centred in the workspace."))
        self.properties_dock.setWindowTitle(tr("Properties"))
        self.properties_toggle_action.setText(tr("Properties"))
        self.element_type_label.setText(tr("Element type:"))
        property_sources = {"x": "X position:", "y": "Y position:", "heading_deg": "Rotation:",
                            "width": "Track width:", "length": "Length:", "radius": "Radius:",
                            "angle_deg": "Curve angle:"}
        for name, source in property_sources.items(): self.property_labels[name].setText(tr(source))
        self._apply_mode_ui()
        if self.canvas.selected and self.canvas.selected.element_type == "boundary":
            self.property_labels["width"].setText(tr("Boundary width:"))
        self._sync_properties(self.canvas.selected_planning or self.canvas.selected)
        self.canvas.set_appearance({}, tr, self.translations.language)
        self._update_race_line_ui()
        self._update_title()

    def _size_planning_buttons(self) -> None:
        buttons = (self.start_finish_button, self.timing_loop_button,
                   self.starting_grid_button, self.drivers_stand_button,
                   self.restricted_areas_button, self.measure_palette_button,
                   self.race_line_button)
        width = max(110, *(button.sizeHint().width() for button in buttons))
        for button in buttons:
            button.setFixedWidth(width)
        QTimer.singleShot(0, self._position_logo_panel)

    def _project_print_title(self) -> str:
        if self.current_path:
            filename = self.current_path.name
            return (filename[:-9] if filename.lower().endswith(".rct.json")
                    else self.current_path.stem)
        return self.tr_text("Untitled")

    def _choose_print_options(self) -> PrintOptions | None:
        dialog = PrintOptionsDialog(
            self.print_options,
            self.tr_text,
            self,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        self.print_options = dialog.options()
        return self.print_options

    def show_print_preview(self) -> None:
        dialog = LayoutPrintPreviewDialog(
            self.canvas.project,
            self.print_options,
            self._project_print_title(),
            self.tr_text,
            self,
        )
        dialog.exec()
        self.print_options = dialog.options()

    def print_project(self) -> bool:
        options = self._choose_print_options()
        if options is None:
            return False
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        configure_printer(printer, options)
        dialog = QPrintDialog(printer, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return False
        try:
            render_project_to_printer(
                printer,
                self.canvas.project,
                options,
                title=self._project_print_title(),
                tr=self.tr_text,
            )
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, self.tr_text("Print failed"), str(error))
            return False
        self.statusBar().showMessage(self.tr_text("Print job created."), 4000)
        return True

    def export_pdf(self) -> bool:
        options = self._choose_print_options()
        if options is None:
            return False
        suggested = self._project_print_title() or "layout"
        filename, _ = QFileDialog.getSaveFileName(
            self,
            self.tr_text("Export as PDF"),
            f"{suggested}.pdf",
            self.tr_text("PDF files (*.pdf)"),
        )
        if not filename:
            return False
        path = Path(filename)
        if path.suffix.lower() != ".pdf":
            path = path.with_suffix(".pdf")
        if path.exists():
            box = QMessageBox(
                QMessageBox.Icon.Question,
                self.tr_text("Replace PDF?"),
                self.tr_text("The PDF already exists. Replace it?"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                self,
            )
            box.button(QMessageBox.StandardButton.Yes).setText(
                self.tr_text("Replace")
            )
            box.button(QMessageBox.StandardButton.No).setText(
                self.tr_text("Cancel")
            )
            if QMessageBox.StandardButton(box.exec()) != QMessageBox.StandardButton.Yes:
                return False
        try:
            render_project_to_printer(
                pdf_printer(path, options),
                self.canvas.project,
                options,
                title=self._project_print_title(),
                tr=self.tr_text,
            )
            if not path.is_file() or path.stat().st_size == 0:
                raise OSError(self.tr_text("The PDF file could not be created."))
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, self.tr_text("PDF export failed"), str(error))
            return False
        self.statusBar().showMessage(
            self.tr_text("PDF exported: {path}", path=path), 4000
        )
        return True

    def _can_discard(self) -> bool:
        if not self.dirty: return True
        box = QMessageBox(QMessageBox.Icon.Question, self.tr_text("Unsaved changes"),
                          self.tr_text("Save changes before continuing?"),
                          QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
                          self)
        box.button(QMessageBox.StandardButton.Save).setText(self.tr_text("Save"))
        box.button(QMessageBox.StandardButton.Discard).setText(self.tr_text("Discard"))
        box.button(QMessageBox.StandardButton.Cancel).setText(self.tr_text("Cancel"))
        answer = QMessageBox.StandardButton(box.exec())
        if answer == QMessageBox.StandardButton.Cancel: return False
        if answer == QMessageBox.StandardButton.Save: return self.save()
        return True

    def new_project(self) -> None:
        if not self._can_discard(): return
        dialog = NewProjectDialog(self.tr_text, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.canvas.set_project(TrackProject(
                dialog.length.value(), dialog.width.value(), editor_mode="indoor"
            ))
            self._sync_hall_controls()
            self._apply_mode_ui()
            self.current_path = None; self.dirty = False; self._update_title()

    def open_project(self) -> None:
        if not self._can_discard(): return
        filename, _ = QFileDialog.getOpenFileName(self, self.tr_text("Open project"), "", "RC Track Designer (*.rct.json *.json)")
        if not filename: return
        try: project = load_project(filename)
        except Exception as error: QMessageBox.critical(self, self.tr_text("Open failed"), str(error)); return
        self.canvas.set_project(project); self._sync_hall_controls(); self._apply_mode_ui(); self.current_path = Path(filename); self.dirty = False; self._update_title()

    def save(self) -> bool:
        return self._save_to(self.current_path) if self.current_path else self.save_as()

    def save_as(self) -> bool:
        filename, _ = QFileDialog.getSaveFileName(self, self.tr_text("Save project"), str(self.current_path or "layout.rct.json"), "RC Track Designer (*.rct.json)")
        if not filename: return False
        if not filename.lower().endswith(".json"): filename += ".rct.json"
        return self._save_to(Path(filename))

    def _save_to(self, path: Path) -> bool:
        try: save_project(self.canvas.project, path)
        except Exception as error: QMessageBox.critical(self, self.tr_text("Save failed"), str(error)); return False
        self.current_path = path; self.dirty = False; self._update_title(); self.statusBar().showMessage(self.tr_text("Saved: {path}", path=path), 4000); return True

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        event.accept() if self._can_discard() else event.ignore()

    def about(self) -> None:
        description = self.tr_text("2D layout editor for RC race tracks.\nInternal unit: metres.")
        QMessageBox.about(
            self,
            self.tr_text("About RC Track Designer"),
            f"RC Track Designer {__release_name__}\n\n{description}",
        )
