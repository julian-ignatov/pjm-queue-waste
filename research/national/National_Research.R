# ============================================================
# NATIONAL INTERCONNECTION QUEUE RESEARCH
# STEP 1: Import original LBNL data
#
# Objective:
# Import the entire national project-level dataset and
# inspect its structure before cleaning or merging with ATB.
# ============================================================

library(readxl)
library(dplyr)

# ------------------------------------------------------------
# 1. Select the original LBNL Excel workbook
# ------------------------------------------------------------

# A file selection window will open.
# Select: LBNL_Ix_Queue_Data_File_thru2025.xlsx

lbnl_path <- file.choose()

# ------------------------------------------------------------
# 2. Import the complete project-level dataset
# ------------------------------------------------------------

# skip = 1 removes the workbook's navigation row.
# The second Excel row becomes the column header.

LBNL_raw <- read_excel(
  path = lbnl_path,
  sheet = "03. Complete Queue Data",
  skip = 1
)

# ------------------------------------------------------------
# 3. Inspect the imported data
# ------------------------------------------------------------

dim(LBNL_raw)

names(LBNL_raw)

head(LBNL_raw)

str(LBNL_raw)

# ------------------------------------------------------------
# 4. Verify geographic coverage
# ------------------------------------------------------------

LBNL_raw %>%
  count(region, sort = TRUE) %>%
  print(n = Inf)

# ------------------------------------------------------------
# 5. Inspect technology classifications
# ------------------------------------------------------------

LBNL_raw %>%
  count(type_clean, sort = TRUE) %>%
  print(n = Inf)

# ------------------------------------------------------------
# 6. Inspect the underlying hybrid classifications
# ------------------------------------------------------------

LBNL_raw %>%
  count(type_1, type_2, type_3, sort = TRUE) %>%
  print(n = Inf)

# ------------------------------------------------------------
# 7. Inspect interconnection request dates
# ------------------------------------------------------------

summary(LBNL_raw$q_date)

sum(is.na(LBNL_raw$q_date))

# ------------------------------------------------------------
# 8. Check project identifiers
# ------------------------------------------------------------

nrow(LBNL_raw)

n_distinct(LBNL_raw$q_id)

sum(is.na(LBNL_raw$q_id))

# Do not remove duplicates yet.
# Some project identifiers may be missing or reused.

# ------------------------------------------------------------
# 9. Preserve an untouched imported copy
# ------------------------------------------------------------

dir.create(
  "national_research",
  showWarnings = FALSE
)

saveRDS(
  LBNL_raw,
  "national_research/LBNL_raw.rds"
)

# ------------------------------------------------------------
# 10. Confirm import
# ------------------------------------------------------------

cat(
  "LBNL import completed.\n",
  "Rows:", nrow(LBNL_raw), "\n",
  "Columns:", ncol(LBNL_raw), "\n",
  "Regions:", n_distinct(LBNL_raw$region), "\n"
)


# ============================================================
# STEP 3: Establish national research coverage
#
# Purpose:
# Determine which regions have usable 2019-2025 observations.
# Do not delete, deduplicate, or overwrite LBNL_raw.
# ============================================================

library(dplyr)
library(lubridate)

# ------------------------------------------------------------
# 1. Audit request dates and research-period coverage by region
# ------------------------------------------------------------

region_coverage <- LBNL_raw %>%
  group_by(region) %>%
  summarise(
    total_records = n(),
    
    missing_request_dates = sum(is.na(q_date)),
    
    records_2019_2025 = sum(
      !is.na(q_date) &
        q_date >= as.Date("2019-01-01") &
        q_date < as.Date("2026-01-01")
    ),
    
    earliest_request = as.Date(min(q_date, na.rm = TRUE)),
    latest_request = as.Date(max(q_date, na.rm = TRUE)),
    
    .groups = "drop"
  )

print(region_coverage, n = Inf)


# ------------------------------------------------------------
# 2. Create a temporary research-period subset
# ------------------------------------------------------------

LBNL_2019_2025 <- LBNL_raw %>%
  filter(
    !is.na(q_date),
    q_date >= as.Date("2019-01-01"),
    q_date < as.Date("2026-01-01")
  )

# This is a new object.
# The original LBNL_raw remains untouched.


# ------------------------------------------------------------
# 3. Count projects by region and year
# ------------------------------------------------------------

region_year_audit <- LBNL_2019_2025 %>%
  mutate(year = year(q_date)) %>%
  count(region, year, name = "projects") %>%
  tidyr::pivot_wider(
    names_from = year,
    values_from = projects,
    values_fill = 0
  )

print(region_year_audit, n = Inf, width = Inf)


# ------------------------------------------------------------
# 4. Inspect project statuses
# ------------------------------------------------------------

status_audit <- LBNL_2019_2025 %>%
  count(q_status, name = "projects", sort = TRUE)

print(status_audit, n = Inf)


# ------------------------------------------------------------
# 5. Audit component capacity fields
# ------------------------------------------------------------

capacity_audit <- LBNL_2019_2025 %>%
  summarise(
    records = n(),
    missing_mw_1 = sum(is.na(mw_1)),
    nonmissing_mw_2 = sum(!is.na(mw_2)),
    nonmissing_mw_3 = sum(!is.na(mw_3)),
    negative_mw_1 = sum(mw_1 < 0, na.rm = TRUE),
    zero_mw_1 = sum(mw_1 == 0, na.rm = TRUE)
  )

print(capacity_audit)


# ------------------------------------------------------------
# 6. Confirm sample sizes
# ------------------------------------------------------------

cat(
  "\nRaw national records:", nrow(LBNL_raw),
  "\n2019-2025 records:", nrow(LBNL_2019_2025),
  "\nRegions retained:", n_distinct(LBNL_2019_2025$region),
  "\n"
)




# ============================================================
# STEP 4: NATIONAL LBNL REPORTING-COVERAGE AUDIT
#
# Objective:
# Investigate suspicious regional gaps before creating
# a monthly panel or merging with ATB.
#
# Do NOT delete projects.
# Do NOT create zero-filled months yet.
# Do NOT overwrite LBNL_raw.
# ============================================================

library(dplyr)
library(lubridate)
library(tidyr)

# ------------------------------------------------------------
# 1. Inspect reporting entities within each region
# ------------------------------------------------------------

entity_audit <- LBNL_2019_2025 %>%
  count(region, entity, name = "projects") %>%
  arrange(region, desc(projects))

print(entity_audit, n = Inf)


# ------------------------------------------------------------
# 2. Inspect entity-level reporting by year
#
# This checks whether a regional gap originates from
# one entity or affects all entities in that region.
# ------------------------------------------------------------

entity_year_audit <- LBNL_2019_2025 %>%
  mutate(year = lubridate::year(q_date)) %>%
  count(region, entity, year, name = "projects") %>%
  pivot_wider(
    names_from = year,
    values_from = projects,
    values_fill = 0
  ) %>%
  arrange(region, entity)

print(entity_year_audit, n = Inf, width = Inf)


# ------------------------------------------------------------
# 3. Inspect the final request date for each entity
# ------------------------------------------------------------

entity_date_audit <- LBNL_raw %>%
  group_by(region, entity) %>%
  summarise(
    total_projects = n(),
    valid_dates = sum(!is.na(q_date)),
    
    first_request = if (
      all(is.na(q_date))
    ) as.Date(NA) else min(as.Date(q_date), na.rm = TRUE),
    
    last_request = if (
      all(is.na(q_date))
    ) as.Date(NA) else max(as.Date(q_date), na.rm = TRUE),
    
    .groups = "drop"
  ) %>%
  arrange(region, desc(last_request))

print(entity_date_audit, n = Inf)


# ------------------------------------------------------------
# 4. Inspect monthly filing counts in suspicious regions
# ------------------------------------------------------------

monthly_coverage <- LBNL_2019_2025 %>%
  mutate(month = floor_date(q_date, "month")) %>%
  count(region, month, name = "projects") %>%
  arrange(region, month)

problem_regions <- c(
  "CAISO",
  "PJM",
  "MISO",
  "ISO-NE",
  "NYISO"
)

monthly_coverage %>%
  filter(
    region %in% problem_regions,
    month >= as.Date("2022-01-01")
  ) %>%
  print(n = Inf)


# ------------------------------------------------------------
# 5. Check whether q_year agrees with q_date
#
# If dates and years disagree, determine whether
# this is a data-definition issue.
# ------------------------------------------------------------

year_mismatch <- LBNL_raw %>%
  filter(
    !is.na(q_date),
    !is.na(q_year),
    lubridate::year(q_date) != q_year
  ) %>%
  select(
    q_id,
    region,
    entity,
    q_date,
    q_year,
    q_status
  )

cat(
  "\nRequest date/year mismatches:",
  nrow(year_mismatch),
  "\n"
)

print(head(year_mismatch, 20))


# ------------------------------------------------------------
# 6. Inspect the three negative-capacity records
# ------------------------------------------------------------

negative_capacity <- LBNL_2019_2025 %>%
  filter(mw_1 < 0) %>%
  select(
    q_id,
    region,
    entity,
    q_date,
    type_clean,
    mw_1,
    mw_2,
    mw_3
  )

print(negative_capacity, n = Inf)


# ------------------------------------------------------------
# 7. Confirm no records have been removed
# ------------------------------------------------------------

cat(
  "\nRaw records:", nrow(LBNL_raw),
  "\nResearch-period records:", nrow(LBNL_2019_2025),
  "\n"
)





# ============================================================
# STEP 5: BUILD NATIONAL LBNL RESEARCH PANEL
#
# Input:
#   LBNL_raw
#
# Outputs:
#   LBNL_national_clean
#   LBNL_national_monthly
#   LBNL_region_monthly
#
# Important:
# - Preserve all nine LBNL regions.
# - Keep hybrid technologies identifiable.
# - Do not deduplicate by q_id.
# - Do not invent zero-entry months.
# - Do not overwrite LBNL_raw.
# ============================================================

