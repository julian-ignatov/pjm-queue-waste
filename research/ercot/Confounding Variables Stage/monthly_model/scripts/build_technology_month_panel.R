# build_technology_month_panel.R
# Canonical ERCOT technology x calendar-month panel, 2019-01 .. 2025-12.
# DATA CONSTRUCTION ONLY: no regressions, no model choices.
#
# Sources (read-only, never modified):
#   1. Stage 1/RawData/LBNL_Ix_Queue_Data_File_thru2025.xlsx  sheet "03. Complete Queue Data"
#      -> project-level queue records; q_date = interconnection request date (queue entry)
#   2. Stage 2.5/rawdata/ERCOT_stage1_queue_merged_monthly.csv   (monthly market variables; also the
#      reference monthly queue series the existing quarterly file was built from)
#   3. Stage 2.5/rawdata/ERCOT_stage1_queue_merged_quarterly.csv (reconciliation target)
#   4. Confounding Variables Stage/atb_insight/data/ATB_ERCOT_annual_merged.csv (ATB technology x vintage panel)
#   5. Confounding Variables Stage/atb_insight/tables/T_queue_outcomes.csv / data/ERCOT_queue_annual.csv (annual targets)
suppressMessages({library(data.table); library(readxl); library(nanoparquet)})
ROOT <- here::here("research/ercot")
OUT  <- file.path(ROOT, "Confounding Variables Stage/monthly_model/data"); DIAG <- file.path(ROOT, "Confounding Variables Stage/monthly_model/diagnostics")
dir.create(OUT, showWarnings = FALSE, recursive = TRUE); dir.create(DIAG, showWarnings = FALSE, recursive = TRUE)
TECHS <- c("Solar", "Wind", "Battery", "Gas")
log_lines <- character(0); say <- function(...) { s <- sprintf(...); cat(s, "\n"); log_lines <<- c(log_lines, s) }

# ---------------------------------------------------------------------------
# 1. Project-level LBNL queue records for ERCOT
# ---------------------------------------------------------------------------
xl <- Sys.getenv("LBNL_XLSX", here::here("data/raw/LBNL_Ix_Queue_Data_File_thru2025.xlsx"))
raw <- as.data.table(read_excel(xl, sheet = "03. Complete Queue Data", skip = 1, guess_max = 50000))
e <- raw[region == "ERCOT"]
e[, q_date := as.IDate(q_date)]
say("LBNL rows total: %d; ERCOT rows: %d", nrow(raw), nrow(e))
say("ERCOT rows with missing q_date (undatable, excluded): %d", sum(is.na(e$q_date)))
undated <- e[is.na(q_date), .(n = .N, mw_1 = sum(mw_1, na.rm = TRUE)), by = .(type_clean, q_status)][order(-n)]
fwrite(undated, file.path(DIAG, "undated_ercot_rows.csv"))

# --- duplicate / re-filing checks (before aggregation) ---
say("Duplicate q_id among dated ERCOT rows: %d", sum(duplicated(e[!is.na(q_date), q_id])))
say("q_id missing / 'not assigned': %d", sum(is.na(e$q_id) | e$q_id %in% c("", "not assigned")))
say("Exact duplicate records (q_id, q_date, type_clean, mw_1): %d",
    nrow(e[!is.na(q_date)][, .N, by = .(q_id, q_date, type_clean, mw_1)][N > 1]))
# possible re-filings: same non-empty project_name + type_clean, different q_id
rf <- e[!is.na(q_date) & !is.na(project_name) & project_name != "" & q_date >= as.IDate("2019-01-01"),
        .(n_ids = uniqueN(q_id), mw = sum(mw_1, na.rm = TRUE), dates = paste(sort(unique(q_date)), collapse = "|")),
        by = .(project_name, type_clean)][n_ids > 1]
say("Same project_name + type with >1 q_id (possible re-filings, 2019+): %d groups, %d extra rows",
    nrow(rf), sum(rf$n_ids - 1))
fwrite(rf, file.path(DIAG, "possible_refilings_same_name.csv"))
# same POI + type + mw_1 within 2 years, different q_id (weaker heuristic)
rp <- e[!is.na(q_date) & !is.na(poi_name) & poi_name != "" & q_date >= as.IDate("2019-01-01"),
        .(n_ids = uniqueN(q_id), span_days = as.integer(max(q_date) - min(q_date))), by = .(poi_name, type_clean, mw_1)][n_ids > 1]
