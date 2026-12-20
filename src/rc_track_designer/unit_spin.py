"""Qt spin box whose numeric API stays in the original metric unit."""

from PySide6.QtCore import QLocale
from PySide6.QtGui import QValidator
from PySide6.QtWidgets import QDoubleSpinBox

from .units import convert, display_unit


class UnitSpinBox(QDoubleSpinBox):
    def __init__(self, value, minimum, maximum, system="metric", metric="m",
                 imperial="ft"):
        self.system = system
        self.metric_unit = metric
        self.imperial_unit = imperial
        self._display_decimals = 2
        super().__init__()
        super().setDecimals(15)
        self.setKeyboardTracking(False)
        self.setRange(minimum, maximum)
        self.setValue(value)
        self.refresh_units()

    def setDecimals(self, decimals):
        self._display_decimals = decimals
        self.refresh_units()

    def setSuffix(self, suffix):
        self.metric_unit = suffix.strip()
        self.refresh_units()

    def refresh_units(self, system=None, imperial=None):
        if system is not None:
            self.system = system
        if imperial is not None:
            self.imperial_unit = imperial
        # Refresh the visible text without reinterpreting a rounded value.
        blocked = self.blockSignals(True)
        super().setSuffix(f" {self.unit}")
        self.lineEdit().setText(self.textFromValue(self.value()) + self.suffix())
        self.lineEdit().setModified(False)
        self.blockSignals(blocked)

    def set_language(self, language):
        locale = QLocale("de_DE" if language == "de" else "en_US")
        locale.setNumberOptions(QLocale.NumberOption.OmitGroupSeparator
                                | QLocale.NumberOption.RejectGroupSeparator)
        self.setLocale(locale)
        self.refresh_units()

    @property
    def unit(self):
        return display_unit(self.system, self.metric_unit, self.imperial_unit)

    def textFromValue(self, value):
        decimals = self._display_decimals if self.system != "imperial" else 2
        return self.locale().toString(convert(value, self.metric_unit, self.unit),
                                      "f", decimals)

    def valueFromText(self, text):
        current = self.value()
        raw = text.removesuffix(self.suffix()).strip()
        if raw == self.textFromValue(current):
            return current
        number, ok = self.locale().toDouble(raw)
        return convert(number, self.unit, self.metric_unit) if ok else current

    def validate(self, text, position):
        raw = text.removesuffix(self.suffix()).strip()
        number, ok = self.locale().toDouble(raw)
        if ok and self.textFromValue(self.value()) == raw:
            state = QValidator.State.Acceptable
        elif ok and (self.minimum() <= convert(number, self.unit, self.metric_unit)
                     <= self.maximum()):
            state = QValidator.State.Acceptable
        else:
            state = QValidator.State.Intermediate
        return state, text, position