library(dplyr)
library(lubridate)
library(tidyr)

dir.create(
  "national_research",
  showWarnings = FALSE
)

# ------------------------------------------------------------
# 1. Build the 2019-2025 project-level research dataset
# ------------------------------------------------------------

LBNL_national_clean <- LBNL_raw %>%
  mutate(
    request_date = as.Date(q_date),
    request_year = year(request_date),
    month = floor_date(request_date, "month"),
    
    # Preserve the original technology classification.
    technology_original = type_clean,
    
    # Flag projects containing multiple technologies.
    is_hybrid = grepl(
      "+",
      type_clean,
      fixed = TRUE
    ),
    
    # Identify standalone technologies used in our
    # original ERCOT research.
    technology_group = case_when(
      type_clean == "Solar" ~ "Solar",
      type_clean == "Wind" ~ "Wind",
      type_clean == "Battery" ~ "Battery",
      type_clean == "Gas" ~ "Gas",
      
      # Keep hybrids separate rather than allocating
      # them to a single technology.
      is_hybrid ~ "Hybrid",
      
      TRUE ~ "Other Technology"
    ),
    
    # Retain the original MW field.
    mw_original = mw_1,
    
    # Flag invalid capacity without deleting the record.
    invalid_mw = is.na(mw_1) | mw_1 < 0,
    
    # Negative MW values should not reduce the
    # aggregate capacity of other projects.
    mw_valid = if_else(
      invalid_mw,
      NA_real_,
      as.numeric(mw_1)
    )
  ) %>%
  filter(
    !is.na(request_date),
    request_date >= as.Date("2019-01-01"),
    request_date < as.Date("2026-01-01")
  )

# ------------------------------------------------------------
# 2. Verify that the research sample was preserved
# ------------------------------------------------------------

stopifnot(
  nrow(LBNL_national_clean) ==
    nrow(LBNL_2019_2025)
)

stopifnot(
  n_distinct(LBNL_national_clean$region) == 9
)

cat(
  "Research records:",
  nrow(LBNL_national_clean),
  "\nRegions:",
  n_distinct(LBNL_national_clean$region),
  "\n"
)

# ------------------------------------------------------------
# 3. Audit the new technology groups
# ------------------------------------------------------------

technology_group_audit <- LBNL_national_clean %>%
  count(
    technology_group,
    name = "records",
    sort = TRUE
  )

print(technology_group_audit, n = Inf)

# ------------------------------------------------------------
# 4. Preserve detailed hybrid classifications
# ------------------------------------------------------------

hybrid_detail <- LBNL_national_clean %>%
  filter(is_hybrid) %>%
  count(
    technology_original,
    name = "records",
    sort = TRUE
  )

print(hybrid_detail, n = Inf)

# ------------------------------------------------------------
# 5. Audit invalid MW by technology and region
# ------------------------------------------------------------

capacity_quality <- LBNL_national_clean %>%
  group_by(
    region,
    technology_group
  ) %>%
  summarise(
    records = n(),
    invalid_mw_records = sum(invalid_mw),
    .groups = "drop"
  ) %>%
  arrange(
    region,
    technology_group
  )

print(capacity_quality, n = Inf)

# ------------------------------------------------------------
# 6. Build the region-entity-technology-month dataset
#
# Retaining entity is especially important for West
# and Southeast, which contain multiple reporting entities.
#
# Each record contributes exactly once to its original
# technology group.
# ------------------------------------------------------------

LBNL_national_monthly <- LBNL_national_clean %>%
  group_by(
    region,
    entity,
    month,
    technology_group,
    technology_original
  ) %>%
  summarise(
    new_project_count = n(),
    
    new_mw = sum(
      mw_valid,
      na.rm = TRUE
    ),
    
    invalid_mw_records = sum(invalid_mw),
    
    .groups = "drop"
  ) %>%
  arrange(
    region,
    entity,
    month,
    technology_group,
    technology_original
  )

# NOTE:
# No missing months have been converted to zero.
# new_mw = 0 can also occur if all capacity values
# were invalid, so retain invalid_mw_records.

# ------------------------------------------------------------
# 7. Create the region-technology-month analytical panel
#
# Keep the detailed entity-level panel above as the
# authoritative aggregation input.
# ------------------------------------------------------------

LBNL_region_monthly <- LBNL_national_monthly %>%
  group_by(
    region,
    month,
    technology_group
  ) %>%
  summarise(
    new_project_count = sum(new_project_count),
    new_mw = sum(new_mw),
    invalid_mw_records = sum(invalid_mw_records),
    
    .groups = "drop"
  ) %>%
  arrange(
    region,
    month,
    technology_group
  )

# ------------------------------------------------------------
# 8. Verify that every research record was counted once
# ------------------------------------------------------------

stopifnot(
  sum(LBNL_national_monthly$new_project_count) ==
    nrow(LBNL_national_clean)
)

stopifnot(
  sum(LBNL_region_monthly$new_project_count) ==
    nrow(LBNL_national_clean)
)

stopifnot(
  !anyDuplicated(
    LBNL_region_monthly[
      c("region", "month", "technology_group")
    ]
  )
)

cat(
  "\nProject-count reconciliation: PASSED",
  "\nMonthly entity-level rows:",
  nrow(LBNL_national_monthly),
  "\nMonthly regional rows:",
  nrow(LBNL_region_monthly),
  "\n"
)

# ------------------------------------------------------------
# 9. Compare national project counts by year
# ------------------------------------------------------------

national_year_check <- LBNL_region_monthly %>%
  mutate(year = year(month)) %>%
  group_by(region, year) %>%
  summarise(
    projects = sum(new_project_count),
    requested_mw = sum(new_mw),
    .groups = "drop"
  )

print(
  national_year_check,
  n = Inf
)

# ------------------------------------------------------------
# 10. Save the national research datasets
# ------------------------------------------------------------

saveRDS(
  LBNL_national_clean,
  "national_research/LBNL_national_clean.rds"
)

write.csv(
  LBNL_national_monthly,
  "national_research/LBNL_national_monthly.csv",
  row.names = FALSE
)

write.csv(
  LBNL_region_monthly,
  "national_research/LBNL_region_monthly.csv",
  row.names = FALSE
)

cat(
  "\nSTEP 5 COMPLETE:",
  "\nNational LBNL research datasets saved.",
  "\n"
)





# ============================================================
# STEP 6: AUDIT AND MERGE NATIONAL LBNL WITH ATB
#
# Inputs:
#   LBNL_region_monthly
#   ATB_2030_panel OR its previously exported CSV
#
# Outputs:
#   ATB_join_audit
#   National_LBNL_ATB_provisional
#
# IMPORTANT:
# This is a descriptive calendar-year merge.
# It is NOT yet approved for predictive modeling because
# ATB publication/availability dates are not established.
# ============================================================

library(dplyr)
library(lubridate)

dir.create(
  "national_research",
  showWarnings = FALSE
)

# ------------------------------------------------------------
# 1. Load the existing ATB technology-year panel
# ------------------------------------------------------------

# If ATB_2030_panel is already in your R environment,
# use it directly.
#
# Otherwise, select:
# research_outputs/ATB_2030_technology_year_panel.csv

if (exists("ATB_2030_panel")) {
  
  ATB_source <- ATB_2030_panel
  
  cat("Using ATB_2030_panel from R environment.\n")
  
} else {
  
  ATB_path <- file.choose()
  
  ATB_source <- read.csv(
    ATB_path,
    check.names = FALSE,
    stringsAsFactors = FALSE
  )
  
  cat("Imported ATB from:\n", ATB_path, "\n")
  
}

# ------------------------------------------------------------
# 2. Inspect ATB columns and source coverage
# ------------------------------------------------------------

cat("\nATB dimensions:\n")
print(dim(ATB_source))

cat("\nATB column names:\n")
print(names(ATB_source))

# The compact ATB panel must contain these join fields.

required_atb <- c(
  "atb_vintage",
  "technology",
  "CAPEX",
  "LCOE",
  "CF"
)

stopifnot(
  all(required_atb %in% names(ATB_source))
)

# ------------------------------------------------------------
# 3. Standardize the ATB join keys
# ------------------------------------------------------------

ATB_national <- ATB_source %>%
  mutate(
    atb_vintage = as.integer(atb_vintage),
    technology = trimws(as.character(technology))
  )

# ATB projections are national representative assumptions.
# Do NOT manufacture separate regional CAPEX estimates.

# STEP 6.3: Audit ATB join keys

ATB_national %>%
  count(atb_vintage, technology) %>%
  arrange(atb_vintage, technology) %>%
  as_tibble() %>%
  print(n = Inf)

# ------------------------------------------------------------
# 4. Audit join-key uniqueness
#
# Grain required:
# Exactly one row per technology x ATB vintage.
#
# Duplicate keys could multiply LBNL rows after joining.
# ------------------------------------------------------------

ATB_duplicate_keys <- ATB_national %>%
  count(
    atb_vintage,
    technology,
    name = "n"
  ) %>%
  filter(n > 1)

print(ATB_duplicate_keys, n = Inf)

stopifnot(
  nrow(ATB_duplicate_keys) == 0
)

cat("\nATB join-key uniqueness: PASSED\n")

# ------------------------------------------------------------
# 5. Audit ATB metric availability
#
# Missing CAPEX is not the same as CAPEX = 0.
# In particular, preserve known vintage gaps.
# ------------------------------------------------------------

