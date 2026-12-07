from __future__ import annotations
from bisect import bisect_right
import sys
from typing import TYPE_CHECKING
from PySide6.QtCore import QObject, Signal, QThreadPool, QRunnable
from Services.dbhandler import DBhandler


if TYPE_CHECKING:
    from ViewModels.raceSimulationVM import PlayControlsVM
    from ViewModels.sessionSelectorVM import SessionSelectorVM

"""
OUTLINE: 
    - load needed driver data to the standings VM (not all of the data in telemetry is needed for the vm)
    - might need a buffer to only load the next ~10 min of data for faster load times. I think I might have to make a buffer loader for the sim graph.
    - Focused driver will load more data for specified driver and it will have to calculate a few values

TODO:
    - set up sections within the lap at the end of each section update driver standings
        - caluculate time away from driver ahead by taking current distance away from driver ahead / current speed
    - get rid of old functions
"""

greenColor = "\033[92m"
resetColor = "\033[0m"
redColor = "\033[91m"
MAX_POSITION_INTERPOLATION_GAP = 1.0
INTERPOLATED_TELEMETRY_FIELDS = (
    "x_pos",
    "y_pos",
    "speed",
    "rpm",
    "throttle",
    "distance_to_driver_ahead",
)


class BlockLoaderWorkerSignals(QObject):
    __allBlocksLoaded = Signal(bool)

    @property
    def finished_signal(self):
        return self.__allBlocksLoaded

    __driverStandingsBlockLoaded = Signal(list)

    @property
    def driverStandingsBlockChanged(self):
        return self.__driverStandingsBlockLoaded

    __driverTelemBlockLoaded = Signal(list)

    @property
    def driverTelemBlockChanged(self):
        return self.__driverTelemBlockLoaded

    __currentAvailablePlaybackLoaded = Signal(float)

    @property
    def currentAvailablePlaybackChanged(self):
        return self.__currentAvailablePlaybackLoaded


class BlockLoader(QRunnable):
    """_Object that loads the data from the db into memory_

    Args:
        QRunnable: _this is the super class from pyside6 to start worker threads_
    """

    def __init__(self, sessionID: int, signals: BlockLoaderWorkerSignals):
        super().__init__()
        self.signals = signals
        self.thread_pool = QThreadPool.globalInstance()
        self.sessionID = sessionID

    def run(self):
        """
        _this function is the runnable on init. that loads the data into memory_
        """
        # handler here so its connection belongs to the pool thread running us.
        dbHandler = DBhandler()
        # get total rows in db for session: (telem, laps)
        focusDriverEndFlag: bool = False
        driverStandingsEndFlag: bool = False
        self.lastLoadedLap: int = 0
        self.lastLoadedTime: float = 0.0
        try:
            # while at least 1 data block is still loading keep running
            while (not focusDriverEndFlag) or (not driverStandingsEndFlag):
                if not driverStandingsEndFlag:
                    lapData, self.lastLoadedLap, driverStandingsEndFlag = (
                        dbHandler.getLapsDataBlock(
                            attributeList=[
                                "driver",
                                "team",
                                "lap_number",
                                "compound",
                                "tyre_life",
                                "position",
                                "lap_start_time",
                                "lap_end_time",
                            ],
                            sessionID=self.sessionID,
                            lastLoadedLap=self.lastLoadedLap,
                        )
                    )
                    if lapData:
                        self.signals.driverStandingsBlockChanged.emit(lapData)

                if not focusDriverEndFlag:
                    driverTelem, self.lastLoadedTime, focusDriverEndFlag = (
                        dbHandler.getTelemetryDataBlock(
                            attributeList=[
                                "driver_code",
                                "session_time",
                                "x_pos",
                                "y_pos",
                                "distance_to_driver_ahead",
                                "gear",
                                "throttle",
                                "brake",
                                "drs",
                                "speed",
                                "rpm",
                            ],
                            sessionID=self.sessionID,
                            lastLoadedTime=self.lastLoadedTime,
                        )
                    )
                    if driverTelem:
                        self.signals.driverTelemBlockChanged.emit(driverTelem)

                    self.signals.currentAvailablePlaybackChanged.emit(
                        self.lastLoadedTime
                    )
        finally:
            self.signals.finished_signal.emit(True)
            dbHandler.close()


