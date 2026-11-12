# ============================================================
# NREL ATB RESEARCH PREPARATION
# Purpose:
#   Build a research-ready 2019-2025 ATB dataset for comparison
#   with ERCOT interconnection queue and market data.
#
# Key design choice:
#   Keep the FULL union of columns across ATB vintages rather
#   than restricting the data to columns shared by every year.
#   This preserves newer identifying fields such as techdetail2,
#   resourcedetail, display_name, default, scale, maturity, etc.
# ============================================================

library(dplyr)

# Run with the working directory at research/ercot/Confounding Variables Stage (outputs are written there).
ATB_DIR <- Sys.getenv("ATB_RAW_DIR", here::here("data/raw/atb"))  # raw NREL ATB CSVs, not in Git

# ------------------------------------------------------------
# STEP 1: Load all seven raw ATB vintages
# ------------------------------------------------------------

ATB2019 <- read.csv(file.path(ATB_DIR, "ATBe2019.csv"))
ATB2020 <- read.csv(file.path(ATB_DIR, "ATBe2020.csv"))
ATB2021 <- read.csv(file.path(ATB_DIR, "ATBe2021.csv"))
ATB2022 <- read.csv(file.path(ATB_DIR, "ATBe2022.csv"))
ATB2023 <- read.csv(file.path(ATB_DIR, "ATBe2023.csv"))
ATB2024 <- read.csv(file.path(ATB_DIR, "ATBe 2024.csv"))
ATB2025 <- read.csv(file.path(ATB_DIR, "ATBe2025.csv"))

# ------------------------------------------------------------
# STEP 2: Add source-file labels and standardize column types
# ------------------------------------------------------------
# ATB vintages use different data types for some shared fields.
# Converting all source columns to character before bind_rows()
# prevents type conflicts while preserving the full schema.

prepare_ATB <- function(data, source_file) {
  data %>%
    mutate(
      source_file = source_file,
      across(-source_file, as.character)
    )
}

ATB2019_full <- prepare_ATB(ATB2019, "ATBe2019.csv")
ATB2020_full <- prepare_ATB(ATB2020, "ATBe2020.csv")
ATB2021_full <- prepare_ATB(ATB2021, "ATBe2021.csv")
ATB2022_full <- prepare_ATB(ATB2022, "ATBe2022.csv")
ATB2023_full <- prepare_ATB(ATB2023, "ATBe2023.csv")
ATB2024_full <- prepare_ATB(ATB2024, "ATBe 2024.csv")
ATB2025_full <- prepare_ATB(ATB2025, "ATBe2025.csv")

# ------------------------------------------------------------
# STEP 3: Stack all vintages using the FULL union of columns
# ------------------------------------------------------------

ATB_full <- bind_rows(
  ATB2019_full,
  ATB2020_full,
  ATB2021_full,
  ATB2022_full,
  ATB2023_full,
  ATB2024_full,
  ATB2025_full
)

# ------------------------------------------------------------
# STEP 4: Restore analysis-ready numeric fields
# ------------------------------------------------------------
# Keep the original character fields and create numeric versions
# where needed. Non-numeric values such as "*" become NA only in
# value_num; the original value column remains unchanged.

ATB_full <- ATB_full %>%
  mutate(
    atb_year = suppressWarnings(as.integer(atb_year)),
    core_metric_variable_num = suppressWarnings(as.numeric(core_metric_variable)),
    value_num = suppressWarnings(as.numeric(value))
  )

# ------------------------------------------------------------
# STEP 5: Validate the combined dataset
# ------------------------------------------------------------

dim(ATB_full)
table(ATB_full$atb_year)

bad_values <- ATB_full$value[
  is.na(ATB_full$value_num) &
    !is.na(ATB_full$value) &
    trimws(ATB_full$value) != ""
]

unique(bad_values)
length(bad_values)
names(ATB_full)

# ------------------------------------------------------------
# STEP 6: Audit forecast-year coverage by ATB vintage
# ------------------------------------------------------------

ATB_full %>%
  group_by(atb_year) %>%
  summarise(
    first_forecast_year = min(core_metric_variable_num, na.rm = TRUE),
    last_forecast_year = max(core_metric_variable_num, na.rm = TRUE),
    .groups = "drop"
  )

# ------------------------------------------------------------
# STEP 7: Audit scenario names by vintage
# ------------------------------------------------------------

ATB_full %>%
  distinct(atb_year, scenario) %>%
  arrange(atb_year, scenario)

# ------------------------------------------------------------
# STEP 8: Identify technologies and metrics present in all years
# ------------------------------------------------------------

common_technologies <- ATB_full %>%
  distinct(atb_year, technology) %>%
  count(technology, name = "years_present") %>%
  filter(years_present == 7) %>%
  arrange(technology)

common_metrics <- ATB_full %>%
  distinct(atb_year, core_metric_parameter) %>%
  count(core_metric_parameter, name = "years_present") %>%
  filter(years_present == 7) %>%
  arrange(core_metric_parameter)

common_technologies
common_metrics

# ------------------------------------------------------------
# STEP 9: Map ATB technologies to ERCOT queue categories
# ------------------------------------------------------------

ATB_ercot <- ATB_full %>%
  mutate(
    queue_technology = case_when(
      technology == "UtilityPV" ~ "Solar",
      technology == "LandbasedWind" ~ "Wind",
      technology == "Battery" ~ "Battery",
      technology == "Utility-Scale Battery Storage" ~ "Battery",
      technology == "NaturalGas" ~ "Gas",
      technology == "NaturalGas_FE" ~ "Gas",
      TRUE ~ NA_character_
    )
  ) %>%
  filter(!is.na(queue_technology))

# ------------------------------------------------------------
# STEP 10: Verify the ERCOT technology mapping
# ------------------------------------------------------------

ATB_ercot %>%
  distinct(atb_year, technology, queue_technology) %>%
  arrange(queue_technology, atb_year)

# ------------------------------------------------------------
# STEP 11: Define the key research metrics
# ------------------------------------------------------------

key_metrics <- c(
  "CAPEX",
  "OCC",
  "GCC",
  "CFC",
  "LCOE",
  "CF",
  "Fixed O&M",
  "Variable O&M",
  "Fuel",
  "WACC Real",
  "WACC Nominal",
  "Debt Fraction",
  "Calculated Interest Rate Real",
  "Calculated Rate of Return on Equity Real"
)

# ------------------------------------------------------------
# STEP 12: Build a metric-availability audit
# ------------------------------------------------------------

metric_audit <- ATB_ercot %>%
  filter(core_metric_parameter %in% key_metrics) %>%
  distinct(queue_technology, atb_year, core_metric_parameter, units) %>%
  arrange(queue_technology, core_metric_parameter, atb_year)

metric_coverage <- ATB_ercot %>%
  filter(core_metric_parameter %in% key_metrics) %>%
  distinct(queue_technology, atb_year, core_metric_parameter) %>%
  count(queue_technology, core_metric_parameter, name = "years_present") %>%
  arrange(queue_technology, desc(years_present), core_metric_parameter)

metric_audit
metric_coverage

# ------------------------------------------------------------
# STEP 13: Audit technology-detail structure
# ------------------------------------------------------------
# Keep all identifying fields that may matter after schema changes.

techdetail_audit <- ATB_ercot %>%
  distinct(
    queue_technology,
    atb_year,
    technology,
    techdetail,
    techdetail2,
    resourcedetail,
    display_name
  ) %>%
  arrange(
    queue_technology,
    atb_year,
    techdetail,
    techdetail2,
    resourcedetail
  )