say("Same poi_name + type + mw_1 with >1 q_id (2019+): %d groups (%d with span <= 730 days)", nrow(rp), sum(rp$span_days <= 730))
fwrite(rp, file.path(DIAG, "possible_refilings_same_poi_mw.csv"))

# ---------------------------------------------------------------------------
# 2. Technology mapping = existing project convention (verified to reproduce the
#    existing monthly file exactly): standalone type_clean in {Solar, Wind, Battery, Gas},
#    capacity = mw_1, all q_status and project_type values, month of q_date.
#    Hybrids (Solar+Battery, Wind+Battery) are NOT in the four-technology totals.
# ---------------------------------------------------------------------------
w <- e[!is.na(q_date) & q_date >= as.IDate("2019-01-01") & q_date <= as.IDate("2025-12-31")]
w[, `:=`(year = year(q_date), month = month(q_date))]
w[, year_month := sprintf("%04d-%02d", year, month)]
say("Dated ERCOT rows 2019-2025: %d; of which four-tech standalone: %d; hybrids Solar+Battery: %d, Wind+Battery: %d; other types: %d",
    nrow(w), sum(w$type_clean %in% TECHS), sum(w$type_clean == "Solar+Battery"), sum(w$type_clean == "Wind+Battery"),
    sum(!w$type_clean %in% c(TECHS, "Solar+Battery", "Wind+Battery")))
fwrite(w[, .N, by = .(type_clean, year)][order(type_clean, year)], file.path(DIAG, "type_clean_by_year.csv"))

four <- w[type_clean %in% TECHS]
agg <- four[, .(new_project_count = .N, new_mw = sum(mw_1), avg_project_mw = mean(mw_1), median_project_mw = median(mw_1),
                min_project_mw = min(mw_1), max_project_mw = max(mw_1)), by = .(technology = type_clean, year_month)]
# full grid with explicit zeros
grid <- CJ(technology = TECHS, year_month = sprintf("%04d-%02d", rep(2019:2025, each = 12), 1:12))
p <- merge(grid, agg, by = c("technology", "year_month"), all.x = TRUE)
p[is.na(new_project_count), `:=`(new_project_count = 0L, new_mw = 0)]
# avg/median stay NA for zero-entry months (no projects to average)
p[, `:=`(total_fourtech_mw = sum(new_mw), total_fourtech_projects = sum(new_project_count)), by = year_month]
p[, queue_share_mw := fifelse(total_fourtech_mw > 0, new_mw / total_fourtech_mw, NA_real_)]
p[, queue_share_projects := fifelse(total_fourtech_projects > 0, new_project_count / total_fourtech_projects, NA_real_)]
# hybrid memo columns (same month; NOT in denominators)
hyb <- w[type_clean %in% c("Solar+Battery", "Wind+Battery"),
         .(hybrid_projects = .N, hybrid_mw1 = sum(mw_1)), by = .(technology = fifelse(type_clean == "Solar+Battery", "Solar", "Wind"), year_month)]