class FocusDriverVM(QObject):
    """_summary_

    Args:
        QObject: _pyside6 super class that gives access to signals_

    Returns:
        _type_: _description_
    """

    # signal to update main UI data
    __currentDataLoaded = Signal(list)

    @property
    def currentDataChanged(self):
        return self.__currentDataLoaded

    # signal to show new drivers
    __currentFocusedDriversLoaded = Signal(set[str])

    @property
    def currentFocusedDriversChanged(self):
        return self.__currentFocusedDriversLoaded

    def __init__(
        self,
        signals: BlockLoaderWorkerSignals,
        playControlsVM: PlayControlsVM,
        sessionSelectorVM: SessionSelectorVM,
    ):
        super().__init__()
        self.dbHandler = DBhandler()
        self.sessionSelectorVM = sessionSelectorVM
        self.focusedDrivers: set[str] = set()
        # NOTE: review this 
        self.currentData: list[dict] = []
        self.sessionData: list[list[dict]] = []
        # formatting the data for easy reading NOTE: review this
        self.telemetryTimesByDriver: dict[str, list[float]] = {}
        self.telemetryByDriver: dict[str, list[dict]] = {}
        self.lapStartsByDriver: dict[str, list[float]] = {}
        self.lapEndsByDriver: dict[str, list[float | None]] = {}
        self.lapEndTimesByDriver: dict[str, list[float]] = {}
        self.fastestLapPrefixByDriver: dict[str, list[float]] = {}

        self.dataBlockSignals = signals
        self.dataBlockSignals.driverTelemBlockChanged.connect(self.__dataBlockLoaded)
        # NOTE: remove this by release day
        self.dataBlockSignals.finished_signal.connect(self.printLogger)
        self.lastUpdateTime: float = 0.00
        self.currentTime: float = 0.00
        # connect the playcontrolsVM to run the __clockTick function
        playControlsVM.updatedTime.connect(self.__clockTick)
        # this is to smooth the animations to 30 frames a second
        self.clockLimiter: float = 1 / 30
        self.sessionSelectorVM.currentSessionIDChanged.connect(
            self.__onSessionChanged
        )

    def clearData(self):
        """_clear data held in local vars_
        """
        self.currentData.clear()
        self.focusedDrivers.clear()
        self.sessionData.clear()
        self.telemetryTimesByDriver.clear()
        self.telemetryByDriver.clear()
        self.lastUpdateTime = 0.00
        self.currentTime = 0.00
        self.currentDataChanged.emit(self.currentData)

    def __onSessionChanged(self, sessionID: int) -> None:
        self.lapStartsByDriver.clear()
        self.lapEndsByDriver.clear()
        self.lapEndTimesByDriver.clear()
        self.fastestLapPrefixByDriver.clear()
        if sessionID <= 0:
            return

        completedLapsByDriver: dict[str, list[tuple[float, float]]] = {}
        for driverCode, lapTime, lapStart, lapEnd in (
            self.dbHandler.getDriverLapData(sessionID)
        ):
            driverCode = driverCode.strip().upper()
            if lapStart is not None:
                self.lapStartsByDriver.setdefault(driverCode, []).append(lapStart)
                self.lapEndsByDriver.setdefault(driverCode, []).append(lapEnd)
            if lapTime is not None and lapEnd is not None:
                completedLapsByDriver.setdefault(driverCode, []).append(
                    (lapEnd, lapTime)
                )

        for driverCode, lapTimes in completedLapsByDriver.items():
            lapTimes.sort()
            bestTime = float("inf")
            for lapEnd, lapTime in lapTimes:
                bestTime = min(bestTime, lapTime)
                self.lapEndTimesByDriver.setdefault(driverCode, []).append(lapEnd)
                self.fastestLapPrefixByDriver.setdefault(driverCode, []).append(
                    bestTime
                )

    def __clockTick(self, currentTime: float):
        """_helper function to update the data being sent to the UI_

        Args:
            currentTime (float): _playbackVM's current time value_
        """
        self.currentTime = currentTime
        if len(self.focusedDrivers) > 0:
            if (currentTime < self.lastUpdateTime - self.clockLimiter) or (
                currentTime > (self.lastUpdateTime + self.clockLimiter)
            ):
                # if there is a notable difference in time then update currentData
                self.updateCurrentData(currentTime= currentTime)


    # NOTE: remove this before final release 
    def printLogger(self):
        """
        _helper function to debug the data block loader_
        """
        print(f"data block loaded new data into session data for focusDriverVM, length of data: {sys.getsizeof(self.sessionData)}")

    def __dataBlockLoaded(self, newData: list):
        """_helper function that runs when signal is emitted from the thread, it adds the data block to respective variables_

        Args:
            newData (list): _new data from db_
        """
        self.sessionData.append(newData)
        for sample in newData:
            driverCode = sample.get("driver_code")
            sampleTime = sample.get("session_time")
            if driverCode is None or not isinstance(sampleTime, (int, float)):
                continue

            driverCode = str(driverCode).strip().upper()
            if not driverCode:
                continue
            self.telemetryTimesByDriver.setdefault(driverCode, []).append(
                float(sampleTime)
            )
            self.telemetryByDriver.setdefault(driverCode, []).append(sample)
        if self.focusedDrivers:
            self.updateCurrentData(self.currentTime)
        return

    def getDriverPositionsAtTime(self, currentTime: float) -> dict[str, dict]:
        """Return each driver's position at this time, interpolated when possible."""
        positions = {}
        for driverCode in self.telemetryTimesByDriver:
            sample = self._driverTelemetryAtTime(driverCode, currentTime)
            if sample is not None:
                positions[driverCode] = sample
        return positions

    def _driverTelemetryAtTime(self, driverCode: str, currentTime: float) -> dict | None:
        """_summary_

        Args:
            driverCode (str): _description_
            currentTime (float): _description_

        Returns:
            dict | None: _description_
        """
        targetDriver = driverCode.strip().upper()
        sampleTimes = self.telemetryTimesByDriver.get(targetDriver)
        if not sampleTimes:
            return None

        sampleIndex = bisect_right(sampleTimes, currentTime) - 1
        if sampleIndex < 0:
            return None

        samples = self.telemetryByDriver[targetDriver]
        previous = samples[sampleIndex]
        if previous.get("x_pos") == 0 and previous.get("y_pos") == 0:
            return None

        nextIndex = sampleIndex + 1
        if nextIndex >= len(samples):
            return previous

        previousTime = sampleTimes[sampleIndex]
        timeGap = sampleTimes[nextIndex] - previousTime
        if (
            timeGap <= 0
            or timeGap > MAX_POSITION_INTERPOLATION_GAP
            or currentTime == previousTime
        ):
            return previous

        fraction = (currentTime - previousTime) / timeGap
        interpolated = previous.copy()
        interpolated["session_time"] = currentTime
        nextSample = samples[nextIndex]
        if nextSample.get("x_pos") == 0 and nextSample.get("y_pos") == 0:
            return previous
        for field in INTERPOLATED_TELEMETRY_FIELDS:
            previousValue = previous.get(field)
            nextValue = nextSample.get(field)
            if isinstance(previousValue, (int, float)) and isinstance(
                nextValue, (int, float)
            ):
                interpolated[field] = previousValue + fraction * (
                    nextValue - previousValue
                )

        return interpolated

    def updateCurrentData(self, currentTime):
        """_update the current data the new data_

        Args:
            currentTime (_type_): _description_
        """
        self.currentData.clear()
        for driverCode in self.focusedDrivers:
            driverData = self.searchDriverTelemetry(
                time=currentTime,
                driverCode=driverCode,
            )
            if driverData is not None:
                driverKey = driverCode.strip().upper()
                driverData = dict(driverData)
                driverData["fastest_lap_seconds"] = self._fastestLapAtTime(
                    driverKey, currentTime
                )
                driverData["current_lap_seconds"] = self._currentLapTime(
                    driverKey, currentTime
                )
                self.currentData.append(driverData)
        self.lastUpdateTime = currentTime
        self.currentDataChanged.emit(self.currentData)

    def _currentLapTime(self, driverCode: str, currentTime: float) -> float | None:
        lapStarts = self.lapStartsByDriver.get(driverCode)
        if not lapStarts:
            return None

        lapIndex = bisect_right(lapStarts, currentTime) - 1
        if lapIndex < 0:
            return None

        lapEnd = self.lapEndsByDriver[driverCode][lapIndex]
        if lapEnd is not None and currentTime >= lapEnd:
            return None
        return max(0.0, currentTime - lapStarts[lapIndex])

    def _fastestLapAtTime(
        self, driverCode: str, currentTime: float
    ) -> float | None:
        lapEndTimes = self.lapEndTimesByDriver.get(driverCode)
        if not lapEndTimes:
            return None

        lapIndex = bisect_right(lapEndTimes, currentTime) - 1
        if lapIndex < 0:
            return None
        return self.fastestLapPrefixByDriver[driverCode][lapIndex]

    def searchDriverTelemetry(self, time: float, driverCode: str) -> dict | None:
        """reroute this function to the helper function _driverTelemetryAtTime"""
        return self._driverTelemetryAtTime(driverCode, time)

    def toggleFocusDriver(self, driverToToggle: str) -> bool:
        """
        _allow user to select up to 2 focused drivers_
        """
        if driverToToggle in self.focusedDrivers:
            # driver is in set remove from set
            self.focusedDrivers.remove(driverToToggle)
            self.updateCurrentData(self.currentTime)
            return False
        else:
            # if not in focused drivers attempt to add
            if len(self.focusedDrivers) == 2:
                # set is full
                return False
            # add driver to set
            self.focusedDrivers.add(driverToToggle)
            self.updateCurrentData(self.currentTime)
            return True