techdetail_audit

# ------------------------------------------------------------
# STEP 14: Battery-specific comparability audit
# ------------------------------------------------------------

Battery_4hr <- ATB_ercot %>%
  filter(
    queue_technology == "Battery",
    techdetail == "4Hr Battery Storage"
  )

Battery_4hr %>%
  distinct(atb_year, core_metric_parameter, scenario, units) %>%
  arrange(atb_year, core_metric_parameter, scenario)

# 2030 Moderate capital-cost components
Battery_4hr %>%
  filter(
    scenario == "Moderate",
    core_metric_variable_num == 2030,
    core_metric_parameter %in% c("CAPEX", "OCC", "GCC", "CFC")
  ) %>%
  distinct(
    atb_year,
    core_metric_parameter,
    core_metric_case,
    units,
    value_num
  ) %>%
  arrange(atb_year, core_metric_parameter, core_metric_case)

# 2019 battery CAPEX is technology-level and uses Low / Mid / Constant
ATB_ercot %>%
  filter(
    atb_year == 2019,
    queue_technology == "Battery",
    core_metric_parameter == "CAPEX",
    core_metric_variable_num == 2030
  ) %>%
  distinct(techdetail, scenario, core_metric_case, units, value_num) %>%
  arrange(scenario, core_metric_case)

# Explicitly confirm that 2023 has no battery CAPEX record
ATB_ercot %>%
  filter(
    atb_year == 2023,
    queue_technology == "Battery",
    core_metric_parameter == "CAPEX"
  ) %>%
  distinct(
    techdetail,
    techdetail2,
    resourcedetail,
    scenario,
    core_metric_case,
    core_metric_variable_num,
    units,
    value_num
  )

# ------------------------------------------------------------
# STEP 15: Compact CAPEX/LCOE techdetail audit
# ------------------------------------------------------------

capex_lcoe_audit <- ATB_ercot %>%
  filter(core_metric_parameter %in% c("CAPEX", "LCOE")) %>%
  group_by(queue_technology, atb_year, core_metric_parameter) %>%
  summarise(
    n_techdetails = n_distinct(techdetail),
    techdetails = paste(sort(unique(techdetail)), collapse = " | "),
    .groups = "drop"
  ) %>%
  arrange(queue_technology, core_metric_parameter, atb_year)

capex_lcoe_audit

# ------------------------------------------------------------
# STEP 16: Inspect 2030 Moderate CAPEX by technology detail
# ------------------------------------------------------------

capex_2030_moderate <- ATB_ercot %>%
  filter(
    queue_technology %in% c("Solar", "Wind", "Gas"),
    core_metric_parameter == "CAPEX",
    core_metric_variable_num == 2030,
    scenario == "Moderate"
  ) %>%
  distinct(
    queue_technology,
    atb_year,
    technology,
    techdetail,
    techdetail2,
    resourcedetail,
    display_name,
    core_metric_case,
    units,
    value_num
  ) %>%
  arrange(
    queue_technology,
    atb_year,
    techdetail,
    techdetail2,
    resourcedetail,
    core_metric_case
  )

capex_2030_moderate

# ------------------------------------------------------------
# STEP 17: Recover the full identity of 2023 Gas CAPEX records
# ------------------------------------------------------------
# In the reduced-schema exploration, 2023 Gas had blank techdetail
# but multiple distinct CAPEX values. Newer schema fields may contain
# the missing configuration identity.

gas_2023_identity <- ATB_ercot %>%
  filter(
    atb_year == 2023,
    queue_technology == "Gas",
    core_metric_parameter == "CAPEX",
    core_metric_variable_num == 2030,
    scenario == "Moderate"
  ) %>%
  distinct(
    technology,
    technology_alias,
    techdetail,
    techdetail2,
    resourcedetail,
    display_name,
    default,
    scale,
    maturity,
    core_metric_case,
    units,
    value_num
  )

gas_2023_identity

# ------------------------------------------------------------
# STEP 18: Inspect 2019 CAPEX scenario structure separately
# ------------------------------------------------------------

ATB_ercot %>%
  filter(
    atb_year == 2019,
    core_metric_parameter == "CAPEX",
    core_metric_variable_num == 2030
  ) %>%
  distinct(
    queue_technology,
    technology,
    techdetail,
    techdetail2,
    resourcedetail,
    display_name,
    scenario,
    core_metric_case,
    units,
    value_num
  ) %>%
  arrange(queue_technology, techdetail, scenario, core_metric_case)

# ------------------------------------------------------------
# STEP 19: Export compact research-audit files
# ------------------------------------------------------------

if (!dir.exists("research_outputs")) {
  dir.create("research_outputs")
}

write.csv(metric_audit,
          "research_outputs/metric_audit.csv",
          row.names = FALSE)

write.csv(metric_coverage,
          "research_outputs/metric_coverage.csv",
          row.names = FALSE)

write.csv(techdetail_audit,
          "research_outputs/techdetail_audit.csv",
          row.names = FALSE)

write.csv(capex_lcoe_audit,
          "research_outputs/capex_lcoe_audit.csv",
          row.names = FALSE)

write.csv(capex_2030_moderate,
          "research_outputs/capex_2030_moderate.csv",
          row.names = FALSE)

write.csv(gas_2023_identity,
          "research_outputs/gas_2023_identity.csv",
          row.names = FALSE)

# ------------------------------------------------------------
# STEP 20: Save the full mapped ATB research table
# ------------------------------------------------------------

write.csv(
  ATB_ercot,
  "research_outputs/ATB_ercot_full.csv",
  row.names = FALSE
)


# ------------------------------------------------------------
# STEP 21: Build candidate gas configuration crosswalk
# ------------------------------------------------------------

gas_config_audit <- ATB_ercot %>%
  filter(
    queue_technology == "Gas",
    core_metric_parameter == "CAPEX",
    core_metric_variable_num == 2030
  ) %>%
  distinct(
    atb_year,
    technology,
    techdetail,
    techdetail2,
    display_name,
    maturity,
    scenario,
    core_metric_case,
    units,
    value_num
  ) %>%
  arrange(
    atb_year,
    techdetail,
    techdetail2,
    scenario,
    core_metric_case
  )

gas_config_audit


# ------------------------------------------------------------
# STEP 22: Inspect likely unabated combined-cycle gas candidates
# ------------------------------------------------------------

gas_config_audit %>%
  filter(
    grepl(
      "CCAvgCF|CCHighCF|CCHFrame|F-Frame CC|H-Frame CC|Combined Cycle",
      paste(techdetail, techdetail2, display_name),
      ignore.case = TRUE
    ),
    !grepl(
      "CCS|95%|97%|MaxCCS",
      paste(techdetail, techdetail2, display_name),
      ignore.case = TRUE
    )
  )

# ------------------------------------------------------------
# STEP 23: Create representative Gas configuration
# ------------------------------------------------------------

Gas_representative <- ATB_ercot %>%
  filter(
    queue_technology == "Gas"
  ) %>%
  filter(
    # 2019-2022: F-Frame combined cycle represented by CCAvgCF
    (atb_year <= 2022 & techdetail == "CCAvgCF") |
      
      # 2023: F-Frame combined cycle moved to techdetail2
      (atb_year == 2023 & techdetail2 == "F-Frame CC") |
      
      # 2024-2025: explicit 2-on-1 F-Frame combined cycle
      (atb_year >= 2024 &
         techdetail == "NG 2-on-1 Combined Cycle (F-Frame)")
  )


