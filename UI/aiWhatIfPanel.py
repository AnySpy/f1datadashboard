"""Interactive historical race strategy What-If Simulator."""

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QComboBox,
    QSpinBox,
    QPushButton,
    QPlainTextEdit,
)

from ML.pit_window import load_race_laps
from ML.strategy_what_if import (
    compare_pit_strategies,
    get_supported_compounds,
)
from ML.weather_strategy import get_weather_context


class AIWhatIfPanel(QWidget):
    """Compare a custom pit stop against an optimized baseline."""

    def __init__(self, session_id=0, parent=None):
        super().__init__(parent)
        self.session_id = 0
        self.laps = None
        self.total_laps = 0
        self.is_wet_race = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        title = QLabel("AI RACE STRATEGY WHAT-IF SIMULATOR")
        title.setObjectName("simTitle")
        layout.addWidget(title)

        subtitle = QLabel(
            "Compare custom pit stops using historical tyre-wear estimates"
        )
        subtitle.setObjectName("simSubtitle")
        layout.addWidget(subtitle)

        driver_row = QHBoxLayout()
        driver_row.addWidget(QLabel("Driver"))
        self.driver_picker = QComboBox()
        self.driver_picker.setMinimumWidth(95)
        driver_row.addWidget(self.driver_picker)

        self.previous_driver = QPushButton("<")
        self.next_driver = QPushButton(">")
        for button in (self.previous_driver, self.next_driver):
            button.setFixedWidth(32)
            driver_row.addWidget(button)

        driver_row.addStretch()
        layout.addLayout(driver_row)

        lap_row = QHBoxLayout()
        lap_row.addWidget(QLabel("Current lap"))
        self.current_lap = QSpinBox()
        self.current_lap.setRange(1, 1)
        lap_row.addWidget(self.current_lap)

        lap_row.addWidget(QLabel("Custom pit lap"))
        self.custom_pit_lap = QSpinBox()
        self.custom_pit_lap.setRange(2, 2)
        lap_row.addWidget(self.custom_pit_lap)

        lap_row.addStretch()
        layout.addLayout(lap_row)

        tyre_row = QHBoxLayout()
        tyre_row.addWidget(QLabel("Next tyres"))
        self.compound_picker = QComboBox()
        self.compound_picker.setMinimumWidth(110)
        tyre_row.addWidget(self.compound_picker)

        self.previous_compound = QPushButton("<")
        self.next_compound = QPushButton(">")
        for button in (
            self.previous_compound,
            self.next_compound,
        ):
            button.setFixedWidth(32)
            tyre_row.addWidget(button)

        tyre_row.addStretch()
        layout.addLayout(tyre_row)

        self.compare_button = QPushButton("Compare Strategies")
        layout.addWidget(self.compare_button)

        self.results = QPlainTextEdit()
        self.results.setObjectName("simResults")
        self.results.setReadOnly(True)
        self.results.setPlainText("Select a race to begin.")
        layout.addWidget(self.results, 1)

        footer = QLabel(
            "Historical simulation only. Costs are relative model "
            "estimates, not predicted finishing times or positions."
        )
        footer.setObjectName("simSubtitle")
        footer.setWordWrap(True)
        layout.addWidget(footer)

        self.setStyleSheet("""
            AIWhatIfPanel {
                background-color: #1e1e1e;
                color: #eeeeee;
            }
            QLabel {
                color: #eeeeee;
                font-size: 13px;
            }
            QLabel#simTitle {
                color: #50dfca;
                font-size: 19px;
                font-weight: bold;
            }
            QLabel#simSubtitle {
                color: #a0a0b0;
                font-size: 12px;
            }
            QPlainTextEdit#simResults {
                background-color: #252533;
                color: #eeeeee;
                border: none;
                border-radius: 8px;
                padding: 12px;
                font-size: 13px;
            }
            QComboBox, QSpinBox {
                background-color: #292936;
                color: white;
                border: 1px solid #45455c;
                border-radius: 5px;
                padding: 6px;
            }
            QPushButton {
                background-color: #168e85;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 8px 12px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #20a99e;
            }
            QPushButton:disabled {
                background-color: #45455c;
            }
        """)

        self.previous_driver.clicked.connect(
            lambda: self._cycle(self.driver_picker, -1)
        )
        self.next_driver.clicked.connect(lambda: self._cycle(self.driver_picker, 1))
        self.previous_compound.clicked.connect(
            lambda: self._cycle(self.compound_picker, -1)
        )
        self.next_compound.clicked.connect(lambda: self._cycle(self.compound_picker, 1))
        self.driver_picker.currentTextChanged.connect(self._update_driver)
        self.current_lap.valueChanged.connect(self._update_pit_range)
        self.compare_button.clicked.connect(self.compare)

        self.set_session(session_id)

    def _cycle(self, picker, direction):
        count = picker.count()
        if count:
            picker.setCurrentIndex((picker.currentIndex() + direction) % count)

    def _set_wet_mode(self):
        self.compare_button.setText("Show Weather Context")
        self.custom_pit_lap.setEnabled(False)
        self.compound_picker.setEnabled(False)
        self.previous_compound.setEnabled(False)
        self.next_compound.setEnabled(False)

    def _set_dry_mode(self):
        self.compare_button.setText("Compare Strategies")
        self.custom_pit_lap.setEnabled(True)
        self.compound_picker.setEnabled(True)
        self.previous_compound.setEnabled(True)
        self.next_compound.setEnabled(True)

    def set_session(self, session_id):
        """Load drivers and available compounds for a race."""
        self.session_id = int(session_id or 0)
        self.laps = None
        self.total_laps = 0
        self.is_wet_race = False
        self.compare_button.setEnabled(False)
        self.driver_picker.clear()
        self.compound_picker.clear()

        if not self.session_id:
            self.results.setPlainText("Select a race to begin.")
            return

        try:
            laps = load_race_laps(self.session_id)

            self.laps = laps
            self.total_laps = int(laps["total_laps"].iloc[0])
            self.is_wet_race = bool(laps.attrs.get("any_rainfall"))

            drivers = sorted(laps["driver"].dropna().astype(str).unique())
            self.driver_picker.addItems(drivers)

            if self.is_wet_race:
                self._set_wet_mode()
                self.compare_button.setEnabled(bool(drivers))
                self._update_driver()
                self.results.setPlainText(
                    "Wet or changeable race detected.\n\n"
                    "Choose a driver and lap, then click Show Weather Context "
                    "to view historical conditions and tyre usage.\n\n"
                    "Precise wet-race pit time comparisons are disabled because "
                    "the wet-weather pace model is still experimental."
                )
            else:
                compounds = get_supported_compounds(self.session_id)

                if not compounds:
                    raise ValueError("No supported dry tyre compounds for this race.")

                self._set_dry_mode()
                self.compound_picker.addItems(list(compounds))
                self.compare_button.setEnabled(bool(drivers) and self.total_laps > 2)
                self._update_driver()

                self.results.setPlainText(
                    "Choose a driver, current lap, pit lap and "
                    "tyres. Then click Compare Strategies."
                )

        except Exception as exc:
            self.laps = None
            self.results.setPlainText(f"Unable to load simulator: {exc}")

    def _update_driver(self, _text=None):
        if self.laps is None:
            return

        driver = self.driver_picker.currentText()
        rows = self.laps[self.laps["driver"] == driver]

        if rows.empty:
            self.compare_button.setEnabled(False)
            return

        if self.is_wet_race:
            maximum = int(rows["lap_number"].max())
        else:
            maximum = min(
                int(rows["lap_number"].max()),
                self.total_laps - 2,
            )

        self.current_lap.setRange(1, max(1, maximum))
        self.current_lap.setValue(min(5, max(1, maximum)))
        self._update_pit_range()

    def _update_pit_range(self, _value=None):
        if self.is_wet_race:
            return

        if self.total_laps < 3:
            return

        minimum = self.current_lap.value() + 1
        maximum = self.total_laps - 1
        self.custom_pit_lap.setRange(minimum, maximum)
        self.custom_pit_lap.setValue(
            min(maximum, max(minimum, self.current_lap.value() + 8))
        )

    def _show_weather_context(self):
        context = get_weather_context(
            session_id=self.session_id,
            driver=self.driver_picker.currentText(),
            current_lap=self.current_lap.value(),
        )

        observed = context.get("observed_tyres", {})
        if observed:
            ordered = sorted(observed.items(), key=lambda item: (-item[1], item[0]))
            observed_text = "\n".join(
                f"  {compound}: {count} driver(s)"
                for compound, count in ordered
            )
            most_common = ordered[0][0]
        else:
            observed_text = "  No tyre observations available"
            most_common = None

        if not context.get("weather_available"):
            guidance = (
                "Historical weather data was not available close enough to this lap."
            )
        else:
            rainfall = context.get("rainfall", 0)
            if rainfall and rainfall > 0:
                if most_common in {"INTERMEDIATE", "WET"}:
                    guidance = (
                        f"Historical signal: active rain was recorded and "
                        f"{most_common} was the most common tyre choice at this lap."
                    )
                else:
                    guidance = (
                        "Historical signal: active rain was recorded, but tyre usage "
                        "was mixed across the field."
                    )
            else:
                if most_common in {"INTERMEDIATE", "WET"}:
                    guidance = (
                        "No active rain was recorded near this lap, but wet-weather "
                        "tyres were still in use, so the track may have remained damp."
                    )
                else:
                    guidance = (
                        "No active rain was recorded near this lap. Conditions may "
                        "have been drying or simply mixed."
                    )

        output = (
            "WET RACE WEATHER CONTEXT\n"
            f"Driver: {context['driver']}\n"
            f"Lap: {context['lap']}\n"
            f"Current compound: {context['current_compound']}\n\n"
            "NEAREST WEATHER SAMPLE\n"
            f"Track temperature: {context.get('track_temp', 'N/A')} °C\n"
            f"Air temperature: {context.get('air_temp', 'N/A')} °C\n"
            f"Humidity: {context.get('humidity', 'N/A')}%\n"
            f"Rainfall flag: {context.get('rainfall', 'N/A')}\n"
            f"Sample difference: {context.get('weather_time_difference', 'N/A')} s\n"
            f"Conditions: {context.get('conditions', 'Unavailable')}\n\n"
            "TYRES OBSERVED ON THIS LAP\n"
            f"{observed_text}\n\n"
            "HISTORICAL GUIDANCE\n"
            f"{guidance}\n\n"
            "NOTE\n"
            "Wet-race strategy optimization is currently descriptive only. "
            "Exact pit-stop time comparisons remain disabled because the "
            "wet-weather performance model is not yet reliable enough."
        )

        self.results.setPlainText(output)

    def compare(self):
        try:
            if self.is_wet_race:
                self._show_weather_context()
                return

            result = compare_pit_strategies(
                session_id=self.session_id,
                driver=self.driver_picker.currentText(),
                current_lap=self.current_lap.value(),
                custom_pit_lap=self.custom_pit_lap.value(),
                custom_compound=self.compound_picker.currentText(),
            )

            def plan_text(plan):
                if not plan:
                    return "No additional stops"
                return "\n".join(
                    f"  Lap {stop['pit_lap']}: {stop['compound']}" for stop in plan
                )

            output = (
                f"DRIVER: {result['driver']}\n"
                f"CURRENT LAP: {result['current_lap']}\n\n"
                "OPTIMIZED STRATEGY\n"
                f"{plan_text(result['baseline_plan'])}\n\n"
                "YOUR CUSTOM STRATEGY\n"
                f"{plan_text(result['custom_plan'])}\n\n"
                "ESTIMATED TIME DIFFERENCE\n"
                f"+{result['estimated_extra_seconds']:.2f} seconds\n\n"
                f"Baseline model cost: "
                f"{result['baseline_model_cost']:.2f} s\n"
                f"Custom model cost: "
                f"{result['custom_model_cost']:.2f} s\n"
                f"Pit stop loss estimate: "
                f"{result['pit_loss_seconds']:.2f} s\n\n"
                f"{result['description']}"
            )
            self.results.setPlainText(output)

        except Exception as exc:
            self.results.setPlainText(f"Simulation unavailable: {exc}")