ATB_metric_coverage <- ATB_national %>%
  transmute(
    atb_vintage,
    technology,
    CAPEX_available = !is.na(CAPEX),
    LCOE_available = !is.na(LCOE),
    CF_available = !is.na(CF)
  ) %>%
  arrange(technology, atb_vintage)

# Print all rows using tibble formatting
ATB_metric_coverage %>%
  as_tibble() %>%
  print(n = Inf)

# ------------------------------------------------------------
# 6. Prepare national LBNL monthly data
# ------------------------------------------------------------
ATB_national <- as_tibble(ATB_national)
LBNL_for_join <- LBNL_region_monthly %>%
  mutate(
    request_year = year(month)
  )

# Make sure the LBNL grain remains unique.

LBNL_duplicate_keys <- LBNL_for_join %>%
  count(
    region,
    month,
    technology_group,
    name = "n"
  ) %>%
  filter(n > 1)

stopifnot(
  nrow(LBNL_duplicate_keys) == 0
)

LBNL_rows_before <- nrow(LBNL_for_join)

LBNL_projects_before <- sum(
  LBNL_for_join$new_project_count
)

# ------------------------------------------------------------
# 7. Prepare a narrow ATB join table
#
# Keep the original ATB source object untouched.
# Preserve atb_vintage explicitly after the merge.
# ------------------------------------------------------------

ATB_join_table <- ATB_national %>%
  select(
    atb_vintage,
    technology,
    CAPEX,
    LCOE,
    CF,
    capex_revision_absolute,
    capex_revision_percent,
    lcoe_revision_absolute,
    lcoe_revision_percent
  ) %>%
  mutate(
    atb_vintage_matched = atb_vintage
  )

# ------------------------------------------------------------
# 8. Create the PROVISIONAL calendar-year merge
#
# Matches:
#   LBNL request year = ATB vintage
#   LBNL technology group = ATB technology
#
# IMPORTANT:
# This ignores the actual release date within each year.
# Do not use these variables for prediction yet.
#
# Hybrid and Other Technology rows stay in the dataset.
# They will have unmatched ATB variables.
# ------------------------------------------------------------

National_LBNL_ATB_provisional <- LBNL_for_join %>%
  left_join(
    ATB_join_table,
    by = c(
      "request_year" = "atb_vintage",
      "technology_group" = "technology"
    )
  ) %>%
  mutate(
    atb_join_status = case_when(
      technology_group == "Hybrid" ~
        "Hybrid - separate ATB treatment required",
      
      technology_group == "Other Technology" ~
        "Other technology - not mapped",
      
      is.na(atb_vintage_matched) ~
        "No matching ATB vintage",
      
      TRUE ~
        "Calendar-year match - publication date unverified"
    ),
    
    # Explicitly prohibit premature modeling approval.
    atb_point_in_time_validated = FALSE
  ) %>%
  arrange(
    region,
    month,
    technology_group
  )

# ------------------------------------------------------------
# 9. Confirm the merge did not multiply observations
# ------------------------------------------------------------

stopifnot(
  nrow(National_LBNL_ATB_provisional) ==
    LBNL_rows_before
)

stopifnot(
  sum(National_LBNL_ATB_provisional$new_project_count) ==
    LBNL_projects_before
)

stopifnot(
  !anyDuplicated(
    National_LBNL_ATB_provisional[
      c("region", "month", "technology_group")
    ]
  )
)

cat(
  "\nMERGE RECONCILIATION: PASSED",
  "\nRows before:", LBNL_rows_before,
  "\nRows after:", nrow(National_LBNL_ATB_provisional),
  "\nProjects before:", LBNL_projects_before,
  "\nProjects after:",
  sum(National_LBNL_ATB_provisional$new_project_count),
  "\n"
)

# ------------------------------------------------------------
# 10. Audit matches and missing economic variables
# ------------------------------------------------------------

ATB_join_audit <- National_LBNL_ATB_provisional %>%
  group_by(
    request_year,
    technology_group,
    atb_join_status
  ) %>%
  summarise(
    panel_rows = n(),
    
    projects = sum(new_project_count),
    
    CAPEX_rows = sum(!is.na(CAPEX)),
    
    LCOE_rows = sum(!is.na(LCOE)),
    
    CF_rows = sum(!is.na(CF)),
    
    .groups = "drop"
  ) %>%
  arrange(
    request_year,
    technology_group
  )

print(
  ATB_join_audit,
  n = Inf,
  width = Inf
)

# ------------------------------------------------------------
# 11. Inspect regional coverage after the merge
# ------------------------------------------------------------

regional_merge_audit <- National_LBNL_ATB_provisional %>%
  group_by(region) %>%
  summarise(
    panel_rows = n(),
    
    projects = sum(new_project_count),
    
    rows_with_CAPEX = sum(!is.na(CAPEX)),
    
    .groups = "drop"
  )

print(regional_merge_audit, n = Inf)

# ------------------------------------------------------------
# 12. Create an ATB publication-date checklist
#
# Do not invent release dates.
# We must establish the actual publication dates from
# authoritative ATB documentation before modeling.
# ------------------------------------------------------------

ATB_publication_audit <- ATB_national %>%
  distinct(atb_vintage) %>%
  arrange(atb_vintage) %>%
  mutate(
    publication_date = as.Date(NA),
    
    source_verified = FALSE
  )

print(ATB_publication_audit, n = Inf)

# ------------------------------------------------------------
# 13. Save the provisional research products
# ------------------------------------------------------------

write.csv(
  ATB_join_audit,
  "national_research/ATB_join_audit.csv",
  row.names = FALSE
)

write.csv(
  ATB_metric_coverage,
  "national_research/ATB_metric_coverage.csv",
  row.names = FALSE
)

write.csv(
  regional_merge_audit,
  "national_research/regional_merge_audit.csv",
  row.names = FALSE
)

write.csv(
  National_LBNL_ATB_provisional,
  "national_research/National_LBNL_ATB_provisional.csv",
  row.names = FALSE
)

saveRDS(
  National_LBNL_ATB_provisional,
  "national_research/National_LBNL_ATB_provisional.rds"
)

write.csv(
  ATB_publication_audit,
  "national_research/ATB_publication_audit.csv",
  row.names = FALSE
)

cat(
  "\nSTEP 6 COMPLETE:",
  "\nProvisional national LBNL-ATB merge saved.",
  "\nPublication-date validation still required.",
  "\n"
)










# ============================================================
# STEP 7A: ATB PUBLICATION-DATE CALENDAR
#
# Purpose:
# Record verified ATB release dates.
# Do not overwrite the provisional dataset.
#
# The 2025 release date remains unverified.
# ============================================================

library(dplyr)
library(tibble)

ATB_publication_calendar <- tibble(
  atb_vintage = 2021:2025,
  
  publication_date = as.Date(c(
    "2021-07-12",
    "2022-06-28",
    "2023-06-28",
    "2024-06-25",
    NA_character_
  )),
  
  release_date_verified = c(
    TRUE, TRUE, TRUE, TRUE, FALSE
  ),
  
  data_version_verified = FALSE
)

# Verify the calendar has one row per vintage.

stopifnot(
  !anyDuplicated(ATB_publication_calendar$atb_vintage)
)

print(ATB_publication_calendar, n = Inf)

# Export the documented publication calendar.

write.csv(
  ATB_publication_calendar,
  "national_research/ATB_publication_calendar.csv",
  row.names = FALSE
)

cat(
  "\nSTEP 7A COMPLETE.",
  "\nPublication calendar saved.",
  "\n2025 release and source-data versions still require verification.\n"
)



# ============================================================
# STEP 7B: COMPLETE ATB PUBLICATION CALENDAR
#
# Objective:
# Establish which ATB vintage was publicly available
# when each LBNL project entered the queue.
#
# Do not overwrite previous datasets.
# Do not merge economic variables yet.
# ============================================================

library(dplyr)
library(tidyr)
library(tibble)

# ------------------------------------------------------------
# 1. Extend the calendar to include 2019 and 2020
#
# 2019 and 2020 dates come from the official data catalog.
# 2025 was released in September 2026.
#
# File-version verification remains a separate task.
# ------------------------------------------------------------

ATB_publication_calendar_full <- tibble(
  atb_vintage = 2019:2025,
  
  publication_date = as.Date(c(
    "2019-07-23",
    "2020-07-28",
    "2021-07-12",
    "2022-06-28",
    "2023-06-28",
    "2024-06-25",
    "2026-09-02"
  )),
  
  release_date_verified = TRUE,
  
  data_version_verified = FALSE
)

print(ATB_publication_calendar_full, n = Inf)

# ------------------------------------------------------------
# 2. Verify that publication dates are ordered
# ------------------------------------------------------------

stopifnot(
  !anyDuplicated(
    ATB_publication_calendar_full$atb_vintage
  ),
  
  all(
    diff(
      ATB_publication_calendar_full$publication_date
    ) > 0
  )
)

cat("\nPublication calendar: PASSED\n")

# ------------------------------------------------------------
# 3. Create a project-level publication-date audit
#
# Match each project with the newest vintage available
# on its exact interconnection request date.
#
# This is only a vintage-availability audit.
# Actual ATB metrics will be merged later.
# ------------------------------------------------------------

ATB_project_availability <- LBNL_national_clean %>%
  mutate(
    project_row_id = row_number()
  ) %>%
  select(
    project_row_id,
    q_id,
    region,
    entity,
    request_date,
    technology_group
  ) %>%
  crossing(
    ATB_publication_calendar_full %>%
      select(
        atb_vintage,
        publication_date
      )
  ) %>%
  filter(
    publication_date <= request_date
  ) %>%
  group_by(project_row_id) %>%
  slice_max(
    order_by = publication_date,
    n = 1,
    with_ties = FALSE
  ) %>%
  ungroup()