# ------------------------------------------------------------
# STEP 24: Verify representative Gas configuration
# ------------------------------------------------------------

Gas_representative %>%
  distinct(
    atb_year,
    technology,
    techdetail,
    techdetail2,
    display_name
  ) %>%
  arrange(atb_year)

# ------------------------------------------------------------
# STEP 25: Inspect representative Gas 2030 CAPEX series
# ------------------------------------------------------------

Gas_representative %>%
  filter(
    core_metric_parameter == "CAPEX",
    core_metric_variable_num == 2030,
    
    # 2019 uses Mid; later vintages use Moderate
    (atb_year == 2019 & scenario == "Mid") |
      (atb_year >= 2020 & scenario == "Moderate")
  ) %>%
  distinct(
    atb_year,
    scenario,
    core_metric_case,
    units,
    value_num
  ) %>%
  arrange(
    atb_year,
    core_metric_case
  )

# ------------------------------------------------------------
# STEP 26: Inspect full Solar resource-class identity
# ------------------------------------------------------------

ATB_ercot %>%
  filter(queue_technology == "Solar") %>%
  distinct(
    atb_year,
    techdetail,
    techdetail2,
    resourcedetail,
    display_name,
    default,
    scale,
    maturity
  ) %>%
  arrange(
    atb_year,
    techdetail
  )


# ------------------------------------------------------------
# STEP 27: Inspect Solar 2030 CAPEX, CF, and LCOE by resource detail
# ------------------------------------------------------------

ATB_ercot %>%
  filter(
    queue_technology == "Solar",
    core_metric_parameter %in% c("CAPEX", "CF", "LCOE"),
    core_metric_variable_num == 2030,
    scenario == "Moderate"
  ) %>%
  distinct(
    atb_year,
    techdetail,
    techdetail2,
    resourcedetail,
    display_name,
    default,
    core_metric_parameter,
    core_metric_case,
    units,
    value_num
  ) %>%
  arrange(
    atb_year,
    techdetail,
    core_metric_parameter,
    core_metric_case
  )


# ------------------------------------------------------------
# STEP 28: Inspect 2019 Solar scenario structure
# ------------------------------------------------------------

ATB_ercot %>%
  filter(
    queue_technology == "Solar",
    atb_year == 2019,
    core_metric_parameter %in% c("CAPEX", "CF", "LCOE"),
    core_metric_variable_num == 2030
  ) %>%
  distinct(
    techdetail,
    scenario,
    core_metric_parameter,
    core_metric_case,
    units,
    value_num
  ) %>%
  arrange(
    techdetail,
    core_metric_parameter,
    scenario
  )


# ------------------------------------------------------------
# STEP 29: Identify why Solar LCOE has multiple values
# ------------------------------------------------------------

ATB_ercot %>%
  filter(
    queue_technology == "Solar",
    atb_year == 2019,
    core_metric_parameter == "LCOE",
    core_metric_variable_num == 2030,
    scenario == "Mid"
  ) %>%
  distinct(
    techdetail,
    scenario,
    core_metric_case,
    crpyears,
    units,
    value_num
  ) %>%
  arrange(
    techdetail,
    core_metric_case,
    crpyears
  )


# ------------------------------------------------------------
# STEP 30: Audit Solar LCOE capital-recovery periods
# ------------------------------------------------------------

ATB_ercot %>%
  filter(
    queue_technology == "Solar",
    core_metric_parameter == "LCOE"
  ) %>%
  distinct(
    atb_year,
    crpyears
  ) %>%
  arrange(
    atb_year,
    crpyears
  )


# ------------------------------------------------------------
# STEP 31: Lock Solar LCOE to a 30-year capital recovery period
# ------------------------------------------------------------

Solar_LCOE_30yr <- ATB_ercot %>%
  filter(
    queue_technology == "Solar",
    core_metric_parameter == "LCOE",
    crpyears == "30"
  )

Solar_LCOE_30yr %>%
  distinct(
    atb_year,
    techdetail,
    scenario,
    core_metric_case,
    crpyears,
    units
  ) %>%
  arrange(
    atb_year,
    techdetail,
    scenario,
    core_metric_case
  )

# ------------------------------------------------------------
# STEP 32: Inspect Solar 2030 Moderate CF by resource detail
# ------------------------------------------------------------

ATB_ercot %>%
  filter(
    queue_technology == "Solar",
    core_metric_parameter == "CF",
    core_metric_variable_num == 2030,
    scenario == "Moderate"
  ) %>%
  distinct(
    atb_year,
    techdetail,
    techdetail2,
    resourcedetail,
    display_name,
    default,
    units,
    value_num
  ) %>%
  arrange(
    atb_year,
    desc(value_num)
  )


# ------------------------------------------------------------
# STEP 33: Create representative Solar Class 5 subset for 2021-2025
# ------------------------------------------------------------

Solar_representative <- ATB_ercot %>%
  filter(
    queue_technology == "Solar",
    atb_year >= 2021,
    techdetail == "Class5"
  )


# ------------------------------------------------------------
# STEP 34: Inspect representative Solar 2030 CAPEX, CF, and LCOE
# ------------------------------------------------------------

Solar_representative %>%
  filter(
    core_metric_parameter %in% c("CAPEX", "CF", "LCOE"),
    core_metric_variable_num == 2030,
    scenario == "Moderate",
    core_metric_parameter != "LCOE" | crpyears == "30"
  ) %>%
  distinct(
    atb_year,
    core_metric_parameter,
    core_metric_case,
    crpyears,
    units,
    value_num
  ) %>%
  arrange(
    atb_year,
    core_metric_parameter,
    core_metric_case
  )


# ------------------------------------------------------------
# STEP 35: Preserve pre-2021 Solar location-based observations
# ------------------------------------------------------------

Solar_pre2021 <- ATB_ercot %>%
  filter(
    queue_technology == "Solar",
    atb_year %in% c(2019, 2020)
  )



# ------------------------------------------------------------
# STEP 36: Create separate Solar LCOE financial-case series
# ------------------------------------------------------------

Solar_LCOE_cases <- Solar_representative %>%
  filter(
    core_metric_parameter == "LCOE",
    core_metric_variable_num == 2030,
    scenario == "Moderate",
    crpyears == "30"
  ) %>%
  select(
    atb_year,
    core_metric_case,
    units,
    value_num
  ) %>%
  distinct() %>%
  arrange(
    atb_year,
    core_metric_case
  )

Solar_LCOE_cases


# ------------------------------------------------------------
# STEP 37: Create Solar 2030 CAPEX and CF series
# ------------------------------------------------------------

Solar_CAPEX_CF <- Solar_representative %>%
  filter(
    core_metric_parameter %in% c("CAPEX", "CF"),
    core_metric_variable_num == 2030,
    scenario == "Moderate",
    crpyears == "30"
  ) %>%
  select(
    atb_year,
    core_metric_parameter,
    core_metric_case,
    units,
    value_num
  ) %>%
  distinct() %>%
  arrange(
    atb_year,
    core_metric_parameter,
    core_metric_case
  )

Solar_CAPEX_CF



# ------------------------------------------------------------
# STEP 38: Inspect Wind default resource classes across vintages
# ------------------------------------------------------------

ATB_ercot %>%
  filter(
    queue_technology == "Wind"
  ) %>%
  distinct(
    atb_year,
    techdetail,
    techdetail2,
    resourcedetail,
    display_name,
    default
  ) %>%
  filter(
    default == "1" |
      is.na(default)
  ) %>%
  arrange(
    atb_year,
    techdetail
  )