p <- merge(p, hyb, by = c("technology", "year_month"), all.x = TRUE)
p[technology %in% c("Solar", "Wind") & is.na(hybrid_projects), `:=`(hybrid_projects = 0L, hybrid_mw1 = 0)]
setnames(p, c("hybrid_projects", "hybrid_mw1"), c("memo_hybrid_projects_excluded", "memo_hybrid_mw1_excluded"))
# date fields
p[, `:=`(year = as.integer(substr(year_month, 1, 4)), month = as.integer(substr(year_month, 6, 7)))]
p[, quarter := sprintf("%d-Q%d", year, (month - 1L) %/% 3L + 1L)]
p[, month_index := (year - 2019L) * 12L + month]
p[, month_start := as.IDate(sprintf("%s-01", year_month))]
p[, month_end := as.IDate(sprintf("%s-01", year_month)) + as.integer(days_in_month <- c(31, 28 + (year %% 4 == 0), 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[month]) - 1L]

# ---------------------------------------------------------------------------
# 3. Monthly market variables from the existing merged monthly source (highest valid frequency)
# ---------------------------------------------------------------------------
mkt <- fread(file.path(ROOT, "Stage 2.5/rawdata/ERCOT_stage1_queue_merged_monthly.csv"))
mkt <- mkt[, .(year_month = month, avg_dam_price, henry_hub_price, firm_headroom_gw, peak_load_mw, avg_load_mw,
               installed_gas_mw = gas_mw, installed_solar_mw = solar_mw, installed_wind_mw = wind_mw, installed_storage_mw = storage_mw,
               ref_new_gas_mw = new_gas_mw, ref_new_solar_mw = new_solar_mw, ref_new_battery_mw = new_battery_mw, ref_new_wind_mw = new_wind_mw)]
p <- merge(p, mkt[, !c("ref_new_gas_mw", "ref_new_solar_mw", "ref_new_battery_mw", "ref_new_wind_mw")], by = "year_month", all.x = TRUE)

# ---------------------------------------------------------------------------
# 4. ATB step function by public availability date
#    Dataset publication dates from OSTI/OEDI records (2019-2024). 2025: NREL states assumptions
#    "as of July 10, 2025"; exact posting date not verified -> ASSUMED 2025-08-01 (flagged).
#    Convention: a vintage is available to a month only if released on or before the first day
#    of that month (so every entry decision in the month post-dates the release).
# ---------------------------------------------------------------------------
rel <- data.table(atb_vintage = 2019:2025,
                  atb_release_date = as.IDate(c("2019-07-24", "2020-07-28", "2021-07-12", "2022-06-01", "2023-06-09", "2024-06-24", "2025-08-01")),
                  atb_release_source = c("OSTI 1544562 (dataset publication date)", "OSTI 1644189", "OSTI 1807473 / OEDI 4129",
                                         "OSTI 1871952 / OEDI 5716", "OSTI 1987306 / OEDI 5865 (launch webinar 2023-07-24)",
                                         "OSTI 2377191 / OEDI 6006 (webinar 2024-07-23)", "ASSUMED: NREL assumptions dated 2025-07-10; posting date unverified"))
fwrite(rel, file.path(OUT, "atb_release_dates.csv"))
atb <- fread(file.path(ROOT, "Confounding Variables Stage/atb_insight/data/ATB_ERCOT_annual_merged.csv"))
keep <- c("technology", "atb_vintage", "CAPEX", "CAPEX_2023usd", "OCC", "LCOE", "LCOE_policy", "FOM", "CF", "FCR", "WACC_real",
          "tc_wedge", "tc_wedge_pct", "capex_rel_gas", "capex_rel_median", "capex_rank", "lcoe_rel_solar_wind",
          "lcoe_policy_rel_solar_wind", "capex_per_mwh_yr", "revpct_CAPEX", "revpct_CAPEX_2023usd", "revpct_LCOE",
          "gap_CAPEX", "gap_LCOE", "capex_slope_pct", "lcoe_slope_pct", "policy_case", "dollar_year")
atb <- atb[, ..keep]
setnames(atb, c("CAPEX", "CAPEX_2023usd", "OCC", "LCOE", "LCOE_policy", "FOM", "CF", "FCR", "WACC_real", "tc_wedge", "tc_wedge_pct",
                "capex_rel_gas", "capex_rel_median", "capex_rank", "lcoe_rel_solar_wind", "lcoe_policy_rel_solar_wind", "capex_per_mwh_yr",
                "revpct_CAPEX", "revpct_CAPEX_2023usd", "revpct_LCOE", "gap_CAPEX", "gap_LCOE", "capex_slope_pct", "lcoe_slope_pct", "policy_case", "dollar_year"),
         c("capex_2030_nominal", "capex_2030_real", "occ_2030_nominal", "lcoe_2030_rd", "lcoe_2030_policy", "fom_2030", "capacity_factor_2030",
           "fcr_2030", "real_wacc_2030", "tax_credit_wedge", "tax_credit_wedge_pct", "capex_rel_gas", "capex_rel_median", "capex_rank",
           "lcoe_rel_solar_wind_rd", "lcoe_rel_solar_wind_policy", "capex_per_mwh_yr", "capex_revision_pct", "capex_revision_real_pct",
           "lcoe_revision_pct", "capex_revision_gap_years", "lcoe_revision_gap_years", "capex_slope_2030_2040_pct", "lcoe_slope_2030_2040_pct",
           "atb_policy_case", "atb_dollar_year"))
# Structural missingness already encoded upstream (Solar/Wind vintages < 2021 absent; Battery 2023 CAPEX NA; Battery CF NA;
# Gas LCOE only 2019-2020). Nothing is imputed here.
p[, atb_vintage_available := sapply(month_start, function(d) { v <- rel[atb_release_date <= d, atb_vintage]; if (length(v)) max(v) else NA_integer_ })]
p <- merge(p, rel[, .(atb_vintage_available = atb_vintage, atb_release_date)], by = "atb_vintage_available", all.x = TRUE)
p[, months_since_atb_release := fifelse(is.na(atb_release_date), NA_integer_,
                                        (year - year(atb_release_date)) * 12L + (month - month(atb_release_date)))]
p[, atb_release_in_month := as.integer(sapply(seq_len(.N), function(i) any(rel$atb_release_date >= month_start[i] & rel$atb_release_date <= month_end[i])))]
setorder(p, technology, month_start)
# first month in which a vintage is available (the step); identical to the "true observation" flag for the ATB block
p[, atb_new_vintage_month := as.integer(!is.na(atb_vintage_available) & (is.na(shift(atb_vintage_available)) | atb_vintage_available != shift(atb_vintage_available))), by = technology]
p <- merge(p, atb, by.x = c("technology", "atb_vintage_available"), by.y = c("technology", "atb_vintage"), all.x = TRUE)
# ATB is an annual step function: one true observation per (technology, vintage) block
setorder(p, technology, month_start)
p[, atb_obs_flag := atb_new_vintage_month]

setcolorder(p, c("technology", "year_month", "year", "month", "quarter", "month_index", "month_start", "month_end",
                 "new_project_count", "new_mw", "queue_share_mw", "queue_share_projects", "avg_project_mw", "median_project_mw",
                 "min_project_mw", "max_project_mw", "total_fourtech_mw", "total_fourtech_projects",
                 "memo_hybrid_projects_excluded", "memo_hybrid_mw1_excluded",
                 "avg_dam_price", "henry_hub_price", "firm_headroom_gw", "peak_load_mw", "avg_load_mw",
                 "installed_gas_mw", "installed_solar_mw", "installed_wind_mw", "installed_storage_mw",
                 "atb_vintage_available", "atb_release_date", "months_since_atb_release", "atb_release_in_month", "atb_new_vintage_month", "atb_obs_flag"))
setorder(p, technology, month_index)
fwrite(p, file.path(OUT, "ercot_technology_month_panel.csv"))
write_parquet(p, file.path(OUT, "ercot_technology_month_panel.parquet"))
say("Panel written: %d rows x %d cols; %d months x %d technologies", nrow(p), ncol(p), uniqueN(p$year_month), uniqueN(p$technology))

# ---------------------------------------------------------------------------
# 5. Validation
# ---------------------------------------------------------------------------
# 5a monthly vs existing monthly reference series
ref <- melt(mkt[, .(year_month, Gas = ref_new_gas_mw, Solar = ref_new_solar_mw, Battery = ref_new_battery_mw, Wind = ref_new_wind_mw)],
            id.vars = "year_month", variable.name = "technology", value.name = "ref_mw")
v1 <- merge(p[, .(technology, year_month, new_mw)], ref, by = c("technology", "year_month"), all = TRUE)
say("Monthly vs existing monthly file: max |diff| = %.6f MW over %d technology-months", max(abs(v1$new_mw - v1$ref_mw), na.rm = TRUE), nrow(v1))
# 5b quarterly
q <- fread(file.path(ROOT, "Stage 2.5/rawdata/ERCOT_stage1_queue_merged_quarterly.csv"))
qref <- melt(q[, .(quarter, Gas = new_gas_mw, Solar = new_solar_mw, Battery = new_battery_mw, Wind = new_wind_mw)],
             id.vars = "quarter", variable.name = "technology", value.name = "ref_mw")
qm <- p[, .(new_mw = sum(new_mw), new_projects = sum(new_project_count)), by = .(technology, quarter)]
v2 <- merge(qm, qref, by = c("technology", "quarter"), all = TRUE)[, diff := new_mw - ref_mw]
say("Quarterly reconciliation: max |diff| = %.6f MW over %d technology-quarters", max(abs(v2$diff), na.rm = TRUE), nrow(v2))
fwrite(v2[order(technology, quarter)], file.path(DIAG, "reconciliation_quarterly.csv"))
# 5c annual (ATB report Table 9.1 / ERCOT_queue_annual.csv)
aref <- fread(file.path(ROOT, "Confounding Variables Stage/atb_insight/data/ERCOT_queue_annual.csv"))[, .(technology, year, ref_mw = queue_mw, ref_share = share_mw_weighted)]
am <- p[, .(new_mw = sum(new_mw), new_projects = sum(new_project_count)), by = .(technology, year)]
am[, share := new_mw / sum(new_mw), by = year]
v3 <- merge(am, aref, by = c("technology", "year"), all = TRUE)[, `:=`(diff_mw = new_mw - ref_mw, diff_share = share - ref_share)]
say("Annual reconciliation: max |diff MW| = %.6f, max |diff share| = %.8f", max(abs(v3$diff_mw)), max(abs(v3$diff_share)))
say("Check shares: 2019 Solar = %.1f%%, 2023 Battery = %.1f%%, 2025 Gas = %.1f%%",
    100 * v3[technology == "Solar" & year == 2019, share], 100 * v3[technology == "Battery" & year == 2023, share], 100 * v3[technology == "Gas" & year == 2025, share])
fwrite(v3[order(year, technology)], file.path(DIAG, "reconciliation_annual.csv"))
# 5d share bounds and sums
say("Share bounds ok (0..1): %s", all(p$queue_share_mw >= 0 & p$queue_share_mw <= 1, na.rm = TRUE) & all(p$queue_share_projects >= 0 & p$queue_share_projects <= 1, na.rm = TRUE))
ss <- p[total_fourtech_mw > 0, .(s = sum(queue_share_mw), sp = sum(queue_share_projects)), by = year_month]
say("Monthly MW shares sum to 1 (max |dev| = %.2e); project shares (max |dev| = %.2e); months with four-tech MW = 0: %d",
    max(abs(ss$s - 1)), max(abs(ss$sp - 1)), sum(p[, .(t = total_fourtech_mw[1]), by = year_month]$t == 0))
# 5e ATB step-function sanity
say("ATB vintage availability by year_month (first month of each vintage): %s",
    paste(p[atb_new_vintage_month == 1 & technology == "Gas", paste(atb_vintage_available, year_month, sep = "@")], collapse = ", "))
say("Solar/Wind months with no comparable ATB (pre-2021 vintages): %d of %d", sum(is.na(p[technology %in% c("Solar", "Wind"), capex_2030_nominal])), nrow(p[technology %in% c("Solar", "Wind")]))
say("Battery months carrying vintage 2023 (CAPEX must be NA, OCC present): capex NA = %s, occ present = %s",
    all(is.na(p[technology == "Battery" & atb_vintage_available == 2023, capex_2030_nominal])), all(!is.na(p[technology == "Battery" & atb_vintage_available == 2023, occ_2030_nominal])))
say("Gas LCOE non-missing only for vintages 2019-2020: %s", all(p[technology == "Gas" & !is.na(lcoe_2030_rd), atb_vintage_available] <= 2020))
say("Battery LCOE all NA: %s; Battery CF all NA: %s", all(is.na(p[technology == "Battery", lcoe_2030_rd])), all(is.na(p[technology == "Battery", capacity_factor_2030])))

# ---------------------------------------------------------------------------
# 6. Diagnostics
# ---------------------------------------------------------------------------
d1 <- p[, .(obs = .N, months_zero_entries = sum(new_project_count == 0), total_projects = sum(new_project_count), total_mw = sum(new_mw),
            mean_projects = mean(new_project_count), sd_projects = sd(new_project_count), mean_mw = mean(new_mw), sd_mw = sd(new_mw),
            median_mw = median(new_mw), min_mw = min(new_mw), max_mw = max(new_mw), mean_share_mw = mean(queue_share_mw, na.rm = TRUE)), by = technology]
fwrite(d1, file.path(DIAG, "summary_by_technology.csv"))
print(d1)
cov <- data.table(item = c("rows", "columns", "first_month", "last_month", "n_months", "n_technologies", "rows_per_technology"),
                  value = c(nrow(p), ncol(p), min(p$year_month), max(p$year_month), uniqueN(p$year_month), uniqueN(p$technology), nrow(p) / uniqueN(p$technology)))
fwrite(cov, file.path(DIAG, "coverage.csv"))
writeLines(log_lines, file.path(DIAG, "build_log.txt"))
cat("\nDone.\n")
