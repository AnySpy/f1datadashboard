
"""Tyre strategy graph for GitHub issue #96."""

import sqlite3
from collections import defaultdict
from pathlib import Path

from matplotlib.figure import Figure
from matplotlib.patches import Patch

from Services.dbhandler import DB_PATH
from graphs.themes import BACKGROUND, TEXT, MUTED_TEXT, GRID_LINE


TYRE_COLORS = {
    "SOFT": "#e94b4b",
    "MEDIUM": "#f4ce46",
    "HARD": "#e8e8e8",
    "INTERMEDIATE": "#47bf72",
    "WET": "#478fe8",
    "UNKNOWN": "#888888",
}


def build_tyre_strategy_figure(session_id, db_path=DB_PATH):
    """Show each driver's tyre compounds across race laps."""

    fig = Figure(figsize=(12, 7), facecolor=BACKGROUND)
    ax = fig.add_subplot(111, facecolor=BACKGROUND)

    if not session_id:
        ax.text(
            0.5, 0.5,
            "Select a race to view tyre strategy.",
            ha="center", va="center",
            transform=ax.transAxes,
            color=TEXT,
        )
        return fig

    db_uri = f"file:{Path(db_path).resolve().as_posix()}?mode=ro"

    with sqlite3.connect(db_uri, uri=True) as db:
        race = db.execute(
            """
            SELECT year, event_name
            FROM sessions
            WHERE session_id = ?
            """,
            (int(session_id),),
        ).fetchone()

        laps = db.execute(
            """
            SELECT driver, lap_number, compound
            FROM laps
            WHERE session_id = ?
              AND lap_number IS NOT NULL
              AND driver IS NOT NULL
            ORDER BY driver, lap_number
            """,
            (int(session_id),),
        ).fetchall()

    if not laps:
        ax.text(
            0.5, 0.5,
            "No tyre data available for this race.",
            ha="center", va="center",
            transform=ax.transAxes,
            color=TEXT,
        )
        return fig

    driver_laps = defaultdict(list)

    for driver, lap_number, compound in laps:
        compound = str(compound or "UNKNOWN").upper()
        driver_laps[str(driver)].append(
            (int(lap_number), compound)
        )

    drivers = sorted(driver_laps)
    used_compounds = set()
    maximum_lap = 0

    for row, driver in enumerate(drivers):
        records = driver_laps[driver]

        start = records[0][0]
        end = start
        current_compound = records[0][1]

        def draw_stint(first, last, compound):
            color = TYRE_COLORS.get(
                compound, TYRE_COLORS["UNKNOWN"]
            )

            ax.broken_barh(
                [(first - 0.5, last - first + 1)],
                (row - 0.38, 0.76),
                facecolors=color,
                edgecolors=BACKGROUND,
                linewidth=0.6,
            )

            used_compounds.add(compound)

        for lap_number, compound in records[1:]:
            if (
                compound != current_compound
                or lap_number != end + 1
            ):
                draw_stint(start, end, current_compound)
                start = lap_number
                current_compound = compound

            end = lap_number

        draw_stint(start, end, current_compound)
        maximum_lap = max(maximum_lap, end)

    ax.set_yticks(range(len(drivers)))
    ax.set_yticklabels(drivers, color=TEXT)
    ax.invert_yaxis()

    ax.set_xlim(0.5, maximum_lap + 0.5)
    ax.set_xlabel("Race lap", color=TEXT)

    ax.tick_params(axis="x", colors=MUTED_TEXT)
    ax.tick_params(axis="y", length=0)

    ax.grid(axis="x", color=GRID_LINE, alpha=0.35)
    ax.set_axisbelow(True)

    for spine in ax.spines.values():
        spine.set_visible(False)

    race_title = (
        f"{race[0]} {race[1]}"
        if race else f"Session {session_id}"
    )

    ax.set_title(
        f"{race_title}\nTyre Strategy by Driver",
        color=TEXT,
        fontsize=14,
        pad=16,
    )

    legend = [
        Patch(
            facecolor=TYRE_COLORS.get(
                compound, TYRE_COLORS["UNKNOWN"]
            ),
            label=compound.title(),
        )
        for compound in TYRE_COLORS
        if compound in used_compounds
    ]

    fig.legend(
        handles=legend,
        loc="lower center",
        ncol=min(len(legend), 5),
        frameon=False,
        labelcolor=TEXT,
        bbox_to_anchor=(0.5, 0.025),
    )

    fig.subplots_adjust(
        left=0.12,
        right=0.97,
        top=0.87,
        bottom=0.24,
    )

    return fig
