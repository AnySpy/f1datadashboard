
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

## Train the Prediction Model

From the project root, run:

   python -m ML.pretrained_race train

The CLI displays progress while loading race data, fitting the historical
models, and saving the JSON bundle. By default, training uses a temporary
database that is removed after the bundle is saved. Pass `--db path/to/file.db`
to keep and reuse a training database, or `--model path/to/model.json` to
choose where the bundle is written.

## Suggested Demo

- Select the 2024 Canadian Grand Prix.
- Open Data Analysis.
- Demonstrate wet-weather driver comparison.
- Demonstrate AI pre-race predictions.
- Compare predicted positions against actual results.

## Important

The demo database contains 10 races across multiple seasons.
Some features require additional telemetry or authenticated FastF1 access.
Automatic model retraining requires at least 20 races with valid weather
observations, including at least 4 rainy and 12 dry races. FastF1
authentication is required when the selected training database does not
already meet those requirements.