# ------------------------------------------------------------
# 4. Restore projects predating the first ATB release
#
# A left join preserves every original project,
# including those without an available 2019-2025 vintage.
# ------------------------------------------------------------

ATB_project_availability <- LBNL_national_clean %>%
  mutate(
    project_row_id = row_number()
  ) %>%
  select(
    project_row_id,
    q_id,
    region,
    entity,
    request_date,
    technology_group
  ) %>%
  left_join(
    ATB_project_availability %>%
      select(
        project_row_id,
        atb_vintage,
        publication_date
      ),
    by = "project_row_id"
  )

stopifnot(
  nrow(ATB_project_availability) ==
    nrow(LBNL_national_clean)
)

# ------------------------------------------------------------
# 5. Audit which ATB vintage projects could have observed
# ------------------------------------------------------------

availability_audit <- ATB_project_availability %>%
  mutate(
    request_year = as.integer(
      format(request_date, "%Y")
    )
  ) %>%
  count(
    request_year,
    atb_vintage,
    name = "projects"
  ) %>%
  arrange(
    request_year,
    atb_vintage
  )

print(
  availability_audit,
  n = Inf
)

# ------------------------------------------------------------
# 6. Explicitly test that 2025 ATB was not available
# ------------------------------------------------------------

stopifnot(
  sum(
    ATB_project_availability$atb_vintage == 2025,
    na.rm = TRUE
  ) == 0
)

cat(
  "\n2025 ATB look-ahead test: PASSED",
  "\nNo historical project assigned 2025 ATB.\n"
)

# ------------------------------------------------------------
# 7. Summarize the 2025 projects
#
# All dated 2025 requests should match the latest
# previously published vintage, subject to verification
# of the source-data version.
# ------------------------------------------------------------

ATB_project_availability %>%
  filter(
    request_date >= as.Date("2025-01-01"),
    request_date < as.Date("2026-01-01")
  ) %>%
  count(
    atb_vintage,
    name = "projects"
  ) %>%
  print(n = Inf)

# ------------------------------------------------------------
# 8. Save the publication-date audit
# ------------------------------------------------------------

write.csv(
  ATB_publication_calendar_full,
  "national_research/ATB_publication_calendar_full.csv",
  row.names = FALSE
)

write.csv(
  availability_audit,
  "national_research/ATB_vintage_availability_audit.csv",
  row.names = FALSE
)

saveRDS(
  ATB_project_availability,
  "national_research/ATB_project_availability.rds"
)

cat(
  "\nSTEP 7B COMPLETE.",
  "\nHistorical ATB availability audited.",
  "\nNo economic variables merged yet.",
  "\n"
)





# ============================================================
# STEP 7C: RECOVER 2019-2020 ATB ECONOMICS
#
# Objective:
# Audit the original ATB observations from 2019 and 2020.
#
# Do not overwrite the existing ATB panel.
# Do not merge with LBNL yet.
# Do not assume pre-2021 resource classes are comparable.
# ============================================================

library(dplyr)
library(tibble)

# ------------------------------------------------------------
# 1. Load the full mapped ATB dataset
# ------------------------------------------------------------

# Use ATB_ercot if it is still in your R environment.
#
# Otherwise, select:
# research_outputs/ATB_ercot_full.csv
#
# Despite its name, this contains ATB technology records,
# not ERCOT-specific project observations.

if (exists("ATB_ercot")) {
  
  ATB_historical_source <- as_tibble(ATB_ercot)
  
} else {
  
  ATB_path <- file.choose()
  
  ATB_historical_source <- read.csv(
    ATB_path,
    check.names = FALSE,
    stringsAsFactors = FALSE
  ) %>%
    as_tibble()
  
}

# ------------------------------------------------------------
# 2. Verify required fields
# ------------------------------------------------------------

required_columns <- c(
  "atb_year",
  "queue_technology",
  "technology",
  "techdetail",
  "scenario",
  "core_metric_parameter",
  "core_metric_variable_num",
  "core_metric_case",
  "units",
  "value_num"
)

stopifnot(
  all(required_columns %in% names(ATB_historical_source))
)

# ------------------------------------------------------------
# 3. Extract 2019-2020 observations
#
# Preserve all configurations and scenarios for now.
# ------------------------------------------------------------

ATB_historical <- ATB_historical_source %>%
  mutate(
    atb_year = as.integer(atb_year),
    core_metric_variable_num =
      as.numeric(core_metric_variable_num),
    value_num = as.numeric(value_num)
  ) %>%
  filter(
    atb_year %in% c(2019, 2020),
    queue_technology %in%
      c("Solar", "Wind", "Gas", "Battery"),
    core_metric_variable_num == 2030,
    core_metric_parameter %in%
      c("CAPEX", "LCOE", "CF")
  )

cat(
  "\nHistorical ATB records:",
  nrow(ATB_historical),
  "\n"
)

# ------------------------------------------------------------
# 4. Audit scenarios and metric availability
# ------------------------------------------------------------

historical_metric_audit <- ATB_historical %>%
  group_by(
    atb_year,
    queue_technology,
    core_metric_parameter,
    scenario
  ) %>%
  summarise(
    records = n(),
    numeric_values = sum(!is.na(value_num)),
    configurations = n_distinct(techdetail),
    units = paste(
      sort(unique(na.omit(units))),
      collapse = " | "
    ),
    .groups = "drop"
  ) %>%
  arrange(
    atb_year,
    queue_technology,
    core_metric_parameter,
    scenario
  )

print(
  historical_metric_audit %>% as_tibble(),
  n = Inf,
  width = Inf
)

# ------------------------------------------------------------
# 5. Inspect technology configurations
#
# This tells us which historical technology definitions
# need crosswalks before entering the national panel.
# ------------------------------------------------------------

historical_configuration_audit <- ATB_historical %>%
  distinct(
    atb_year,
    queue_technology,
    technology,
    techdetail,
    techdetail2,
    resourcedetail,
    display_name
  ) %>%
  arrange(
    queue_technology,
    atb_year,
    techdetail
  )

print(
  historical_configuration_audit %>% as_tibble(),
  n = Inf,
  width = Inf
)

# ------------------------------------------------------------
# 6. Extract candidate central-scenario economics
#
# 2019 uses Mid.
# 2020 uses Moderate.
#
# Keep all configurations and financial cases.
# Selection will happen AFTER we inspect the audit.
# ------------------------------------------------------------

ATB_historical_candidates <- ATB_historical %>%
  filter(
    (atb_year == 2019 & scenario == "Mid") |
      (atb_year == 2020 & scenario == "Moderate")
  ) %>%
  select(
    atb_year,
    queue_technology,
    technology,
    techdetail,
    techdetail2,
    resourcedetail,
    display_name,
    scenario,
    core_metric_parameter,
    core_metric_case,
    crpyears,
    units,
    value_num
  ) %>%
  arrange(
    queue_technology,
    atb_year,
    core_metric_parameter,
    techdetail
  )

# ------------------------------------------------------------
# 7. Count candidate records before choosing configurations
# ------------------------------------------------------------

candidate_summary <- ATB_historical_candidates %>%
  group_by(
    atb_year,
    queue_technology,
    core_metric_parameter
  ) %>%
  summarise(
    candidate_rows = n(),
    numeric_values = sum(!is.na(value_num)),
    distinct_values = n_distinct(
      value_num,
      na.rm = TRUE
    ),
    .groups = "drop"
  )

print(
  candidate_summary %>% as_tibble(),
  n = Inf
)

# ------------------------------------------------------------
# 8. Save audit outputs
# ------------------------------------------------------------

dir.create(
  "national_research",
  showWarnings = FALSE
)

write.csv(
  historical_metric_audit,
  "national_research/ATB_2019_2020_metric_audit.csv",
  row.names = FALSE
)

write.csv(
  historical_configuration_audit,
  "national_research/ATB_2019_2020_configuration_audit.csv",
  row.names = FALSE
)

write.csv(
  ATB_historical_candidates,
  "national_research/ATB_2019_2020_candidates.csv",
  row.names = FALSE
)

cat(
  "\nSTEP 7C AUDIT COMPLETE.",
  "\nHistorical configurations and economics exported.",
  "\nNo LBNL merge performed.",
  "\n"
)






# ============================================================
# STEP 7D: HISTORICAL ATB CONFIGURATION SELECTION AUDIT
#
# Input:
#   ATB_historical_candidates
#
# Objective:
# Inspect the specific 2019-2020 configurations that could
# enter the national ATB panel.
#
# Do not merge with LBNL yet.
# Do not overwrite the existing ATB panel.
# ============================================================

library(dplyr)
library(tibble)

# ------------------------------------------------------------
# 1. Gas: inspect the established combined-cycle configuration
# ------------------------------------------------------------

Gas_historical_audit <- ATB_historical_candidates %>%
  filter(
    queue_technology == "Gas",
    techdetail == "CCAvgCF"
  ) %>%
  select(
    atb_year,
    techdetail,
    scenario,
    core_metric_parameter,
    core_metric_case,
    crpyears,
    units,
    value_num
  ) %>%
  arrange(
    atb_year,
    core_metric_parameter,
    core_metric_case,
    crpyears
  )

print(Gas_historical_audit, n = Inf, width = Inf)


# ------------------------------------------------------------
# 2. Battery: compare 2019 and 2020 configurations
#
# 2019 duration is unspecified in techdetail.
# 2020 provides an explicit 4-hour configuration.
# ------------------------------------------------------------

Battery_historical_audit <- ATB_historical_candidates %>%
  filter(
    queue_technology == "Battery",
    atb_year == 2019 |
      (atb_year == 2020 &
         techdetail == "4Hr Battery Storage")
  ) %>%
  select(
    atb_year,
    techdetail,
    scenario,
    core_metric_parameter,
    core_metric_case,
    crpyears,
    units,
    value_num
  ) %>%
  arrange(
    atb_year,
    core_metric_parameter,
    core_metric_case,
    crpyears
  )

