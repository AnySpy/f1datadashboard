
import sqlite3
import pandas as pd

from Services.dbhandler import DB_PATH


def main():
    conn = sqlite3.connect(DB_PATH)

    try:
        laps = pd.read_sql_query(
            """
            SELECT lap_id, session_id, lap_end_time
            FROM laps
            WHERE lap_end_time IS NOT NULL
            """,
            conn,
        )

        weather = pd.read_sql_query(
            """
            SELECT session_id, sample_time,
                   track_temp, air_temp, humidity, rainfall
            FROM weather
            WHERE sample_time IS NOT NULL
            """,
            conn,
        )
    finally:
        conn.close()

    weather["weather_seconds"] = pd.to_timedelta(
        weather["sample_time"]
    ).dt.total_seconds()

    laps = laps.sort_values("lap_end_time")
    weather = weather.sort_values("weather_seconds")

    matched = pd.merge_asof(
        laps,
        weather,
        left_on="lap_end_time",
        right_on="weather_seconds",
        by="session_id",
        direction="nearest",
        tolerance=120,
    )

    matched["time_difference"] = (
        matched["lap_end_time"]
        - matched["weather_seconds"]
    ).abs()

    print("Total laps:", len(laps))
    print("Total weather samples:", len(weather))
    print("Matched laps:", matched["weather_seconds"].notna().sum())
    print("Unmatched laps:", matched["weather_seconds"].isna().sum())

    print(
        "Median time difference:",
        round(matched["time_difference"].median(), 2),
        "seconds",
    )

    print(
        "95th percentile time difference:",
        round(matched["time_difference"].quantile(0.95), 2),
        "seconds",
    )

    missing = matched[matched["weather_seconds"].isna()]

    if not missing.empty:
        print("\nUnmatched laps by session:")
        print(missing.groupby("session_id").size().to_string())


if __name__ == "__main__":
    main()