# ------------------------------------------------------------
# STEP 39: Inspect Wind 2030 CAPEX, CF, and LCOE by resource class
# ------------------------------------------------------------

ATB_ercot %>%
  filter(
    queue_technology == "Wind",
    core_metric_parameter %in% c("CAPEX", "CF", "LCOE"),
    core_metric_variable_num == 2030,
    
    # 2019 uses Mid; later vintages use Moderate
    (atb_year == 2019 & scenario == "Mid") |
      (atb_year >= 2020 & scenario == "Moderate"),
    
    # Use one consistent LCOE recovery period
    core_metric_parameter != "LCOE" | crpyears == "30"
  ) %>%
  distinct(
    atb_year,
    techdetail,
    techdetail2,
    resourcedetail,
    display_name,
    default,
    core_metric_parameter,
    core_metric_case,
    crpyears,
    units,
    value_num
  ) %>%
  arrange(
    atb_year,
    core_metric_parameter,
    desc(value_num)
  )


# ------------------------------------------------------------
# STEP 40: Inspect default Wind economics
# ------------------------------------------------------------

ATB_ercot %>%
  filter(
    queue_technology == "Wind",
    default == "1",
    core_metric_parameter %in% c("CAPEX", "CF", "LCOE"),
    core_metric_variable_num == 2030,
    scenario == "Moderate",
    core_metric_parameter != "LCOE" | crpyears == "30"
  ) %>%
  distinct(
    atb_year,
    techdetail,
    display_name,
    core_metric_parameter,
    core_metric_case,
    units,
    value_num
  ) %>%
  arrange(
    atb_year,
    core_metric_parameter,
    core_metric_case
  )


# ------------------------------------------------------------
# STEP 41: Create representative Wind Class 4 subset for 2021-2025
# ------------------------------------------------------------

Wind_representative <- ATB_ercot %>%
  filter(
    queue_technology == "Wind",
    atb_year >= 2021,
    techdetail == "Class4"
  )

# ------------------------------------------------------------
# STEP 42: Create Wind 2030 LCOE financial-case series
# ------------------------------------------------------------

Wind_LCOE_cases <- Wind_representative %>%
  filter(
    core_metric_parameter == "LCOE",
    core_metric_variable_num == 2030,
    scenario == "Moderate",
    crpyears == "30"
  ) %>%
  select(
    atb_year,
    core_metric_case,
    units,
    value_num
  ) %>%
  distinct() %>%
  arrange(
    atb_year,
    core_metric_case
  )

Wind_LCOE_cases

# ------------------------------------------------------------
# STEP 42: Create Wind 2030 LCOE financial-case series
# ------------------------------------------------------------

Wind_LCOE_cases <- Wind_representative %>%
  filter(
    core_metric_parameter == "LCOE",
    core_metric_variable_num == 2030,
    scenario == "Moderate",
    crpyears == "30"
  ) %>%
  select(
    atb_year,
    core_metric_case,
    units,
    value_num
  ) %>%
  distinct() %>%
  arrange(
    atb_year,
    core_metric_case
  )

Wind_LCOE_cases


# ------------------------------------------------------------
# STEP 43: Create Wind 2030 CAPEX and CF series
# ------------------------------------------------------------

Wind_CAPEX_CF <- Wind_representative %>%
  filter(
    core_metric_parameter %in% c("CAPEX", "CF"),
    core_metric_variable_num == 2030,
    scenario == "Moderate",
    crpyears == "30"
  ) %>%
  select(
    atb_year,
    core_metric_parameter,
    core_metric_case,
    units,
    value_num
  ) %>%
  distinct() %>%
  arrange(
    atb_year,
    core_metric_parameter,
    core_metric_case
  )

Wind_CAPEX_CF


# ------------------------------------------------------------
# STEP 44: Preserve pre-2021 Wind TRG observations
# ------------------------------------------------------------

Wind_pre2021 <- ATB_ercot %>%
  filter(
    queue_technology == "Wind",
    atb_year %in% c(2019, 2020)
  )

# ------------------------------------------------------------
# STEP 45: Create ATB comparability-status table
# ------------------------------------------------------------

comparability_status <- data.frame(
  technology = c(
    "Gas",
    "Solar",
    "Solar",
    "Wind",
    "Wind",
    "Battery",
    "Battery"
  ),
  
  years = c(
    "2019-2025",
    "2021-2025",
    "2019-2020",
    "2021-2025",
    "2019-2020",
    "2019-2025",
    "2023"
  ),
  
  configuration = c(
    "F-Frame Combined Cycle",
    "Class 5 Utility PV",
    "Location-based Utility PV",
    "Class 4 Land-Based Wind",
    "LTRG resource groups",
    "4-Hour Battery Storage",
    "4-Hour Battery Storage"
  ),
  
  status = c(
    "Comparable with documented crosswalk",
    "Comparable",
    "Structural break - old resource system",
    "Comparable",
    "Structural break - old resource system",
    "Comparable configuration",
    "CAPEX unavailable"
  ),
  
  notes = c(
    "CCAvgCF -> F-Frame CC -> NG 2-on-1 Combined Cycle (F-Frame)",
    "NREL default resource class from 2021 onward",
    "Do not force location-to-Class5 mapping without evidence",
    "NREL default resource class from 2021 onward",
    "Do not assume LTRG4 equals Class4",
    "Use 4-hour duration consistently",
    "OCC exists but should not be relabeled CAPEX"
  ),
  
  stringsAsFactors = FALSE
)

comparability_status


# ------------------------------------------------------------
# STEP 46: Export comparability-status table
# ------------------------------------------------------------

write.csv(
  comparability_status,
  "research_outputs/comparability_status.csv",
  row.names = FALSE
)


# ------------------------------------------------------------
# STEP 47: Audit financial-case structure
# ------------------------------------------------------------

financial_case_audit <- ATB_ercot %>%
  filter(
    core_metric_parameter %in% c(
      "CAPEX",
      "LCOE",
      "WACC Real",
      "WACC Nominal",
      "Debt Fraction",
      "Calculated Interest Rate Real",
      "Calculated Rate of Return on Equity Real"
    )
  ) %>%
  distinct(
    queue_technology,
    atb_year,
    core_metric_parameter,
    core_metric_case
  ) %>%
  arrange(
    queue_technology,
    core_metric_parameter,
    atb_year,
    core_metric_case
  )

financial_case_audit


# ------------------------------------------------------------
# STEP 48: Export financial-case audit
# ------------------------------------------------------------

write.csv(
  financial_case_audit,
  "research_outputs/financial_case_audit.csv",
  row.names = FALSE
)




# ------------------------------------------------------------
# STEP 49: Build representative technology dataset for 2021-2025
# ------------------------------------------------------------

ATB_representative <- bind_rows(
  
  # Solar: NREL default Class 5
  ATB_ercot %>%
    filter(
      queue_technology == "Solar",
      atb_year >= 2021,
      techdetail == "Class5"
    ) %>%
    mutate(
      representative_configuration = "Class 5 Utility PV",
      comparability_group = "Primary"
    ),
  
  # Wind: NREL default Class 4
  ATB_ercot %>%
    filter(
      queue_technology == "Wind",
      atb_year >= 2021,
      techdetail == "Class4"
    ) %>%
    mutate(
      representative_configuration = "Class 4 Land-Based Wind",
      comparability_group = "Primary"
    ),
  
  # Gas: documented F-Frame combined-cycle lineage
  Gas_representative %>%
    filter(atb_year >= 2021) %>%
    mutate(
      representative_configuration = "F-Frame Combined Cycle",
      comparability_group = "Primary"
    ),
  
  # Battery: 4-hour utility-scale storage
  ATB_ercot %>%
    filter(
      queue_technology == "Battery",
      atb_year >= 2021,
      techdetail == "4Hr Battery Storage"
    ) %>%
    mutate(
      representative_configuration = "4-Hour Battery Storage",
      comparability_group = "Primary"
    )
)


