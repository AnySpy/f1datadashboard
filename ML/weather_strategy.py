
"""Historical weather and tyre observations for the What-If Simulator."""

import sqlite3
from collections import Counter
from pprint import pprint

import pandas as pd

from Services.dbhandler import DB_PATH


def get_weather_context(session_id, driver, current_lap, db_path=DB_PATH):
    """Return historical weather and tyre usage at a selected race lap."""

    with sqlite3.connect(db_path) as conn:
        lap = conn.execute(
            """
            SELECT lap_end_time, compound
            FROM laps
            WHERE session_id = ?
              AND driver = ?
              AND lap_number = ?
            """,
            (int(session_id), driver.upper(), int(current_lap)),
        ).fetchone()

        weather = conn.execute(
            """
            SELECT sample_time, track_temp, air_temp,
                   humidity, rainfall
            FROM weather
            WHERE session_id = ?
              AND sample_time IS NOT NULL
            """,
            (int(session_id),),
        ).fetchall()

        compounds = conn.execute(
            """
            SELECT compound
            FROM laps
            WHERE session_id = ?
              AND lap_number = ?
            """,
            (int(session_id), int(current_lap)),
        ).fetchall()

    if lap is None or lap[0] is None:
        raise ValueError("Lap timing is unavailable.")

    lap_seconds = float(lap[0])
    observations = []

    for sample_time, track_temp, air_temp, humidity, rainfall in weather:
        seconds = pd.to_timedelta(
            sample_time, errors="coerce"
        ).total_seconds()

        if pd.notna(seconds):
            observations.append(
                (
                    abs(seconds - lap_seconds),
                    track_temp,
                    air_temp,
                    humidity,
                    rainfall,
                )
            )

    nearest = min(observations, key=lambda x: x[0]) if observations else None

    tyre_counts = dict(
        Counter(
            compound
            for (compound,) in compounds
            if compound in {
                "SOFT", "MEDIUM", "HARD",
                "INTERMEDIATE", "WET"
            }
        )
    )

    result = {
        "session_id": session_id,
        "driver": driver,
        "lap": current_lap,
        "current_compound": lap[1],
        "observed_tyres": tyre_counts,
        "weather_available": False,
    }

    if nearest is not None and nearest[0] <= 120:
        difference, track_temp, air_temp, humidity, rainfall = nearest

        result.update(
            {
                "weather_available": True,
                "weather_time_difference": round(difference, 2),
                "track_temp": track_temp,
                "air_temp": air_temp,
                "humidity": humidity,
                "rainfall": rainfall,
                "conditions": (
                    "Rain recorded"
                    if rainfall is not None and rainfall > 0
                    else "No active rain recorded; track may still be wet"
                    if rainfall == 0
                    else "Rainfall unavailable"
                ),
            }
        )

    return result


if __name__ == "__main__":
    with sqlite3.connect(DB_PATH) as conn:
        example = conn.execute(
            """
            SELECT session_id, driver, lap_number
            FROM laps
            WHERE compound = 'INTERMEDIATE'
              AND lap_end_time IS NOT NULL
            ORDER BY session_id, lap_number
            LIMIT 1
            """
        ).fetchone()

    if example:
        pprint(get_weather_context(*example))
    else:
        print("No intermediate tyre laps available.")
