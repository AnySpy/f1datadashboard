"""Automatically load enough historical F1 races for model training."""

import random
import sqlite3
from datetime import date

import fastf1
import pandas as pd

from ML.load_season_data import light_session
from ML.race_outcome import MIN_TRAIN_RACES
from Services.database import DB_PATH, create_schema, load_session_into_db


def count_training_races(db_path=DB_PATH):
    with sqlite3.connect(db_path) as db:
        return db.execute("""
            SELECT COUNT(*) FROM sessions s
            WHERE s.session_type = 'Race'
            AND (
                SELECT COUNT(*) FROM results r
                WHERE r.session_id = s.session_id
            ) >= 10
        """).fetchone()[0]


def ensure_training_races(db_path=DB_PATH):
    required = MIN_TRAIN_RACES + 1
    create_schema(db_path)

    current = count_training_races(db_path)
    print(f"Training races available: {current}/{required}")

    if current >= required:
        print("Enough historical races available.")
        return

    import subprocess
    import sys

    status = subprocess.run(
        [sys.executable, "-m", "fastf1", "auth", "f1tv", "--status"],
        capture_output=True,
        text=True,
        timeout=15,
    )

    output = (status.stdout + status.stderr).lower()

    if status.returncode != 0 or "not authenticated" in output:
        raise RuntimeError(
            "FastF1 is not authenticated. Cannot download missing "
            "historical races. Sign in to FastF1 or provide a database "
            "with at least 11 completed races."
        )
    candidates = []

    for year in (2022, 2023, 2024):
        schedule = fastf1.get_event_schedule(
            year, include_testing=False
        )

        for _, event in schedule.iterrows():
            round_number = int(event["RoundNumber"])

            if round_number < 1:
                continue

            if pd.Timestamp(event["EventDate"]).date() > date.today():
                continue

            candidates.append(
                (year, round_number, str(event["EventName"]))
            )

    random.Random(42).shuffle(candidates)

    with sqlite3.connect(db_path) as db:
        existing = set(db.execute(
            "SELECT year, event_name FROM sessions"
        ).fetchall())

    for year, round_number, name in candidates:
        if current >= required:
            break

        if (year, name) in existing:
            continue

        print(f"Loading {year} {name}...", flush=True)

        try:
            session = light_session(year, round_number)
            load_session_into_db(session, db_path)
            existing.add((year, name))
            current = count_training_races(db_path)
        except Exception as error:
            print(f"Skipped {year} {name}: {error}")

    if current < required:
        raise RuntimeError(
            f"Only {current} training races available. "
            f"At least {required} are required."
        )

    print(f"Training data ready: {current} races.")