# ------------------------------------------------------------
# STEP 50: Create narrow research-ready ATB table
# ------------------------------------------------------------

ATB_research_long <- ATB_representative %>%
  filter(
    core_metric_parameter %in% c(
      "CAPEX",
      "OCC",
      "GCC",
      "CFC",
      "LCOE",
      "CF",
      "Fixed O&M",
      "Variable O&M",
      "Fuel",
      "WACC Real",
      "WACC Nominal",
      "Debt Fraction",
      "Calculated Interest Rate Real",
      "Calculated Rate of Return on Equity Real"
    )
  ) %>%
  transmute(
    atb_vintage = atb_year,
    technology = queue_technology,
    representative_configuration,
    forecast_year = core_metric_variable_num,
    scenario,
    financial_case = core_metric_case,
    crpyears,
    metric = core_metric_parameter,
    units,
    value = value_num,
    source_technology = technology,
    source_techdetail = techdetail,
    source_techdetail2 = techdetail2,
    source_display_name = display_name,
    source_file,
    comparability_group
  )

dim(ATB_research_long)


# ------------------------------------------------------------
# STEP 51: Create fixed-horizon 2030 research dataset
# ------------------------------------------------------------

ATB_2030 <- ATB_research_long %>%
  filter(
    forecast_year == 2030,
    
    # Moderate is our central technology scenario
    scenario == "Moderate",
    
    # Use 30-year LCOE consistently
    metric != "LCOE" | crpyears == "30"
  )

ATB_2030 %>%
  count(
    technology,
    atb_vintage,
    metric,
    financial_case
  ) %>%
  arrange(
    technology,
    atb_vintage,
    metric,
    financial_case
  )

# ------------------------------------------------------------
# STEP 52: Create R&D-only 2030 baseline
# ------------------------------------------------------------

ATB_2030_RD <- ATB_2030 %>%
  filter(financial_case == "R&D") %>%
  select(
    atb_vintage,
    technology,
    representative_configuration,
    metric,
    units,
    value
  ) %>%
  distinct() %>%
  arrange(
    technology,
    metric,
    atb_vintage
  )

ATB_2030_RD
# ------------------------------------------------------------
# STEP 53: Export primary ATB research datasets
# ------------------------------------------------------------

write.csv(
  ATB_research_long,
  "research_outputs/ATB_research_long.csv",
  row.names = FALSE
)

write.csv(
  ATB_2030,
  "research_outputs/ATB_2030_all_cases.csv",
  row.names = FALSE
)

write.csv(
  ATB_2030_RD,
  "research_outputs/ATB_2030_RD_baseline.csv",
  row.names = FALSE
)



# ------------------------------------------------------------
# STEP 58: Create 2030 R&D forecast revisions
# ------------------------------------------------------------

ATB_2030_revisions <- ATB_2030_RD %>%
  group_by(
    technology,
    metric
  ) %>%
  arrange(
    atb_vintage,
    .by_group = TRUE
  ) %>%
  mutate(
    previous_value = lag(value),
    revision_absolute = value - previous_value,
    revision_percent = (value / previous_value) - 1
  ) %>%
  ungroup()

ATB_2030_revisions


# ------------------------------------------------------------
# STEP 59: Export 2030 forecast revisions
# ------------------------------------------------------------

write.csv(
  ATB_2030_revisions,
  "research_outputs/ATB_2030_revisions.csv",
  row.names = FALSE
)


# ------------------------------------------------------------
# STEP 60: Inspect CAPEX and LCOE forecast revisions
# ------------------------------------------------------------

ATB_2030_revisions %>%
  filter(
    metric %in% c("CAPEX", "LCOE")
  ) %>%
  select(
    atb_vintage,
    technology,
    metric,
    value,
    previous_value,
    revision_absolute,
    revision_percent
  ) %>%
  arrange(
    technology,
    metric,
    atb_vintage
  )


# ------------------------------------------------------------
# STEP 61: Rebuild forecast revisions with vintage-gap control
# ------------------------------------------------------------

ATB_2030_revisions <- ATB_2030_RD %>%
  group_by(
    technology,
    metric
  ) %>%
  arrange(
    atb_vintage,
    .by_group = TRUE
  ) %>%
  mutate(
    previous_vintage = lag(atb_vintage),
    previous_value = lag(value),
    vintage_gap = atb_vintage - previous_vintage,
    
    # Only calculate a true revision when vintages are consecutive
    revision_absolute = ifelse(
      vintage_gap == 1,
      value - previous_value,
      NA_real_
    ),
    
    revision_percent = ifelse(
      vintage_gap == 1,
      (value / previous_value) - 1,
      NA_real_
    )
  ) %>%
  ungroup()



# ------------------------------------------------------------
# STEP 62: Inspect valid CAPEX and LCOE revisions
# ------------------------------------------------------------

ATB_2030_revisions %>%
  filter(
    metric %in% c("CAPEX", "LCOE")
  ) %>%
  select(
    atb_vintage,
    technology,
    metric,
    value,
    previous_vintage,
    previous_value,
    vintage_gap,
    revision_absolute,
    revision_percent
  ) %>%
  arrange(
    technology,
    metric,
    atb_vintage
  ) %>%
  print(n = Inf)


# ------------------------------------------------------------
# STEP 63: Export corrected forecast revisions
# ------------------------------------------------------------

write.csv(
  ATB_2030_revisions,
  "research_outputs/ATB_2030_revisions.csv",
  row.names = FALSE
)


# ------------------------------------------------------------
# STEP 64: Create compact 2030 ATB technology-year panel
# ------------------------------------------------------------

ATB_2030_panel <- ATB_2030_RD %>%
  select(
    atb_vintage,
    technology,
    metric,
    value
  ) %>%
  tidyr::pivot_wider(
    names_from = metric,
    values_from = value
  ) %>%
  left_join(
    ATB_2030_revisions %>%
      filter(metric == "CAPEX") %>%
      select(
        atb_vintage,
        technology,
        capex_revision_absolute = revision_absolute,
        capex_revision_percent = revision_percent,
        capex_vintage_gap = vintage_gap
      ),
    by = c("atb_vintage", "technology")
  ) %>%
  left_join(
    ATB_2030_revisions %>%
      filter(metric == "LCOE") %>%
      select(
        atb_vintage,
        technology,
        lcoe_revision_absolute = revision_absolute,
        lcoe_revision_percent = revision_percent,
        lcoe_vintage_gap = vintage_gap
      ),
    by = c("atb_vintage", "technology")
  ) %>%
  arrange(
    atb_vintage,
    technology
  )

ATB_2030_panel


# ------------------------------------------------------------
# STEP 65: Verify one row per technology-vintage
# ------------------------------------------------------------

ATB_2030_panel %>%
  count(
    atb_vintage,
    technology
  ) %>%
  filter(n > 1)

# ------------------------------------------------------------
# STEP 66: Export compact ATB technology-year panel
# ------------------------------------------------------------

