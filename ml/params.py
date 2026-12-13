"""All tunable parameters of the Machine Learning part, in one place.
Documented in docs/ml_methodology.md."""

# --- Forecasting problem ---------------------------------------------------
# DAY-AHEAD hourly forecast: a forecast issued at midnight predicts the next 24 h.
# Every lag / rolling feature is at least HORIZON_HOURS old, so the model never
# uses information that would not be available at forecast time.
HORIZON_HOURS = 24
LAGS_HOURS = (24, 48, 168)            # same hour yesterday / 2 days ago / last week
ROLLING_WINDOWS_HOURS = (24, 168)     # rolling stats over the window ending HORIZON_HOURS ago
BALANCE_TEMPERATURE_C = 18.0          # base temperature of heating / cooling "degrees"

# --- Evaluation --------------------------------------------------------------
HOLDOUT_START = "2016-10-01"          # models trained before this date, tested from it
MIN_TRAIN_MONTHS = 3                  # walk-forward: first forecast month = 4th month
MAPE_MIN_KWH = 1.0                    # MAPE ignores hours below this (division by ~0)
RANDOM_STATE = 42

# --- Anomaly detection (on forecast residuals, log scale) --------------------
Z_THRESHOLD = 3.5                     # modified z-score cut-off (Iglewicz & Hoaglin)
Z_MEDIUM = 5.0                        # severity: low < 5 <= medium < 7 <= high
Z_HIGH = 7.0
MIN_RESIDUAL_SCALE = 0.03             # never treat deviations below ~10 % as anomalous
EVENT_MAX_GAP_HOURS = 2               # flagged hours separated by <= 2 h form ONE event
EVENT_MIN_DURATION_HOURS = 2          # shorter events are dropped ...
EVENT_BYPASS_Z = 7.0                  # ... unless extremely abnormal
IFOREST_CONTAMINATION = 0.01          # share of rows Isolation Forest flags as outliers
ECHO_LAGS_HOURS = LAGS_HOURS          # forecasts reuse consumption 24/48/168 h ago, so ...
ECHO_SLACK_HOURS = 3                  # ... an anomaly "echoes" with the opposite sign at those lags
