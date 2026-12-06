import math
from bisect import bisect_right

import pandas as pd
from PySide6.QtCore import QObject, Signal

from Services.dbhandler import DBhandler
from ViewModels.raceSimulationVM import PlayControlsVM
from ViewModels.sessionSelectorVM import SessionSelectorVM


class WeatherVM(QObject):
    weatherChanged = Signal(str, str, str)

    def __init__(
        self,
        playControlsVM: PlayControlsVM,
        sessionSelectorVM: SessionSelectorVM,
    ):
        super().__init__()
        self.dbHandler = DBhandler()
        self.playControlsVM = playControlsVM
        self.sessionSelectorVM = sessionSelectorVM
        self.weatherTimes: list[float] = []
        self.weatherSamples: list[tuple[float | None, int | None]] = []
        self.activeWeatherIndex: int | None = None
        self.recordedRainfall: bool | None = None
        self.rainOverride: bool | None = None
        self.temperature = "--°C / --°F"
        self.currentWeather = ("Weather unavailable", "?", "--°C / --°F")

        self.sessionSelectorVM.currentSessionIDChanged.connect(self._onSessionChanged)
        self.playControlsVM.updatedTime.connect(self._onTimeChanged)
        if self.sessionSelectorVM.currentSessionID > 0:
            self._onSessionChanged(self.sessionSelectorVM.currentSessionID)

    def _onSessionChanged(self, sessionID: int) -> None:
        self.weatherTimes.clear()
        self.weatherSamples.clear()
        self.activeWeatherIndex = None
        self.recordedRainfall = None
        self.rainOverride = None
        self.temperature = "--°C / --°F"

        if sessionID <= 0:
            self._publishWeather()
            return

        samples = []
        for airTemp, rainfall, sampleTime in self.dbHandler.getWeatherSamples(sessionID):
            if sampleTime is None:
                continue
            elapsed = pd.to_timedelta(sampleTime, errors="coerce")
            if pd.isna(elapsed):
                continue
            samples.append(
                (elapsed.total_seconds(), airTemp, rainfall)
            )

        samples.sort(key=lambda sample: sample[0])
        self.weatherTimes = [sample[0] for sample in samples]
        self.weatherSamples = [
            (sample[1], sample[2]) for sample in samples
        ]
        self._onTimeChanged(self.playControlsVM.currentTime)

    def _onTimeChanged(self, currentTime: float) -> None:
        sampleIndex = bisect_right(self.weatherTimes, currentTime) - 1
        if sampleIndex == self.activeWeatherIndex:
            return
        self.activeWeatherIndex = sampleIndex

        if sampleIndex < 0:
            self.recordedRainfall = None
            self.temperature = "--°C / --°F"
        else:
            airTemp, rainfall = self.weatherSamples[sampleIndex]
            self.recordedRainfall = None if rainfall is None else bool(rainfall)
            self.temperature = "--°C / --°F"
            if airTemp is not None and math.isfinite(float(airTemp)):
                celsius = float(airTemp)
                fahrenheit = celsius * 9 / 5 + 32
                self.temperature = f"{celsius:.1f}°C / {fahrenheit:.1f}°F"
        self._publishWeather()

    def setRaining(self, isRaining: bool) -> None:
        """Override recorded rainfall for the simulated session."""
        self.rainOverride = isRaining
        self._publishWeather()

    def _publishWeather(self) -> None:
        isRaining = (
            self.rainOverride
            if self.rainOverride is not None
            else self.recordedRainfall
        )
        if isRaining is None:
            condition, icon = (
                ("Conditions unknown", "?")
                if self.temperature != "--°C / --°F"
                else ("Weather unavailable", "?")
            )
        elif isRaining:
            condition, icon = "Rainy", "☔"
        else:
            condition, icon = "Sunny", "☀"
        self._setWeather((condition, icon, self.temperature))

    def _setWeather(self, weather: tuple[str, str, str]) -> None:
        if weather == self.currentWeather:
            return
        self.currentWeather = weather
        self.weatherChanged.emit(*weather)