print(Battery_historical_audit, n = Inf, width = Inf)


# ------------------------------------------------------------
# 3. Solar: inspect all five historical locations
#
# Do not choose a location merely because its name
# resembles a region in the LBNL dataset.
# ------------------------------------------------------------

Solar_historical_audit <- ATB_historical_candidates %>%
  filter(
    queue_technology == "Solar"
  ) %>%
  select(
    atb_year,
    techdetail,
    core_metric_parameter,
    core_metric_case,
    crpyears,
    units,
    value_num
  ) %>%
  arrange(
    atb_year,
    core_metric_parameter,
    techdetail,
    core_metric_case
  )

print(Solar_historical_audit, n = Inf, width = Inf)


# ------------------------------------------------------------
# 4. Wind: inspect all ten historical resource groups
# ------------------------------------------------------------

Wind_historical_audit <- ATB_historical_candidates %>%
  filter(
    queue_technology == "Wind"
  ) %>%
  select(
    atb_year,
    techdetail,
    core_metric_parameter,
    core_metric_case,
    crpyears,
    units,
    value_num
  ) %>%
  arrange(
    atb_year,
    core_metric_parameter,
    techdetail,
    core_metric_case
  )

print(Wind_historical_audit, n = Inf, width = Inf)


# ------------------------------------------------------------
# 5. Check how many records exist within each candidate
#
# This prevents us from assuming that one configuration
# automatically corresponds to one numerical value.
# ------------------------------------------------------------

historical_key_audit <- ATB_historical_candidates %>%
  group_by(
    atb_year,
    queue_technology,
    techdetail,
    core_metric_parameter,
    core_metric_case,
    crpyears
  ) %>%
  summarise(
    records = n(),
    distinct_values = n_distinct(value_num, na.rm = TRUE),
    .groups = "drop"
  ) %>%
  filter(
    records > 1 | distinct_values > 1
  )

print(historical_key_audit, n = Inf, width = Inf)


# ------------------------------------------------------------
# 6. Save compact selection audits
# ------------------------------------------------------------

dir.create(
  "national_research",
  showWarnings = FALSE
)

write.csv(
  Gas_historical_audit,
  "national_research/ATB_historical_Gas_audit.csv",
  row.names = FALSE
)

write.csv(
  Battery_historical_audit,
  "national_research/ATB_historical_Battery_audit.csv",
  row.names = FALSE
)

write.csv(
  Solar_historical_audit,
  "national_research/ATB_historical_Solar_audit.csv",
  row.names = FALSE
)

write.csv(
  Wind_historical_audit,
  "national_research/ATB_historical_Wind_audit.csv",
  row.names = FALSE
)

write.csv(
  historical_key_audit,
  "national_research/ATB_historical_key_audit.csv",
  row.names = FALSE
)

cat(
  "\nSTEP 7D COMPLETE.",
  "\nHistorical configuration audits saved.",
  "\n"
)







# ============================================================
# STEP 7E: HISTORICAL ATB COMPARABILITY CHECK
#
# Objective:
# Determine whether one technology-level value can be
# selected without arbitrarily choosing a resource class.
#
# No merge yet.
# ============================================================

library(dplyr)

# ------------------------------------------------------------
# 1. Select a consistent financial case and recovery period
#
# Use R&D and 30 years for this comparability audit.
# This matches the baseline used in our existing ATB panel.
# ------------------------------------------------------------

ATB_historical_standard <- ATB_historical_candidates %>%
  filter(
    core_metric_case == "R&D",
    crpyears == "30"
  )

# ------------------------------------------------------------
# 2. Audit distinct economic values across configurations
#
# A result of 1 means all selected configurations share
# the same value for that metric and vintage.
#
# More than 1 means a representative configuration or
# aggregation method must be justified.
# ------------------------------------------------------------

historical_comparability <- ATB_historical_standard %>%
  group_by(
    atb_year,
    queue_technology,
    core_metric_parameter
  ) %>%
  summarise(
    configurations = n_distinct(techdetail),
    
    distinct_values = n_distinct(
      value_num,
      na.rm = TRUE
    ),
    
    min_value = min(value_num, na.rm = TRUE),
    
    max_value = max(value_num, na.rm = TRUE),
    
    .groups = "drop"
  ) %>%
  arrange(
    queue_technology,
    atb_year,
    core_metric_parameter
  )

print(
  historical_comparability %>% tibble::as_tibble(),
  n = Inf
)

# ------------------------------------------------------------
# 3. Verify the Gas and Battery candidate selections
# ------------------------------------------------------------

selected_gas_battery <- ATB_historical_standard %>%
  filter(
    (queue_technology == "Gas" &
       techdetail == "CCAvgCF") |
      
      (queue_technology == "Battery" &
         (
           atb_year == 2019 |
             (atb_year == 2020 &
                techdetail == "4Hr Battery Storage")
         ))
  )

gas_battery_check <- selected_gas_battery %>%
  count(
    atb_year,
    queue_technology,
    core_metric_parameter,
    name = "records"
  )

print(gas_battery_check, n = Inf)

stopifnot(
  all(gas_battery_check$records == 1)
)

cat(
  "\nGas and Battery candidate uniqueness: PASSED\n"
)

# ------------------------------------------------------------
# 4. Save the comparability audit
# ------------------------------------------------------------

write.csv(
  historical_comparability,
  "national_research/ATB_historical_comparability.csv",
  row.names = FALSE
)

cat("\nSTEP 7E COMPLETE.\n")





# ============================================================
# STEP 7F: BUILD 2019-2020 HISTORICAL ATB PANEL
#
# Input:
#   ATB_historical_standard
#
# Output:
#   ATB_historical_panel
#
# Grain:
#   One row per technology x ATB vintage
#
# No LBNL merge yet.
# ============================================================

library(dplyr)
library(tidyr)
library(tibble)

dir.create(
  "national_research",
  showWarnings = FALSE
)

# ------------------------------------------------------------
# 1. Select historical configurations
#
# Gas: CCAvgCF
# Battery: 2019 unspecified; 2020 four-hour
# Solar: CAPEX only, because all locations agree
# Wind: 2019 CAPEX only, because all groups agree
#
# Other ambiguous metrics remain missing.
# ------------------------------------------------------------

ATB_historical_selected <- ATB_historical_standard %>%
  filter(
    
    # Gas: established combined-cycle configuration
    (
      queue_technology == "Gas" &
        techdetail == "CCAvgCF"
    ) |
      
      # Battery: retain the documented configurations
      (
        queue_technology == "Battery" &
          (
            atb_year == 2019 |
              (
                atb_year == 2020 &
                  techdetail == "4Hr Battery Storage"
              )
          )
      ) |
      
      # Solar: location-invariant CAPEX
      (
        queue_technology == "Solar" &
          core_metric_parameter == "CAPEX"
      ) |
      
      # Wind: 2019 resource-invariant CAPEX
      (
        queue_technology == "Wind" &
          atb_year == 2019 &
          core_metric_parameter == "CAPEX"
      )
    
  ) %>%
  select(
    atb_year,
    queue_technology,
    core_metric_parameter,
    units,
    value_num
  )

# ------------------------------------------------------------
# 2. Verify selected values are unambiguous
#
# Multiple source records are acceptable ONLY when
# they contain the same numeric value and units.
# ------------------------------------------------------------

selection_audit <- ATB_historical_selected %>%
  group_by(
    atb_year,
    queue_technology,
    core_metric_parameter
  ) %>%
  summarise(
    source_records = n(),
    
    distinct_values = n_distinct(
      value_num,
      na.rm = TRUE
    ),
    
    distinct_units = n_distinct(units),
    
    value = first(value_num),
    
    .groups = "drop"
  )

print(selection_audit, n = Inf)

stopifnot(
  all(selection_audit$distinct_values == 1),
  all(selection_audit$distinct_units == 1),
  all(!is.na(selection_audit$value))
)

cat("\nHistorical metric selection: PASSED\n")

# ------------------------------------------------------------
# 3. Create the complete historical technology-vintage grid
#
# This guarantees eight rows even when a metric
# cannot be selected.
# ------------------------------------------------------------

ATB_historical_grid <- tidyr::expand_grid(
  atb_vintage = 2019:2020,
  
  technology = c(
    "Battery",
    "Gas",
    "Solar",
    "Wind"
  )
)

# ------------------------------------------------------------
# 4. Convert selected metrics to wide format
#
# CAPEX, LCOE, and CF become separate columns.
# ------------------------------------------------------------

ATB_historical_wide <- selection_audit %>%
  transmute(
    atb_vintage = atb_year,
    technology = queue_technology,
    metric = core_metric_parameter,
    value
  ) %>%
  pivot_wider(
    names_from = metric,
    values_from = value
  )

# ------------------------------------------------------------
# 5. Build the historical panel
#
# Explicitly record comparability limitations.
# ------------------------------------------------------------