write.csv(
  ATB_2030_panel,
  "research_outputs/ATB_2030_technology_year_panel.csv",
  row.names = FALSE
)


# ------------------------------------------------------------
# STEP 67: Convert ERCOT queue data to technology-quarter format
# ------------------------------------------------------------

ERCOT_queue_long <- quarterly_data %>%
  select(
    quarter,
    avg_dam_price,
    henry_hub_price,
    firm_headroom_gw,
    peak_load_mw,
    new_major_queue_mw,
    new_gas_mw,
    new_solar_mw,
    new_battery_mw,
    new_wind_mw,
    price_lag1,
    price_lag2,
    price_lag4,
    gasprice_lag1,
    gasprice_lag2,
    gasprice_lag4,
    headroom_lag1,
    headroom_lag2,
    headroom_lag4,
    time_trend
  ) %>%
  pivot_longer(
    cols = c(
      new_gas_mw,
      new_solar_mw,
      new_battery_mw,
      new_wind_mw
    ),
    names_to = "technology",
    values_to = "queue_mw"
  ) %>%
  mutate(
    technology = case_when(
      technology == "new_gas_mw" ~ "Gas",
      technology == "new_solar_mw" ~ "Solar",
      technology == "new_battery_mw" ~ "Battery",
      technology == "new_wind_mw" ~ "Wind"
    )
  )

head(ERCOT_queue_long)


# ------------------------------------------------------------
# STEP 68: Create quarterly queue outcome variables
# ------------------------------------------------------------

ERCOT_queue_long <- ERCOT_queue_long %>%
  mutate(
    queue_share = queue_mw / new_major_queue_mw,
    log_queue_mw = log1p(queue_mw),
    
    # Extract calendar year from "2019-Q1", "2020-Q4", etc.
    year = as.integer(substr(quarter, 1, 4))
  )

ERCOT_queue_long %>%
  select(
    quarter,
    year,
    technology,
    queue_mw,
    queue_share,
    log_queue_mw
  ) %>%
  head(12)


# ------------------------------------------------------------
# STEP 69: Verify quarterly queue shares
# ------------------------------------------------------------

ERCOT_queue_long %>%
  group_by(quarter) %>%
  summarise(
    total_queue_mw = sum(queue_mw, na.rm = TRUE),
    reported_major_queue_mw = first(new_major_queue_mw),
    share_sum = sum(queue_share, na.rm = TRUE)
  ) %>%
  arrange(quarter)

# ------------------------------------------------------------
# STEP 70: Join ATB economics to quarterly ERCOT data
# ------------------------------------------------------------

ERCOT_ATB_panel <- ERCOT_queue_long %>%
  left_join(
    ATB_2030_panel,
    by = c(
      "year" = "atb_vintage",
      "technology" = "technology"
    )
  )

ERCOT_ATB_panel %>%
  select(
    quarter,
    year,
    technology,
    queue_mw,
    queue_share,
    CAPEX,
    LCOE,
    CF,
    capex_revision_percent,
    lcoe_revision_percent,
    avg_dam_price,
    henry_hub_price,
    firm_headroom_gw
  ) %>%
  head(20)


# ------------------------------------------------------------
# STEP 71: Verify technology-quarter panel uniqueness
# ------------------------------------------------------------

ERCOT_ATB_panel %>%
  count(
    quarter,
    technology
  ) %>%
  filter(n > 1)

# ------------------------------------------------------------
# STEP 72: Create next-year quarterly queue outcomes
# ------------------------------------------------------------

ERCOT_ATB_panel <- ERCOT_ATB_panel %>%
  group_by(technology) %>%
  arrange(year, quarter, .by_group = TRUE) %>%
  mutate(
    queue_mw_lead4 = lead(queue_mw, 4),
    queue_share_lead4 = lead(queue_share, 4),
    log_queue_mw_lead4 = lead(log_queue_mw, 4)
  ) %>%
  ungroup()


# ------------------------------------------------------------
# STEP 73: Create year-ahead queue changes
# ------------------------------------------------------------

ERCOT_ATB_panel <- ERCOT_ATB_panel %>%
  mutate(
    queue_share_change_1yr =
      queue_share_lead4 - queue_share,
    
    queue_mw_change_1yr =
      queue_mw_lead4 - queue_mw,
    
    log_queue_mw_change_1yr =
      log_queue_mw_lead4 - log_queue_mw
  )


# ------------------------------------------------------------
# STEP 74: Create regression-ready ATB-ERCOT panel
# ------------------------------------------------------------

model_panel <- ERCOT_ATB_panel %>%
  select(
    quarter,
    year,
    technology,
    
    # Current queue outcomes
    queue_mw,
    queue_share,
    log_queue_mw,
    
    # One-year-ahead outcomes
    queue_mw_lead4,
    queue_share_lead4,
    log_queue_mw_lead4,
    queue_share_change_1yr,
    queue_mw_change_1yr,
    log_queue_mw_change_1yr,
    
    # ATB economics
    CAPEX,
    LCOE,
    CF,
    capex_revision_absolute,
    capex_revision_percent,
    lcoe_revision_absolute,
    lcoe_revision_percent,
    
    # ERCOT market controls
    avg_dam_price,
    henry_hub_price,
    firm_headroom_gw,
    peak_load_mw,
    price_lag1,
    price_lag2,
    price_lag4,
    gasprice_lag1,
    gasprice_lag2,
    gasprice_lag4,
    headroom_lag1,
    headroom_lag2,
    headroom_lag4,
    time_trend
  )



# ------------------------------------------------------------
# STEP 75: Audit usable observations for core hypotheses
# ------------------------------------------------------------

model_panel %>%
  group_by(technology) %>%
  summarise(
    total_rows = n(),
    
    capex_rows =
      sum(!is.na(CAPEX)),
    
    capex_revision_rows =
      sum(!is.na(capex_revision_percent)),
    
    lcoe_rows =
      sum(!is.na(LCOE)),
    
    lcoe_revision_rows =
      sum(!is.na(lcoe_revision_percent)),
    
    future_queue_rows =
      sum(!is.na(queue_share_lead4))
  )

# ------------------------------------------------------------
# STEP 76: Export regression-ready panel
# ------------------------------------------------------------

write.csv(
  model_panel,
  "research_outputs/ERCOT_ATB_model_panel.csv",
  row.names = FALSE
)

# ------------------------------------------------------------
# STEP 77: Plot CAPEX vs next-year queue share
# ------------------------------------------------------------

library(ggplot2)

ggplot(
  model_panel %>%
    filter(
      !is.na(CAPEX),
      !is.na(queue_share_lead4)
    ),
  aes(
    x = CAPEX,
    y = queue_share_lead4,
    color = technology
  )
) +
  geom_point(size = 3) +
  geom_smooth(
    method = "lm",
    se = FALSE
  ) +
  labs(
    title = "ATB 2030 CAPEX vs Next-Year ERCOT Queue Share",
    x = "Projected 2030 CAPEX ($/kW)",
    y = "ERCOT Queue Share One Year Later",
    color = "Technology"
  ) +
  theme_minimal()


# ------------------------------------------------------------
# STEP 78: Plot CAPEX revisions vs next-year queue-share change
# ------------------------------------------------------------

