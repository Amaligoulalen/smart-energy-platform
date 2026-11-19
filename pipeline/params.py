"""All tunable parameters of the data preparation, in one place.

They are documented in docs/preparation_strategy.md. Change them here (not
inside the code) and re-run the pipeline.
"""

# --- Scope -------------------------------------------------------------
ELECTRICITY_METER = 0          # ASHRAE meter code: 0 = electricity

# --- Quality rules deciding which buildings are eligible (exploration) --
MIN_COVERAGE = 0.95            # at least 95 percent of the hours of the year present
MAX_ZERO_RATIO = 0.05          # at most 5 percent of readings equal to 0
MAX_ZERO_RUN_HOURS = 24        # no streak of zeros longer than 24 h

# --- Cleaning rules (ETL) ------------------------------------------------
MAX_GAP_HOURS = 6              # gaps up to 6 h are linearly interpolated, longer ones stay missing

# Site 0 electricity is documented as being in kBTU (Building Data Genome 2
# documentation); we convert it to kWh. 1 kBTU = 0.293071 kWh.
CONVERT_SITE0_TO_KWH = True
SITE0_ID = 0
KBTU_TO_KWH = 0.293071

# Weather timestamp alignment: {site_id: offset_in_hours}. The weather
# timestamp is shifted by -offset hours. Leave EMPTY until the exploration
# report (section "Alignment des timestamps meteo") tells you which sites
# need it; the report prints a dictionary you can paste here.
WEATHER_TIME_OFFSETS: dict[int, int] = {}