ATB_historical_panel <- ATB_historical_grid %>%
  left_join(
    ATB_historical_wide,
    by = c(
      "atb_vintage",
      "technology"
    )
  ) %>%
  mutate(
    
    representative_configuration = case_when(
      
      technology == "Battery" &
        atb_vintage == 2019 ~
        "Battery - duration unspecified",
      
      technology == "Battery" &
        atb_vintage == 2020 ~
        "4-Hour Battery Storage",
      
      technology == "Gas" ~
        "F-Frame Combined Cycle - CCAvgCF",
      
      technology == "Solar" ~
        "Historical location-based Utility PV",
      
      technology == "Wind" ~
        "Historical LTRG resource classes"
      
    ),
    
    capex_comparability = case_when(
      
      technology == "Battery" &
        atb_vintage == 2019 ~
        "Duration unspecified - structural warning",
      
      technology == "Solar" ~
        "Location-invariant CAPEX - cross-vintage break",
      
      technology == "Wind" &
        atb_vintage == 2019 ~
        "Resource-invariant CAPEX - cross-vintage break",
      
      technology == "Wind" &
        atb_vintage == 2020 ~
        "Unresolved - multiple resource CAPEX values",
      
      technology == "Gas" ~
        "Documented combined-cycle crosswalk",
      
      TRUE ~
        "Selected historical configuration"
      
    ),
    
    # Original publication dates must still be checked
    # against the exact source-file versions.
    
    data_version_verified = FALSE
    
  ) %>%
  arrange(
    atb_vintage,
    technology
  )

# ------------------------------------------------------------
# 6. Validate historical panel grain
# ------------------------------------------------------------

stopifnot(
  nrow(ATB_historical_panel) == 8
)

stopifnot(
  !anyDuplicated(
    ATB_historical_panel[
      c("atb_vintage", "technology")
    ]
  )
)

# Verify that unresolved 2020 Wind CAPEX is missing.

stopifnot(
  is.na(
    ATB_historical_panel$CAPEX[
      ATB_historical_panel$atb_vintage == 2020 &
        ATB_historical_panel$technology == "Wind"
    ]
  )
)

# ------------------------------------------------------------
# 7. Display the historical panel
# ------------------------------------------------------------

print(
  ATB_historical_panel,
  n = Inf,
  width = Inf
)

# ------------------------------------------------------------
# 8. Export the historical panel
# ------------------------------------------------------------

write.csv(
  ATB_historical_panel,
  "national_research/ATB_historical_2019_2020_panel.csv",
  row.names = FALSE
)

saveRDS(
  ATB_historical_panel,
  "national_research/ATB_historical_2019_2020_panel.rds"
)

cat(
  "\nSTEP 7F COMPLETE.",
  "\nHistorical ATB rows:",
  nrow(ATB_historical_panel),
  "\nNo LBNL merge performed.",
  "\n"
)









# ============================================================
# STEP 7G: NATIONAL POINT-IN-TIME LBNL-ATB MERGE
#
# Objective:
# Combine historical and modern ATB economics and assign
# the latest available vintage to each LBNL project.
#
# Outputs:
#   ATB_combined_panel
#   National_LBNL_ATB_project
#   National_ATB_merge_audit
#
# IMPORTANT:
# - Preserve all 19,794 LBNL records.
# - Preserve hybrid projects.
# - Do not impute missing economics.
# - Do not overwrite previous datasets.
# - Publication dates are aligned, but source-file version
#   verification remains pending.
# ============================================================

library(dplyr)
library(tidyr)
library(tibble)
library(lubridate)

dir.create(
  "national_research",
  showWarnings = FALSE
)

# ------------------------------------------------------------
# 1. Verify the required R objects exist
# ------------------------------------------------------------

required_objects <- c(
  "ATB_historical_panel",
  "ATB_national",
  "ATB_project_availability",
  "LBNL_national_clean"
)

stopifnot(
  all(vapply(
    required_objects,
    exists,
    logical(1),
    inherits = TRUE
  ))
)

# ------------------------------------------------------------
# 2. Standardize the historical ATB panel
#
# Keep only the columns needed for this first merge.
# Retain the historical comparability descriptions.
# ------------------------------------------------------------

ATB_old <- ATB_historical_panel %>%
  transmute(
    atb_vintage = as.integer(atb_vintage),
    technology = as.character(technology),
    
    CAPEX = as.numeric(CAPEX),
    LCOE = as.numeric(LCOE),
    CF = as.numeric(CF),
    
    representative_configuration,
    capex_comparability,
    
    data_version_verified = FALSE
  )

# ------------------------------------------------------------
# 3. Standardize the 2021-2025 ATB panel
#
# Its source CSV is the compact panel built in the
# original ATB script.
#
# We do not assume missing metrics are zero.
# ------------------------------------------------------------

ATB_new <- ATB_national %>%
  filter(
    atb_vintage >= 2021,
    atb_vintage <= 2025
  ) %>%
  transmute(
    atb_vintage = as.integer(atb_vintage),
    technology = as.character(technology),
    
    CAPEX = as.numeric(CAPEX),
    LCOE = as.numeric(LCOE),
    CF = as.numeric(CF),
    
    representative_configuration = case_when(
      technology == "Battery" ~
        "4-Hour Battery Storage",
      
      technology == "Gas" ~
        "F-Frame Combined Cycle",
      
      technology == "Solar" ~
        "Class 5 Utility PV",
      
      technology == "Wind" ~
        "Class 4 Land-Based Wind",
      
      TRUE ~
        "Unknown"
    ),
    
    capex_comparability = case_when(
      technology == "Battery" &
        atb_vintage == 2023 ~
        "CAPEX unavailable - do not substitute OCC",
      
      technology == "Battery" ~
        "4-hour configuration; verify vintage consistency",
      
      technology == "Gas" ~
        "Documented combined-cycle crosswalk",
      
      technology == "Solar" ~
        "Class 5 series; break relative to 2019-2020",
      
      technology == "Wind" ~
        "Class 4 series; break relative to 2019-2020",
      
      TRUE ~
        "Unresolved"
    ),
    
    data_version_verified = FALSE
  )

# ------------------------------------------------------------
# 4. Combine the seven ATB vintages
#
# Required grain:
# One row per technology x ATB vintage.
# ------------------------------------------------------------

ATB_combined_panel <- bind_rows(
  ATB_old,
  ATB_new
) %>%
  arrange(
    atb_vintage,
    technology
  )

# ------------------------------------------------------------
# 5. Validate the combined ATB panel
# ------------------------------------------------------------

stopifnot(
  nrow(ATB_combined_panel) == 28
)

ATB_duplicate_check <- ATB_combined_panel %>%
  count(
    atb_vintage,
    technology,
    name = "n"
  ) %>%
  filter(n > 1)

stopifnot(
  nrow(ATB_duplicate_check) == 0
)

stopifnot(
  identical(
    sort(unique(ATB_combined_panel$atb_vintage)),
    2019:2025
  )
)

cat(
  "\nCOMBINED ATB VALIDATION: PASSED",
  "\nATB rows:", nrow(ATB_combined_panel),
  "\n"
)

# ------------------------------------------------------------
# 6. Prepare the project-level LBNL dataset
#
# project_row_id is an internal row identifier.
# Do not use q_id as the unique join key because it
# is not globally unique in the original workbook.
# ------------------------------------------------------------

LBNL_project_for_join <- LBNL_national_clean %>%
  mutate(
    project_row_id = row_number()
  )

# Check that the availability audit has exactly one
# assignment per project.

stopifnot(
  nrow(ATB_project_availability) ==
    nrow(LBNL_project_for_join)
)

stopifnot(
  !anyDuplicated(
    ATB_project_availability$project_row_id
  )
)

# Check that availability assignments refer to the
# correct original project and request date.

availability_identity_check <- LBNL_project_for_join %>%
  select(
    project_row_id,
    q_id,
    region,
    entity,
    request_date
  ) %>%
  left_join(
    ATB_project_availability %>%
      select(
        project_row_id,
        q_id,
        region,
        entity,
        request_date
      ),
    by = "project_row_id",
    suffix = c("_lbnl", "_audit")
  )

stopifnot(
  all(
    availability_identity_check$q_id_lbnl ==
      availability_identity_check$q_id_audit
  ),
  all(
    availability_identity_check$region_lbnl ==
      availability_identity_check$region_audit
  ),
  all(
    coalesce(
      availability_identity_check$entity_lbnl,
      "<MISSING>"
    ) ==
      coalesce(
        availability_identity_check$entity_audit,
        "<MISSING>"
      )
  ),
  all(
    availability_identity_check$request_date_lbnl ==
      availability_identity_check$request_date_audit
  )
)

cat("\nProject identity check: PASSED\n")

# ------------------------------------------------------------
# 7. Attach the previously audited ATB vintage assignment
#
# This preserves all LBNL project records.
# ------------------------------------------------------------

LBNL_with_vintage <- LBNL_project_for_join %>%
  left_join(
    ATB_project_availability %>%
      select(
        project_row_id,
        atb_vintage,
        publication_date
      ),
    by = "project_row_id"
  )

# ------------------------------------------------------------
# 8. Join historical ATB economics
#
# Matching keys:
#   ATB vintage available at request date
#   Technology group
#
# Hybrids and Other Technology remain unmatched.
# ------------------------------------------------------------

National_LBNL_ATB_project <- LBNL_with_vintage %>%
  left_join(
    ATB_combined_panel,
    by = c(
      "atb_vintage" = "atb_vintage",
      "technology_group" = "technology"
    )
  ) %>%
  mutate(
    atb_join_status = case_when(
      
      is.na(atb_vintage) ~
        "Request predates first available ATB vintage",
      
      technology_group == "Hybrid" ~
        "Hybrid - ATB component mapping required",
      
      technology_group == "Other Technology" ~
        "Other technology - not mapped",
      
      is.na(representative_configuration) ~
        "ATB technology-vintage match unavailable",
      
      TRUE ~
        "ATB vintage matched - data version unverified"
    ),
    
    # Matching the publication year/date is not sufficient
    # to certify the exact underlying source-file version.
    
    atb_source_version_validated = FALSE
  )

# ------------------------------------------------------------
# 9. Validate there is NO future-vintage leakage
# ------------------------------------------------------------

stopifnot(
  all(
    is.na(National_LBNL_ATB_project$publication_date) |
      National_LBNL_ATB_project$publication_date <=
      National_LBNL_ATB_project$request_date
  )
)