ggplot(
  model_panel %>%
    filter(
      !is.na(capex_revision_percent),
      !is.na(queue_share_change_1yr)
    ),
  aes(
    x = capex_revision_percent,
    y = queue_share_change_1yr,
    color = technology
  )
) +
  geom_hline(
    yintercept = 0,
    linetype = "dashed"
  ) +
  geom_vline(
    xintercept = 0,
    linetype = "dashed"
  ) +
  geom_point(size = 3) +
  geom_smooth(
    method = "lm",
    se = FALSE
  ) +
  labs(
    title = "ATB CAPEX Forecast Revisions vs ERCOT Queue-Share Changes",
    subtitle = "Negative CAPEX revision = projected costs became more favorable",
    x = "2030 CAPEX Forecast Revision (%)",
    y = "Change in Queue Share One Year Later",
    color = "Technology"
  ) +
  theme_minimal()


# ------------------------------------------------------------
# STEP 79: Calculate pooled CAPEX correlations
# ------------------------------------------------------------

capex_analysis <- model_panel %>%
  filter(
    !is.na(CAPEX),
    !is.na(queue_share_lead4)
  )

cor(
  capex_analysis$CAPEX,
  capex_analysis$queue_share_lead4,
  use = "complete.obs"
)

capex_revision_analysis <- model_panel %>%
  filter(
    !is.na(capex_revision_percent),
    !is.na(queue_share_change_1yr)
  )

cor(
  capex_revision_analysis$capex_revision_percent,
  capex_revision_analysis$queue_share_change_1yr,
  use = "complete.obs"
)

# ------------------------------------------------------------
# STEP 80: Calculate correlations by technology
# ------------------------------------------------------------

CAPEX_correlations_by_technology <- model_panel %>%
  group_by(technology) %>%
  summarise(
    n_capex = sum(
      complete.cases(CAPEX, queue_share_lead4)
    ),
    
    capex_vs_future_share = ifelse(
      n_capex >= 3,
      cor(
        CAPEX,
        queue_share_lead4,
        use = "complete.obs"
      ),
      NA_real_
    ),
    
    n_revision = sum(
      complete.cases(
        capex_revision_percent,
        queue_share_change_1yr
      )
    ),
    
    revision_vs_share_change = ifelse(
      n_revision >= 3,
      cor(
        capex_revision_percent,
        queue_share_change_1yr,
        use = "complete.obs"
      ),
      NA_real_
    )
  )

CAPEX_correlations_by_technology


# ------------------------------------------------------------
# STEP 81: Plot LCOE vs next-year queue share
# ------------------------------------------------------------

ggplot(
  model_panel %>%
    filter(
      technology %in% c("Solar", "Wind"),
      !is.na(LCOE),
      !is.na(queue_share_lead4)
    ),
  aes(
    x = LCOE,
    y = queue_share_lead4,
    color = technology
  )
) +
  geom_point(size = 3) +
  geom_smooth(
    method = "lm",
    se = FALSE
  ) +
  labs(
    title = "2030 R&D LCOE vs Next-Year ERCOT Queue Share",
    x = "Projected 2030 LCOE ($/MWh)",
    y = "ERCOT Queue Share One Year Later",
    color = "Technology"
  ) +
  theme_minimal()


# ------------------------------------------------------------
# STEP 82: Plot LCOE revisions vs queue-share changes
# ------------------------------------------------------------

ggplot(
  model_panel %>%
    filter(
      technology %in% c("Solar", "Wind"),
      !is.na(lcoe_revision_percent),
      !is.na(queue_share_change_1yr)
    ),
  aes(
    x = lcoe_revision_percent,
    y = queue_share_change_1yr,
    color = technology
  )
) +
  geom_hline(
    yintercept = 0,
    linetype = "dashed"
  ) +
  geom_vline(
    xintercept = 0,
    linetype = "dashed"
  ) +
  geom_point(size = 3) +
  geom_smooth(
    method = "lm",
    se = FALSE
  ) +
  labs(
    title = "LCOE Forecast Revisions vs ERCOT Queue-Share Changes",
    subtitle = "Solar and Wind only",
    x = "2030 LCOE Forecast Revision (%)",
    y = "Change in Queue Share One Year Later",
    color = "Technology"
  ) +
  theme_minimal()


# ------------------------------------------------------------
# STEP 83: Create core descriptive analysis table
# ------------------------------------------------------------

descriptive_results <- model_panel %>%
  group_by(technology) %>%
  summarise(
    observations = n(),
    
    mean_queue_share =
      mean(queue_share, na.rm = TRUE),
    
    mean_future_queue_share =
      mean(queue_share_lead4, na.rm = TRUE),
    
    mean_CAPEX =
      mean(CAPEX, na.rm = TRUE),
    
    mean_CAPEX_revision =
      mean(capex_revision_percent, na.rm = TRUE),
    
    mean_LCOE =
      mean(LCOE, na.rm = TRUE),
    
    mean_LCOE_revision =
      mean(lcoe_revision_percent, na.rm = TRUE),
    
    mean_DAM_price =
      mean(avg_dam_price, na.rm = TRUE),
    
    mean_Henry_Hub =
      mean(henry_hub_price, na.rm = TRUE),
    
    mean_headroom =
      mean(firm_headroom_gw, na.rm = TRUE)
  )

descriptive_results


# ------------------------------------------------------------
# STEP 84: Export initial empirical results
# ------------------------------------------------------------

write.csv(
  CAPEX_correlations_by_technology,
  "research_outputs/CAPEX_correlations_by_technology.csv",
  row.names = FALSE
)

write.csv(
  descriptive_results,
  "research_outputs/descriptive_results.csv",
  row.names = FALSE
)


# ------------------------------------------------------------
# STEP 85: Aggregate ERCOT queue outcomes to annual frequency
# ------------------------------------------------------------

ERCOT_annual <- ERCOT_queue_long %>%
  group_by(
    year,
    technology
  ) %>%
  summarise(
    # Average quarterly share during the year
    avg_queue_share = mean(queue_share, na.rm = TRUE),
    
    # Total observed queue MW across the four quarterly snapshots
    total_queue_mw = sum(queue_mw, na.rm = TRUE),
    
    # Market environment during the year
    avg_dam_price = mean(avg_dam_price, na.rm = TRUE),
    avg_henry_hub_price = mean(henry_hub_price, na.rm = TRUE),
    avg_firm_headroom_gw = mean(firm_headroom_gw, na.rm = TRUE),
    avg_peak_load_mw = mean(peak_load_mw, na.rm = TRUE),
    
    .groups = "drop"
  )


# ------------------------------------------------------------
# STEP 86: Create annual next-year ERCOT outcomes
# ------------------------------------------------------------

ERCOT_annual <- ERCOT_annual %>%
  group_by(technology) %>%
  arrange(year, .by_group = TRUE) %>%
  mutate(
    next_year_queue_share = lead(avg_queue_share),
    
    next_year_share_change =
      next_year_queue_share - avg_queue_share
  ) %>%
  ungroup()


# ------------------------------------------------------------
# STEP 87: Join annual ERCOT outcomes to ATB forecasts
# ------------------------------------------------------------

ATB_ERCOT_annual <- ATB_2030_panel %>%
  left_join(
    ERCOT_annual,
    by = c(
      "atb_vintage" = "year",
      "technology" = "technology"
    )
  )

ATB_ERCOT_annual



# ------------------------------------------------------------
# STEP 88: Calculate annual CAPEX relationships
# ------------------------------------------------------------

pooled_capex_level_cor <- cor(
  ATB_ERCOT_annual$CAPEX,
  ATB_ERCOT_annual$next_year_queue_share,
  use = "complete.obs"
)

pooled_capex_revision_cor <- cor(
  ATB_ERCOT_annual$capex_revision_percent,
  ATB_ERCOT_annual$next_year_share_change,
  use = "complete.obs"
)