# need to get this to update before we can update the focus driver ui
class DriverStandingsViewModel(QObject):
    """
        _data processing object that controls the data flow from db to view_

        TODO:
        - comment functions and move complex areas to functions
    """

    __standings_loaded = Signal(list)
    __focused_driver_loaded = Signal(dict)

    @property
    def standings_changed(self):
        return self.__standings_loaded

    @property
    def focused_driver_changed(self):
        return self.__focused_driver_loaded

    @property
    def lapProgress(self) -> str:
        return f"{self.currentLap} / {self.totalLaps}"

    def __init__(
        self,
        playControlsVM: PlayControlsVM,
        focusDriverVM: FocusDriverVM,
        signals: BlockLoaderWorkerSignals,
        sessionSelectorVM: SessionSelectorVM,
    ):
        super().__init__()
        self.dbhandler = DBhandler()
        self.__driver_data: list = []
        self.__driverLapStartsByDriver: dict[str, list[tuple[float, int]]] = {}
        self.__driverLapStateAtCurrentTime: dict[str, int | None] = {}
        self.sessionSelectorVM = sessionSelectorVM

        self.focusDriverVM = focusDriverVM
        self.dataBlockSignals = signals
        self.dataBlockSignals.driverStandingsBlockChanged.connect(
            self.__dataBlockLoaded
        )
        self.dataBlockSignals.finished_signal.connect(self.printLogger)

        playControlsVM.updatedTime.connect(self.__onClockUpdate)
        # initialize the standing data to be empty this is what the UI will use for updating
        # [position]{"driver code", "team", "time behind leader"}
        self.standingsData: list = []
        self.numDriver: int = 0
        self.currentLeaderEndLapTime: float = 0.00
        self.currentLeaderStartLapTime: float = 0.00
        self.currentLap: int = 0
        self.totalLaps: int = 0
        self.currentTime: float = 0.0
        # session ID
        self.__driverResultSessionID: int | None = None
        # final check
        self.__driverStatuses: dict[str, str | None] = {}
        self.sessionSelectorVM.currentSessionIDChanged.connect(
            self.__onSessionChanged
        )
        
    def clearData(self):
        """
        _helper function to clear out previously allocated memory_
        """
        self.__driver_data.clear()
        self.__driverLapStartsByDriver.clear()
        self.__driverLapStateAtCurrentTime.clear()
        self.standingsData.clear()
        self.numDriver = 0
        self.currentLeaderEndLapTime = 0.00
        self.currentLeaderStartLapTime = 0.00
        self.currentLap = 0
        self.currentTime = 0.0
        self.__driverResultSessionID = None
        self.__driverStatuses.clear()

    def __onSessionChanged(self, sessionID: int) -> None:
        self.currentLap = 0
        if sessionID <= 0:
            self.totalLaps = 0
            return

        sessionData = self.dbhandler.getDataFromTable(
            tableName="sessions",
            searchBy="first_entry",
            searchData=sessionID,
            attributeNameTuple=("total_laps",),
            sessionID=sessionID,
        )
        self.totalLaps = (
            int(sessionData[0])
            if sessionData is not None and sessionData[0] is not None
            else 0
        )

    def __onClockUpdate(self, newTime: float):
        """_clock tick update helper function_

        Args:
            newTime (float): _playbackVMs current time_
        """
        self.currentTime = newTime
        driverLapState = self.__driverLapStateAtTime(newTime)
        driverCrossedLine = driverLapState != self.__driverLapStateAtCurrentTime
        self.__driverLapStateAtCurrentTime = driverLapState

        shouldRefreshStandings = driverCrossedLine and self.currentLap > 0
        leaderLapChanged = (
            self.currentLap == 0
            or newTime < self.currentLeaderStartLapTime
            or newTime > self.currentLeaderEndLapTime
        )
        if leaderLapChanged:
            currentLap = self.searchCurrentLap(newTime)
            if currentLap is not None:
                (
                    self.currentLap,
                    self.currentLeaderStartLapTime,
                    self.currentLeaderEndLapTime,
                ) = currentLap
                shouldRefreshStandings = True

        if shouldRefreshStandings:
            self.setStandingsData()
            self.standings_changed.emit(self.standingsData)
        return

    def __driverLapStateAtTime(self, currentTime: float) -> dict[str, int | None]:
        """Return the latest started lap for each driver at the given time."""
        driverLapState = {}
        for driverCode, lapStarts in self.__driverLapStartsByDriver.items():
            lapIndex = bisect_right(lapStarts, (currentTime, float("inf"))) - 1
            driverLapState[driverCode] = (
                lapStarts[lapIndex][1] if lapIndex >= 0 else None
            )
        return driverLapState
    
    def setStandingsData(self):
        """_format the standings data and pass it to the front end_
        """
        rowsByDriver: dict[str, list[dict]] = {}
        for block in self.__driver_data:
            for row in block:
                driverCode = row.get("driver")
                if driverCode is not None:
                    rowsByDriver.setdefault(driverCode, []).append(row)

        sessionID = self.sessionSelectorVM.currentSessionID
        if self.__driverResultSessionID != sessionID:
            driverResults = self.dbhandler.getLapPositions(sessionID)
            self.__driverStatuses = {
                driverCode: result.get("status")
                for driverCode, result in driverResults.items()
            }
            self.__driverResultSessionID = sessionID

        driversOnLap: list[dict] = []
        dnfDrivers: set[str] = set()
        for driverCode, driverRows in rowsByDriver.items():
            availableRows = [
                row
                for row in driverRows
                if isinstance(row.get("lap_start_time"), (int, float))
                and row["lap_start_time"] <= self.currentTime
            ]
            if availableRows:
                currentRow = max(
                    availableRows,
                    key=lambda row: (
                        row["lap_start_time"],
                        row.get("lap_number", 0),
                    ),
                )
            else:
                currentRow = min(
                    driverRows,
                    key=lambda row: (
                        row.get("lap_start_time")
                        if isinstance(row.get("lap_start_time"), (int, float))
                        else float("inf"),
                        row.get("lap_number", 0),
                    ),
                )
                currentRow = {**currentRow, "_not_started": True}

            isDnf = (
                self.__driverStatuses.get(driverCode) == "Retired"
                and not currentRow.get("_not_started", False)
                and currentRow.get("lap_number", 0) < self.currentLap
            )
            driversOnLap.append({**currentRow, "_is_dnf": isDnf})
            if isDnf:
                dnfDrivers.add(driverCode)

        driversOnLap.sort(
            key=lambda row: (
                row.get("_is_dnf", False),
                row.get("position") is None,
                row.get("position")
                if row.get("position") is not None
                else float("inf"),
            )
        )
        # clear standings data
        self.standingsData = []
        
        for position, row in enumerate(driversOnLap, start=1):
            driverCode = row.get("driver")
            nameRow = self.dbhandler.getDriverName(
                driverCode=driverCode,
                sessionID=self.sessionSelectorVM.currentSessionID,
            )
            driverName = nameRow[0] if nameRow else driverCode
            positionDifference = self.calculatePositionDifference(
                driverCode, position
            )
            lapDeficit = self.currentLap - row.get("lap_number", self.currentLap)
            if row.get("_not_started", False):
                timeBehind = "--"
            elif driverCode in dnfDrivers:
                timeBehind = "DNF"
            elif lapDeficit > 0:
                timeBehind = (
                    f"+{lapDeficit} LAP"
                    if lapDeficit == 1
                    else f"+{lapDeficit} LAPS"
                )
            else:
                lapStartTime = row.get("lap_start_time")
                timeBehind = (
                    lapStartTime - self.currentLeaderStartLapTime
                    if lapStartTime is not None
                    else None
                )
            self.standingsData.append(
                {
                    "position": position,
                    "positionDifference": positionDifference,
                    "driverCode": driverCode,
                    "driverName": driverName,
                    "team": row.get("team"),
                    "timeBehind": timeBehind,
                }
            )

    def searchCurrentLap(self, time: float) -> tuple[int, float, float] | None:
        """_search for current lap of leading driver based on time given_
        Args:
            time (float): _current playback time_

        """
        for block in self.__driver_data:
            for lap in block:
                lapStart = lap.get("lap_start_time")
                lapEnd = lap.get("lap_end_time")
                if (
                    lap.get("position") == 1
                    and lapStart is not None
                    and lapEnd is not None
                    and lapStart <= time < lapEnd
                ):
                    return lap["lap_number"], lapStart, lapEnd

        print(
            f"{redColor} lap could not be found: either no more updates or buffer is not finished loading {resetColor}"
        )
        return None

    def printLogger(self):
        """
        _helper function to debug data block loader_
        """
        print(
            f"data block loaded new data into session data for DriverStandingsVM, length: {sys.getsizeof(self.__driver_data)}"
        )
        for i in self.__driver_data:
            print(i[0])
        # print(f"{self.__driver_data}")

    def __dataBlockLoaded(self, newData: list):
        """_this loads the data block into the list as a whole block not as an individual level_

        Args:
            newData (list): _data block to be appended_
        """
        self.__driver_data.append(newData)
        for row in newData:
            driverCode = row.get("driver")
            lapNumber = row.get("lap_number")
            lapStartTime = row.get("lap_start_time")
            if (
                driverCode is None
                or not isinstance(lapNumber, int)
                or not isinstance(lapStartTime, (int, float))
            ):
                continue

            lapStarts = self.__driverLapStartsByDriver.setdefault(driverCode, [])
            lapStart = (float(lapStartTime), lapNumber)
            lapIndex = bisect_right(lapStarts, lapStart)
            if lapIndex == 0 or lapStarts[lapIndex - 1] != lapStart:
                lapStarts.insert(lapIndex, lapStart)
        return

    def onDriverToggled(self, driverCode: str) -> bool:
        driverAdded: bool = self.focusDriverVM.toggleFocusDriver(driverCode)
        return driverAdded

    def getFocusDrivers(self) -> set:
        return self.focusDriverVM.focusedDrivers

    def calculatePositionDifference(self, driverCode: str, currentPosition: int) -> int:
        for block in self.__driver_data:
            for row in block:
                if row.get("driver") == driverCode and row.get("lap_number") == 1:
                    startingPosition = row.get("position")
                    if startingPosition is not None:
                        return startingPosition - currentPosition

        return 0
