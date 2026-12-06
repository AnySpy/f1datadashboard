
# F1 Dashboard Demo Setup

## Requirements

- Python and the project dependencies
- The 10-race demo database ZIP
- The pretrained AI model, shared separately with permission

## Setup

1. Clone the project and open its root folder.
2. Install dependencies:

   python -m pip install -r requirements.txt

3. Extract `f1_demo_10_races.zip` into the project root.

   The extracted file must be named `f1_data.db`.

   Back up any existing `f1_data.db` before extracting.

4. Place the approved pretrained model at:

   ML/race_outcome_pretrained.json

5. Start the dashboard:

   python main.py

## Suggested Demo

- Select the 2024 Canadian Grand Prix.
- Open Data Analysis.
- Demonstrate wet-weather driver comparison.
- Demonstrate AI pre-race predictions.
- Compare predicted positions against actual results.

## Important

The demo database contains 10 races across multiple seasons.
Some features require additional telemetry or authenticated FastF1 access.
Automatic model retraining requires at least 11 completed races.