cat(
  "Pooled CAPEX vs next-year share:",
  round(pooled_capex_level_cor, 3),
  "\n"
)

cat(
  "Pooled CAPEX revision vs next-year share change:",
  round(pooled_capex_revision_cor, 3),
  "\n"
)


# ------------------------------------------------------------
# STEP 89: Calculate safe annual correlations by technology
# ------------------------------------------------------------

safe_cor <- function(x, y) {
  
  ok <- complete.cases(x, y)
  x <- x[ok]
  y <- y[ok]
  
  if (
    length(x) < 3 ||
    sd(x) == 0 ||
    sd(y) == 0
  ) {
    return(NA_real_)
  }
  
  cor(x, y)
}

annual_correlations <- ATB_ERCOT_annual %>%
  group_by(technology) %>%
  summarise(
    n_capex = sum(
      complete.cases(
        CAPEX,
        next_year_queue_share
      )
    ),
    
    capex_vs_future_share =
      safe_cor(
        CAPEX,
        next_year_queue_share
      ),
    
    n_revision = sum(
      complete.cases(
        capex_revision_percent,
        next_year_share_change
      )
    ),
    
    revision_vs_share_change =
      safe_cor(
        capex_revision_percent,
        next_year_share_change
      ),
    
    .groups = "drop"
  )

annual_correlations


# ------------------------------------------------------------
# STEP 90: Print complete annual correlation table
# ------------------------------------------------------------

annual_correlations %>%
  print(n = Inf, width = Inf)

# ------------------------------------------------------------
# STEP 91: Export annual ATB-ERCOT analysis
# ------------------------------------------------------------

write.csv(
  ATB_ERCOT_annual,
  "research_outputs/ATB_ERCOT_annual.csv",
  row.names = FALSE
)

write.csv(
  annual_correlations,
  "research_outputs/ATB_annual_correlations.csv",
  row.names = FALSE
)

# ------------------------------------------------------------
# STEP 92: Run quarterly market models by technology
# ------------------------------------------------------------

Gas_model <- lm(
  log_queue_mw ~
    price_lag1 +
    gasprice_lag1 +
    headroom_lag1 +
    time_trend,
  data = ERCOT_queue_long %>%
    filter(technology == "Gas")
)

Solar_model <- lm(
  log_queue_mw ~
    price_lag1 +
    gasprice_lag1 +
    headroom_lag1 +
    time_trend,
  data = ERCOT_queue_long %>%
    filter(technology == "Solar")
)

Battery_model <- lm(
  log_queue_mw ~
    price_lag1 +
    gasprice_lag1 +
    headroom_lag1 +
    time_trend,
  data = ERCOT_queue_long %>%
    filter(technology == "Battery")
)

Wind_model <- lm(
  log_queue_mw ~
    price_lag1 +
    gasprice_lag1 +
    headroom_lag1 +
    time_trend,
  data = ERCOT_queue_long %>%
    filter(technology == "Wind")
)

# ------------------------------------------------------------
# STEP 93: Inspect quarterly market-model results
# ------------------------------------------------------------

summary(Gas_model)
summary(Solar_model)
summary(Battery_model)
summary(Wind_model)


# ------------------------------------------------------------
# STEP 94: Compare 1-, 2-, and 4-quarter market lags
# ------------------------------------------------------------

Gas_lag1 <- lm(
  log_queue_mw ~ price_lag1 + gasprice_lag1 + headroom_lag1 + time_trend,
  data = ERCOT_queue_long %>% filter(technology == "Gas")
)

Gas_lag2 <- lm(
  log_queue_mw ~ price_lag2 + gasprice_lag2 + headroom_lag2 + time_trend,
  data = ERCOT_queue_long %>% filter(technology == "Gas")
)

Gas_lag4 <- lm(
  log_queue_mw ~ price_lag4 + gasprice_lag4 + headroom_lag4 + time_trend,
  data = ERCOT_queue_long %>% filter(technology == "Gas")
)

summary(Gas_lag1)
summary(Gas_lag2)
summary(Gas_lag4)


# ------------------------------------------------------------
# STEP 95: Compare Gas lag specifications compactly
# ------------------------------------------------------------

Gas_lag_comparison <- data.frame(
  lag = c("1 Quarter", "2 Quarters", "4 Quarters"),
  
  price_beta = c(
    coef(Gas_lag1)["price_lag1"],
    coef(Gas_lag2)["price_lag2"],
    coef(Gas_lag4)["price_lag4"]
  ),
  
  gas_price_beta = c(
    coef(Gas_lag1)["gasprice_lag1"],
    coef(Gas_lag2)["gasprice_lag2"],
    coef(Gas_lag4)["gasprice_lag4"]
  ),
  
  headroom_beta = c(
    coef(Gas_lag1)["headroom_lag1"],
    coef(Gas_lag2)["headroom_lag2"],
    coef(Gas_lag4)["headroom_lag4"]
  ),
  
  trend_beta = c(
    coef(Gas_lag1)["time_trend"],
    coef(Gas_lag2)["time_trend"],
    coef(Gas_lag4)["time_trend"]
  ),
  
  adjusted_R2 = c(
    summary(Gas_lag1)$adj.r.squared,
    summary(Gas_lag2)$adj.r.squared,
    summary(Gas_lag4)$adj.r.squared
  )
)

Gas_lag_comparison


# ------------------------------------------------------------
# STEP 96: Compare baseline market models across technologies
# ------------------------------------------------------------

Solar_model <- lm(
  log_queue_mw ~
    price_lag1 +
    gasprice_lag1 +
    headroom_lag1 +
    time_trend,
  data = ERCOT_queue_long %>%
    filter(technology == "Solar")
)

Battery_model <- lm(
  log_queue_mw ~
    price_lag1 +
    gasprice_lag1 +
    headroom_lag1 +
    time_trend,
  data = ERCOT_queue_long %>%
    filter(technology == "Battery")
)

Wind_model <- lm(
  log_queue_mw ~
    price_lag1 +
    gasprice_lag1 +
    headroom_lag1 +
    time_trend,
  data = ERCOT_queue_long %>%
    filter(technology == "Wind")
)

summary(Solar_model)
summary(Battery_model)
summary(Wind_model)


# ------------------------------------------------------------
# STEP 97: Create baseline queue-share models
# ------------------------------------------------------------

Gas_share_model <- lm(
  queue_share ~
    price_lag1 +
    gasprice_lag1 +
    headroom_lag1 +
    time_trend,
  data = ERCOT_queue_long %>%
    filter(technology == "Gas")
)

Solar_share_model <- lm(
  queue_share ~
    price_lag1 +
    gasprice_lag1 +
    headroom_lag1 +
    time_trend,
  data = ERCOT_queue_long %>%
    filter(technology == "Solar")
)

Battery_share_model <- lm(
  queue_share ~
    price_lag1 +
    gasprice_lag1 +
    headroom_lag1 +
    time_trend,
  data = ERCOT_queue_long %>%
    filter(technology == "Battery")
)

Wind_share_model <- lm(
  queue_share ~
    price_lag1 +
    gasprice_lag1 +
    headroom_lag1 +
    time_trend,
  data = ERCOT_queue_long %>%
    filter(technology == "Wind")
)

# ------------------------------------------------------------
# STEP 98: Inspect queue-share models
# ------------------------------------------------------------

summary(Gas_share_model)
summary(Solar_share_model)
summary(Battery_share_model)
summary(Wind_share_model)