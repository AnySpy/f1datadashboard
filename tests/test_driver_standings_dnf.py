"""Tests for retired-driver display in the standings."""

import unittest
from unittest.mock import patch

from ViewModels.driverStandingsVM import DriverStandingsViewModel


class SignalStub:
    def connect(self, _callback):
        pass


class DriverStandingsDnfTests(unittest.TestCase):
    def setUp(self):
        self.dbhandler = self.enterContext(
            patch("ViewModels.driverStandingsVM.DBhandler")
        ).return_value
        self.dbhandler.getDriverName.side_effect = lambda driverCode, sessionID: (
            (driverCode,)
        )
        self.dbhandler.getLapPositions.return_value = {
            "VER": {"status": "Finished"},
            "LEC": {"status": "Retired"},
        }

        signals = type(
            "Signals",
            (),
            {
                "driverStandingsBlockChanged": SignalStub(),
                "finished_signal": SignalStub(),
            },
        )()
        playControlsVM = type("PlayControls", (), {"updatedTime": SignalStub()})()
        focusDriverVM = type("FocusDriver", (), {})()
        sessionSelectorVM = type("SessionSelector", (), {"currentSessionID": 1})()

        self.viewModel = DriverStandingsViewModel(
            playControlsVM,
            focusDriverVM,
            signals,
            sessionSelectorVM,
        )
        self.viewModel.currentLap = 3
        self.viewModel.currentTime = 20.0
        self.viewModel.currentLeaderStartLapTime = 20.0
        self.viewModel._DriverStandingsViewModel__driver_data = [
            [
                {
                    "driver": "VER",
                    "team": "Red Bull",
                    "lap_number": 3,
                    "position": 1,
                    "lap_start_time": 20.0,
                },
                {
                    "driver": "LEC",
                    "team": "Ferrari",
                    "lap_number": 2,
                    "position": 5,
                    "lap_start_time": 10.0,
                },
            ]
        ]

    def test_retired_driver_is_ranked_after_active_drivers_and_shows_dnf(self):
        self.viewModel.setStandingsData()

        retiredDriver = next(
            driver
            for driver in self.viewModel.standingsData
            if driver["driverCode"] == "LEC"
        )
        self.assertEqual(retiredDriver["position"], 2)
        self.assertEqual(retiredDriver["timeBehind"], "DNF")

    def test_driver_on_current_lap_keeps_time_gap(self):
        self.viewModel.setStandingsData()

        leader = next(
            driver
            for driver in self.viewModel.standingsData
            if driver["driverCode"] == "VER"
        )
        self.assertEqual(leader["timeBehind"], 0.0)

    def test_active_driver_on_earlier_lap_remains_in_standings(self):
        self.dbhandler.getLapPositions.return_value["SAR"] = {"status": "Lapped"}
        self.viewModel._DriverStandingsViewModel__driver_data[0].append(
            {
                "driver": "SAR",
                "team": "Williams",
                "lap_number": 2,
                "position": 12,
                "lap_start_time": 10.0,
            }
        )

        self.viewModel.setStandingsData()

        lappedDriver = next(
            driver
            for driver in self.viewModel.standingsData
            if driver["driverCode"] == "SAR"
        )
        self.assertEqual(lappedDriver["timeBehind"], "+1 LAP")

    def test_positions_are_unique_when_dnf_and_missing_positions_are_present(self):
        self.dbhandler.getLapPositions.return_value.update(
            {
                "OCO": {"status": "Retired"},
                "PIA": {"status": "Retired"},
            }
        )
        driverData = self.viewModel._DriverStandingsViewModel__driver_data[0]
        driverData.extend(
            [
                {
                    "driver": "GAS",
                    "team": "Alpine",
                    "lap_number": 3,
                    "position": 16,
                    "lap_start_time": 20.0,
                },
                {
                    "driver": "HAM",
                    "team": "Mercedes",
                    "lap_number": 3,
                    "position": 17,
                    "lap_start_time": 20.0,
                },
                {
                    "driver": "NOR",
                    "team": "McLaren",
                    "lap_number": 3,
                    "position": None,
                    "lap_start_time": 20.0,
                },
                {
                    "driver": "OCO",
                    "team": "Alpine",
                    "lap_number": 2,
                    "position": 16,
                    "lap_start_time": 10.0,
                },
                {
                    "driver": "PIA",
                    "team": "McLaren",
                    "lap_number": 2,
                    "position": 17,
                    "lap_start_time": 10.0,
                },
            ]
        )

        self.viewModel.setStandingsData()

        positions = [driver["position"] for driver in self.viewModel.standingsData]
        self.assertEqual(positions, list(range(1, len(positions) + 1)))
        self.assertEqual(
            [
                driver["timeBehind"]
                for driver in self.viewModel.standingsData
                if driver["driverCode"] in {"LEC", "OCO", "PIA"}
            ],
            ["DNF", "DNF", "DNF"],
        )

    def test_standings_refresh_when_non_leader_crosses_line(self):
        self.viewModel.clearData()
        self.viewModel._DriverStandingsViewModel__dataBlockLoaded(
            [
                {"driver": "VER", "lap_number": 1, "lap_start_time": 0.0},
                {"driver": "HAM", "lap_number": 1, "lap_start_time": 0.0},
                {"driver": "VER", "lap_number": 2, "lap_start_time": 90.0},
                {"driver": "HAM", "lap_number": 2, "lap_start_time": 92.0},
            ]
        )
        self.viewModel.currentLap = 2
        self.viewModel.currentLeaderStartLapTime = 90.0
        self.viewModel.currentLeaderEndLapTime = 180.0

        with patch.object(self.viewModel, "setStandingsData") as refreshStandings:
            self.viewModel._DriverStandingsViewModel__onClockUpdate(91.0)
            refreshStandings.reset_mock()

            self.viewModel._DriverStandingsViewModel__onClockUpdate(91.5)
            refreshStandings.assert_not_called()

            self.viewModel._DriverStandingsViewModel__onClockUpdate(92.1)
            refreshStandings.assert_called_once()


if __name__ == "__main__":
    unittest.main()