stopifnot(
  sum(
    National_LBNL_ATB_project$atb_vintage == 2025,
    na.rm = TRUE
  ) == 0
)

cat("\nATB publication-date alignment: PASSED\n")

# ------------------------------------------------------------
# 10. Reconcile project counts
#
# The merge must not duplicate or remove LBNL records.
# ------------------------------------------------------------

stopifnot(
  nrow(National_LBNL_ATB_project) ==
    nrow(LBNL_project_for_join)
)

stopifnot(
  nrow(National_LBNL_ATB_project) == 19794
)

stopifnot(
  !anyDuplicated(
    National_LBNL_ATB_project$project_row_id
  )
)

cat(
  "\nPROJECT-LEVEL MERGE RECONCILIATION: PASSED",
  "\nProjects before:", nrow(LBNL_project_for_join),
  "\nProjects after:", nrow(National_LBNL_ATB_project),
  "\n"
)

# ------------------------------------------------------------
# 11. Audit actual ATB metric availability
#
# A successful vintage match does not guarantee CAPEX
# or other economic metrics are available.
# ------------------------------------------------------------

National_ATB_merge_audit <- National_LBNL_ATB_project %>%
  mutate(
    request_year = year(request_date)
  ) %>%
  group_by(
    request_year,
    technology_group,
    atb_vintage,
    atb_join_status
  ) %>%
  summarise(
    projects = n(),
    
    CAPEX_available = sum(!is.na(CAPEX)),
    
    LCOE_available = sum(!is.na(LCOE)),
    
    CF_available = sum(!is.na(CF)),
    
    .groups = "drop"
  ) %>%
  arrange(
    request_year,
    technology_group,
    atb_vintage
  )

print(
  National_ATB_merge_audit %>%
    as_tibble(),
  n = Inf,
  width = Inf
)

# ------------------------------------------------------------
# 12. Audit ATB coverage by region
# ------------------------------------------------------------

regional_ATB_coverage <- National_LBNL_ATB_project %>%
  group_by(region) %>%
  summarise(
    projects = n(),
    
    matched_vintage =
      sum(!is.na(atb_vintage)),
    
    CAPEX_available =
      sum(!is.na(CAPEX)),
    
    .groups = "drop"
  )

print(regional_ATB_coverage, n = Inf)

# ------------------------------------------------------------
# 13. Export the combined ATB and project-level datasets
# ------------------------------------------------------------

write.csv(
  ATB_combined_panel,
  "national_research/ATB_combined_2019_2025.csv",
  row.names = FALSE
)

saveRDS(
  ATB_combined_panel,
  "national_research/ATB_combined_2019_2025.rds"
)

write.csv(
  National_LBNL_ATB_project,
  "national_research/National_LBNL_ATB_project.csv",
  row.names = FALSE
)

saveRDS(
  National_LBNL_ATB_project,
  "national_research/National_LBNL_ATB_project.rds"
)

write.csv(
  National_ATB_merge_audit,
  "national_research/National_ATB_merge_audit.csv",
  row.names = FALSE
)

write.csv(
  regional_ATB_coverage,
  "national_research/regional_ATB_coverage.csv",
  row.names = FALSE
)

cat(
  "\nSTEP 7G COMPLETE.",
  "\nPublication-aligned project-level dataset saved.",
  "\nSource-file version certification remains pending.",
  "\n"
)







# ============================================================
# STEP 7H: BUILD PUBLICATION-ALIGNED NATIONAL MONTHLY PANEL
#
# Input:
#   National_LBNL_ATB_project
#
# Outputs:
#   National_ATB_monthly_entity
#   National_ATB_monthly_region
#
# IMPORTANT:
# - Preserve separate ATB vintages within a month.
# - Do not average CAPEX across projects.
# - Do not create zero-filled months.
# - Do not drop hybrids or missing economics.
# - Do not overwrite the project-level dataset.
# ============================================================

library(dplyr)
library(lubridate)
library(tibble)

dir.create(
  "national_research",
  showWarnings = FALSE
)

# ------------------------------------------------------------
# 1. Verify the input dataset
# ------------------------------------------------------------

stopifnot(
  exists("National_LBNL_ATB_project"),
  nrow(National_LBNL_ATB_project) == 19794
)

# ------------------------------------------------------------
# 2. Create entity-level monthly panel
#
# One row represents:
# region x entity x technology x month x ATB vintage
#
# Missing ATB vintages are preserved as their own group.
# ------------------------------------------------------------

National_ATB_monthly_entity <- National_LBNL_ATB_project %>%
  mutate(
    month = as.Date(floor_date(request_date, "month"))
  ) %>%
  group_by(
    region,
    entity,
    technology_group,
    month,
    atb_vintage
  ) %>%
  summarise(
    
    new_project_count = n(),
    
    # Count projects with valid capacity.
    valid_mw_records = sum(!is.na(mw_valid)),
    
    invalid_mw_records = sum(is.na(mw_valid)),
    
    # If every MW observation is invalid, return NA.
    new_mw = if (
      all(is.na(mw_valid))
    ) NA_real_ else sum(mw_valid, na.rm = TRUE),
    
    # CAPEX is an ATB assumption, not a project-level
    # measurement. It must be consistent within this group.
    capex_distinct = n_distinct(CAPEX, na.rm = TRUE),
    
    CAPEX = if (
      all(is.na(CAPEX))
    ) NA_real_ else first(CAPEX[!is.na(CAPEX)]),
    
    LCOE = if (
      all(is.na(LCOE))
    ) NA_real_ else first(LCOE[!is.na(LCOE)]),
    
    CF = if (
      all(is.na(CF))
    ) NA_real_ else first(CF[!is.na(CF)]),
    
    projects_with_CAPEX = sum(!is.na(CAPEX)),
    
    .groups = "drop"
  ) %>%
  arrange(
    region,
    entity,
    month,
    technology_group,
    atb_vintage
  )

# A technology-vintage group cannot contain
# conflicting CAPEX estimates.

stopifnot(
  all(National_ATB_monthly_entity$capex_distinct <= 1)
)

# ------------------------------------------------------------
# 3. Build region-level panel
#
# Keep ATB vintage in the grain.
# Do not merge different vintages together.
# ------------------------------------------------------------

National_ATB_monthly_region <- National_ATB_monthly_entity %>%
  group_by(
    region,
    technology_group,
    month,
    atb_vintage
  ) %>%
  summarise(
    
    new_project_count = sum(new_project_count),
    
    valid_mw_records = sum(valid_mw_records),
    
    invalid_mw_records = sum(invalid_mw_records),
    
    new_mw = if (
      all(is.na(new_mw))
    ) NA_real_ else sum(new_mw, na.rm = TRUE),
    
    capex_distinct = n_distinct(CAPEX, na.rm = TRUE),
    
    CAPEX = if (
      all(is.na(CAPEX))
    ) NA_real_ else first(CAPEX[!is.na(CAPEX)]),
    
    LCOE = if (
      all(is.na(LCOE))
    ) NA_real_ else first(LCOE[!is.na(LCOE)]),
    
    CF = if (
      all(is.na(CF))
    ) NA_real_ else first(CF[!is.na(CF)]),
    
    projects_with_CAPEX = sum(projects_with_CAPEX),
    
    .groups = "drop"
  ) %>%
  arrange(
    region,
    month,
    technology_group,
    atb_vintage
  )

stopifnot(
  all(National_ATB_monthly_region$capex_distinct <= 1)
)

# ------------------------------------------------------------
# 4. Reconcile project counts at all three levels
# ------------------------------------------------------------

project_total <- nrow(National_LBNL_ATB_project)

entity_total <- sum(
  National_ATB_monthly_entity$new_project_count
)

region_total <- sum(
  National_ATB_monthly_region$new_project_count
)

stopifnot(
  project_total == entity_total,
  project_total == region_total
)

cat(
  "\nMONTHLY RECONCILIATION: PASSED",
  "\nProject-level records:", project_total,
  "\nEntity-level project total:", entity_total,
  "\nRegion-level project total:", region_total,
  "\nEntity panel rows:", nrow(National_ATB_monthly_entity),
  "\nRegion panel rows:", nrow(National_ATB_monthly_region),
  "\n"
)

# ------------------------------------------------------------
# 5. Audit months containing multiple ATB vintages
#
# These should occur around publication dates.
# ------------------------------------------------------------

mixed_vintage_months <- National_ATB_monthly_region %>%
  group_by(
    region,
    technology_group,
    month
  ) %>%
  summarise(
    vintage_count = n_distinct(atb_vintage, na.rm = TRUE),
    projects = sum(new_project_count),
    .groups = "drop"
  ) %>%
  filter(vintage_count > 1) %>%
  arrange(month, region, technology_group)

print(mixed_vintage_months, n = Inf)

# ------------------------------------------------------------
# 6. Check uniqueness at the intended grain
# ------------------------------------------------------------

duplicate_monthly_keys <- National_ATB_monthly_region %>%
  count(
    region,
    technology_group,
    month,
    atb_vintage,
    name = "n"
  ) %>%
  filter(n > 1)

stopifnot(
  nrow(duplicate_monthly_keys) == 0
)

cat("\nMonthly grain uniqueness: PASSED\n")

# ------------------------------------------------------------
# 7. Save the datasets
# ------------------------------------------------------------

write.csv(
  National_ATB_monthly_entity,
  "national_research/National_ATB_monthly_entity.csv",
  row.names = FALSE
)

write.csv(
  National_ATB_monthly_region,
  "national_research/National_ATB_monthly_region.csv",
  row.names = FALSE
)

write.csv(
  mixed_vintage_months,
  "national_research/ATB_mixed_vintage_months.csv",
  row.names = FALSE
)

saveRDS(
  National_ATB_monthly_region,
  "national_research/National_ATB_monthly_region.rds"
)

cat(
  "\nSTEP 7H COMPLETE.",
  "\nPublication-aligned monthly datasets saved.",
  "\n"
)



# ============================================================
# STEP 8: NATIONAL QUEUE + ATB MODELING FOUNDATION
#
# Inputs:
#   LBNL_region_monthly
#   ATB_combined_panel
#   ATB_publication_calendar_full
#   National_LBNL_ATB_project
#
# Outputs:
#   National_queue_outcomes
#   National_ATB_month_start
#   National_model_foundation
#
# RULES:
# - One row per region x technology x month.
# - No outcome duplication.
# - No artificial zero-entry months.
# - No future ATB information.
# - No missing-value imputation.
# - No modeling approval yet.
# ============================================================

library(dplyr)
library(tidyr)
library(tibble)
library(lubridate)

dir.create(
  "national_research",
  showWarnings = FALSE
)

# ------------------------------------------------------------
# 1. Verify required objects
# ------------------------------------------------------------

required_objects <- c(
  "LBNL_region_monthly",
  "ATB_combined_panel",
  "ATB_publication_calendar_full",
  "National_LBNL_ATB_project"
)

stopifnot(
  all(vapply(
    required_objects,
    exists,
    logical(1),
    inherits = TRUE
  ))
)

# ------------------------------------------------------------
# 2. Create authoritative monthly queue outcomes
#
# Grain:
# Region x technology x month.
#
# IMPORTANT:
# Take outcomes from the original LBNL monthly panel,
# NOT from the split-vintage ATB panel.
# ------------------------------------------------------------

National_queue_outcomes <- LBNL_region_monthly %>%
  transmute(
    region,
    technology_group,
    month = as.Date(month),
    
    new_project_count,
    new_mw,
    invalid_mw_records
  ) %>%
  arrange(
    region,
    technology_group,
    month
  )

# ------------------------------------------------------------
# 3. Validate outcome uniqueness and reconciliation
# ------------------------------------------------------------

stopifnot(
  nrow(National_queue_outcomes) == 2167,
  
  !anyDuplicated(
    National_queue_outcomes[
      c("region", "technology_group", "month")
    ]
  ),
  
  sum(National_queue_outcomes$new_project_count) ==
    nrow(National_LBNL_ATB_project)
)

cat(
  "\nQUEUE OUTCOMES: PASSED",
  "\nRows:", nrow(National_queue_outcomes),
  "\nProjects:",
  sum(National_queue_outcomes$new_project_count),
  "\n"
)

# ------------------------------------------------------------
# 4. Build the monthly ATB availability calendar
#
# A vintage is eligible only if it was released
# BEFORE OR ON the first day of the month.
#
# This is intentionally conservative.
# ------------------------------------------------------------

month_calendar <- tibble(
  month = seq(
    as.Date("2019-01-01"),
    as.Date("2025-12-01"),
    by = "month"
  )
) %>%
  mutate(
    month_id = row_number()
  )

# Create all eligible month-vintage combinations.

eligible_ATB_months <- tidyr::crossing(
  month_calendar,
  
  ATB_publication_calendar_full %>%
    select(
      atb_vintage,
      publication_date
    )
) %>%
  filter(
    publication_date <= month
  ) %>%
  group_by(month_id) %>%
  slice_max(
    order_by = publication_date,
    n = 1,
    with_ties = FALSE
  ) %>%
  ungroup()

# Preserve months before the first ATB release.

ATB_month_calendar <- month_calendar %>%
  left_join(
    eligible_ATB_months %>%
      select(
        month_id,
        atb_vintage,
        publication_date
      ),
    by = "month_id"
  ) %>%
  select(
    month,
    atb_vintage,
    publication_date
  )

# ------------------------------------------------------------
# 5. Validate monthly availability
# ------------------------------------------------------------

stopifnot(
  nrow(ATB_month_calendar) == 84,
  
  !anyDuplicated(ATB_month_calendar$month),
  
  all(
    is.na(ATB_month_calendar$publication_date) |
      ATB_month_calendar$publication_date <=
      ATB_month_calendar$month
  ),
  
  sum(
    ATB_month_calendar$atb_vintage == 2025,
    na.rm = TRUE
  ) == 0
)

cat("\nMONTH-START ATB CALENDAR: PASSED\n")

# ------------------------------------------------------------
# 6. Attach month-start vintage to queue outcomes
# ------------------------------------------------------------

National_ATB_month_start <- National_queue_outcomes %>%
  select(
    region,
    technology_group,
    month
  ) %>%
  left_join(
    ATB_month_calendar,
    by = "month"
  )

# ------------------------------------------------------------
# 7. Join ATB economics using unique technology-vintage keys
# ------------------------------------------------------------

stopifnot(
  !anyDuplicated(
    ATB_combined_panel[
      c("atb_vintage", "technology")
    ]
  )
)

National_ATB_month_start <- National_ATB_month_start %>%
  left_join(
    ATB_combined_panel %>%
      select(
        atb_vintage,
        technology,
        CAPEX,
        LCOE,
        CF,
        representative_configuration,
        capex_comparability,
        data_version_verified
      ),
    
    by = c(
      "atb_vintage" = "atb_vintage",
      "technology_group" = "technology"
    )
  )

# ------------------------------------------------------------
# 8. Add explicit ATB availability classifications
# ------------------------------------------------------------

National_ATB_month_start <- National_ATB_month_start %>%
  mutate(
    atb_information_status = case_when(
      
      is.na(atb_vintage) ~
        "Before first included ATB publication",
      
      technology_group == "Hybrid" ~
        "Hybrid - component economics unresolved",
      
      technology_group == "Other Technology" ~
        "Other technology - not mapped",
      
      is.na(CAPEX) ~
        "Vintage available - CAPEX unresolved",
      
      TRUE ~
        "CAPEX available - source version unverified"
    )
  )

# ------------------------------------------------------------
# 9. Merge the separate outcome and information tables
#
# Exactly one row per region x technology x month.
# ------------------------------------------------------------

National_model_foundation <- National_queue_outcomes %>%
  left_join(
    National_ATB_month_start,
    
    by = c(
      "region",
      "technology_group",
      "month"
    )
  ) %>%
  mutate(
    
    # We have only created rows with observed requests.
    # Zero-entry months have NOT been assessed.
    
    observation_status = "Observed request month",
    
    # Reporting coverage is not yet fully certified.
    reporting_coverage_verified = FALSE,
    
    # Application-window eligibility is pending.
    application_window_verified = FALSE,
    
    # Exact ATB source-file versions remain unverified.
    atb_source_version_validated = FALSE,
    
    # Explicitly prevent premature modeling approval.
    model_ready = FALSE
    
  ) %>%
  arrange(
    region,
    month,
    technology_group
  )

# ------------------------------------------------------------
# 10. Validate the final merge
# ------------------------------------------------------------

stopifnot(
  nrow(National_model_foundation) ==
    nrow(National_queue_outcomes),
  
  !anyDuplicated(
    National_model_foundation[
      c("region", "technology_group", "month")
    ]
  ),
  
  sum(National_model_foundation$new_project_count) ==
    19794,
  
  all(
    is.na(National_model_foundation$publication_date) |
      National_model_foundation$publication_date <=
      National_model_foundation$month
  ),
  
  sum(
    National_model_foundation$atb_vintage == 2025,
    na.rm = TRUE
  ) == 0
)

cat(
  "\nFINAL FOUNDATION RECONCILIATION: PASSED",
  "\nRows:", nrow(National_model_foundation),
  "\nProjects:",
  sum(National_model_foundation$new_project_count),
  "\n"
)

# ------------------------------------------------------------
# 11. Audit ATB availability in the final foundation
# ------------------------------------------------------------

foundation_coverage <- National_model_foundation %>%
  group_by(
    atb_vintage,
    technology_group,
    atb_information_status
  ) %>%
  summarise(
    panel_rows = n(),
    
    projects = sum(new_project_count),
    
    CAPEX_rows = sum(!is.na(CAPEX)),
    
    .groups = "drop"
  ) %>%
  arrange(
    atb_vintage,
    technology_group
  )

print(
  foundation_coverage,
  n = Inf,
  width = Inf
)

# ------------------------------------------------------------
# 12. Inspect ATB publication-month handling
#
# These dates should NOT receive their newly released
# ATB vintage until the following calendar month.
# ------------------------------------------------------------

publication_month_check <- ATB_month_calendar %>%
  filter(
    month %in% as.Date(c(
      "2020-07-01",
      "2021-07-01",
      "2022-06-01",
      "2023-06-01",
      "2024-06-01",
      "2025-01-01"
    ))
  )

print(
  publication_month_check,
  n = Inf
)

# ------------------------------------------------------------
# 13. Export final foundation and its audits
# ------------------------------------------------------------

write.csv(
  National_queue_outcomes,
  "national_research/National_queue_outcomes.csv",
  row.names = FALSE
)

write.csv(
  National_ATB_month_start,
  "national_research/National_ATB_month_start.csv",
  row.names = FALSE
)

write.csv(
  ATB_month_calendar,
  "national_research/ATB_month_calendar.csv",
  row.names = FALSE
)

write.csv(
  National_model_foundation,
  "national_research/National_model_foundation.csv",
  row.names = FALSE
)

saveRDS(
  National_model_foundation,
  "national_research/National_model_foundation.rds"
)

write.csv(
  foundation_coverage,
  "national_research/foundation_coverage.csv",
  row.names = FALSE
)

cat(
  "\nSTEP 8 COMPLETE.",
  "\nNational modeling foundation saved.",
  "\nReporting coverage, application windows and",
  "\nATB source versions remain pending validation.",
  "\n"
)