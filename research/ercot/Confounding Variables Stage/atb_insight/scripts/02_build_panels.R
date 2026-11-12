# 02_build_panels.R
# Build annual analysis panels (technology x ATB vintage) with every derived
# variable used in the report, plus the ERCOT queue outcome table.
suppressMessages({library(data.table); library(dplyr); library(tidyr)})
ROOT <- here::here("research/ercot/Confounding Variables Stage")
OUT  <- file.path(ROOT, "atb_insight/data")
r  <- fread(file.path(OUT, "ATB_rich_long.csv"))
r[atb_vintage == 2019 & scenario == "Mid", scenario := "Moderate"]  # 2019 ATB labels its central scenario "Mid"
dy <- fread(file.path(OUT, "atb_dollar_years.csv"))

# ---------------------------------------------------------------------------
# A. Case-level panel at forecast horizons 2030 / 2035 / 2040, Moderate scenario
#    CRP: 30-year where the metric is CRP-specific, '*' where it is not.
# ---------------------------------------------------------------------------
base <- r[comparability %in% c("Primary", "technology-level financing") &
          scenario == "Moderate" & crpyears %in% c("30", "*") &
          forecast_year %in% c(2030, 2035, 2040)]
base <- base[, .(value = mean(value)), by = .(technology, atb_vintage, financial_case,
                                              tax_credit_case, forecast_year, metric)]
wide <- dcast(base, technology + atb_vintage + financial_case + tax_credit_case + forecast_year ~ metric,
              value.var = "value")
setnames(wide, old = c("Fixed O&M", "Variable O&M", "WACC Real", "WACC Nominal", "Debt Fraction",
                       "Calculated Interest Rate Real", "Calculated Rate of Return on Equity Real",
                       "Interest Rate Nominal", "Rate of Return on Equity Nominal",
                       "Tax Rate (Federal and State)", "Inflation Rate"),
         new = c("FOM", "VOM", "WACC_real", "WACC_nominal", "debt_fraction",
                 "interest_real", "ROE_real", "interest_nominal", "ROE_nominal",
                 "tax_rate", "inflation"), skip_absent = TRUE)
# Battery 2025 has interest/ROE but no WACC/debt fraction in the extract; leave NA.
# LCOE identity components (Solar/Wind only; Gas has no LCOE after 2020, Battery none)
wide[, lcoe_no_credit := (FCR * CAPEX + FOM) / (CF * 8760) * 1000]
wide[, credit_term := LCOE - lcoe_no_credit]           # ~0 in R&D; negative = tax credit $/MWh
wide[technology %in% c("Battery", "Gas"), `:=`(lcoe_no_credit = NA_real_, credit_term = NA_real_)]
wide[technology == "Battery", CF := NA_real_]           # 0.167 is a duration artefact, not a CF
wide[, capex_per_mwh_yr := CAPEX / (CF * 8760) * 1000]  # $ per MWh of expected annual output
wide[, occ_share_of_capex := OCC / CAPEX]
wide <- merge(wide, dy[, .(atb_vintage, dollar_year, deflator_to_2023usd)], by = "atb_vintage")
wide[, CAPEX_2023usd := CAPEX * deflator_to_2023usd]
wide[, OCC_2023usd   := OCC * deflator_to_2023usd]
wide[, LCOE_2023usd  := LCOE * deflator_to_2023usd]
wide[, FOM_2023usd   := FOM * deflator_to_2023usd]
setorder(wide, technology, forecast_year, atb_vintage, financial_case)
fwrite(wide, file.path(OUT, "ATB_case_panel_2030_2035_2040.csv"))

# ---------------------------------------------------------------------------
# B. Baseline panel: R&D case (primary cross-vintage baseline), 2030 horizon
#    plus policy case attached as separate columns (never merged into one series)
# ---------------------------------------------------------------------------
policy_case <- function(v) fifelse(v <= 2024, "Market", "R&D + TC")
rd  <- wide[financial_case == "R&D" & forecast_year == 2030]
pol <- wide[forecast_year == 2030 & financial_case == policy_case(atb_vintage),
            .(technology, atb_vintage, policy_case = financial_case, policy_tcc = tax_credit_case,
              LCOE_policy = LCOE, FCR_policy = FCR, WACC_real_policy = WACC_real,
              credit_term_policy = credit_term, CAPEX_policy = CAPEX)]
b <- merge(rd, pol, by = c("technology", "atb_vintage"), all.x = TRUE)
b[, tc_wedge := LCOE_policy - LCOE]                 # policy LCOE - R&D LCOE ($/MWh)
b[, tc_wedge_pct := tc_wedge / LCOE]
b[, wacc_wedge := WACC_real_policy - WACC_real]     # financing cost difference policy vs R&D

# --- term structure from the R&D case ---
ts <- dcast(wide[financial_case == "R&D", .(technology, atb_vintage, forecast_year, CAPEX, LCOE, CF, OCC)],
            technology + atb_vintage ~ forecast_year, value.var = c("CAPEX", "LCOE", "CF", "OCC"))
ts[, capex_slope_2030_2040 := CAPEX_2040 - CAPEX_2030]
ts[, capex_slope_pct := CAPEX_2040 / CAPEX_2030 - 1]
ts[, lcoe_slope_2030_2040 := LCOE_2040 - LCOE_2030]
ts[, lcoe_slope_pct := LCOE_2040 / LCOE_2030 - 1]
b <- merge(b, ts[, .(technology, atb_vintage, CAPEX_2035, CAPEX_2040, LCOE_2035, LCOE_2040,
                     capex_slope_2030_2040, capex_slope_pct, lcoe_slope_2030_2040, lcoe_slope_pct)],
           by = c("technology", "atb_vintage"), all.x = TRUE)

# --- revisions with explicit vintage gap (never label a 2-year gap as 1-year) ---
setorder(b, technology, atb_vintage)
rev_vars <- c("CAPEX", "CAPEX_2023usd", "OCC", "LCOE", "LCOE_2023usd", "CF", "FOM", "FCR", "WACC_real",
              "debt_fraction", "interest_real", "ROE_real", "capex_per_mwh_yr", "LCOE_policy",
              "tc_wedge_pct", "CAPEX_2040", "LCOE_2040", "capex_slope_pct", "lcoe_slope_pct")
for (v in rev_vars) {
  if (!v %in% names(b)) next
  b[, paste0(v, "_prev") := shift(get(v)), by = technology]
  b[, paste0(v, "_prev_vintage") := shift(atb_vintage), by = technology]
  # previous *observed* vintage for this metric: walk back over NA
  b[, paste0("rev_", v) := {
    x <- get(v); out <- rep(NA_real_, .N); gap <- rep(NA_integer_, .N)
    for (i in seq_len(.N)) {
      if (i == 1 || is.na(x[i])) next
      j <- max(which(!is.na(x[seq_len(i - 1)])), -Inf)
      if (is.finite(j)) { out[i] <- x[i] - x[j]; gap[i] <- atb_vintage[i] - atb_vintage[j] }
    }
    out }, by = technology]
  b[, paste0("revpct_", v) := {
    x <- get(v); out <- rep(NA_real_, .N)
    for (i in seq_len(.N)) {
      if (i == 1 || is.na(x[i])) next
      j <- max(which(!is.na(x[seq_len(i - 1)])), -Inf)
      if (is.finite(j)) out[i] <- x[i] / x[j] - 1
    }
    out }, by = technology]
  b[, paste0("gap_", v) := {
    x <- get(v); gap <- rep(NA_integer_, .N)
    for (i in seq_len(.N)) {
      if (i == 1 || is.na(x[i])) next
      j <- max(which(!is.na(x[seq_len(i - 1)])), -Inf)
      if (is.finite(j)) gap[i] <- atb_vintage[i] - atb_vintage[j]
    }
    gap }, by = technology]
  b[, c(paste0(v, "_prev"), paste0(v, "_prev_vintage")) := NULL]
}
# one-vintage-only revision versions (NA when the gap is 2 years, e.g. Battery CAPEX 2024)
b[, revpct_CAPEX_1yr := fifelse(gap_CAPEX == 1, revpct_CAPEX, NA_real_)]
b[, revpct_LCOE_1yr  := fifelse(gap_LCOE == 1, revpct_LCOE, NA_real_)]

# --- relative competitiveness within each vintage ---
b[, capex_rel_gas    := CAPEX / CAPEX[technology == "Gas"], by = atb_vintage]
b[, capex_rel_median := CAPEX / median(CAPEX, na.rm = TRUE), by = atb_vintage]
b[, capex_rel_median_gen := CAPEX / median(CAPEX[technology != "Battery"], na.rm = TRUE), by = atb_vintage]
b[, capex_rank := frank(CAPEX, na.last = "keep"), by = atb_vintage]          # 1 = cheapest $/kW
b[, lcoe_rel_solar_wind := LCOE / mean(LCOE[technology %in% c("Solar", "Wind")], na.rm = TRUE), by = atb_vintage]
b[, lcoe_policy_rel_solar_wind := LCOE_policy / mean(LCOE_policy[technology %in% c("Solar", "Wind")], na.rm = TRUE), by = atb_vintage]
b[, capex_rel_gas_2023usd := CAPEX_2023usd / CAPEX_2023usd[technology == "Gas"], by = atb_vintage]
# within-technology standardisation over the comparable vintages
z <- function(x) (x - mean(x, na.rm = TRUE)) / sd(x, na.rm = TRUE)
b[, z_CAPEX := z(CAPEX), by = technology]
b[, z_LCOE  := z(LCOE),  by = technology]
b[, z_rev_CAPEX := z(revpct_CAPEX), by = technology]
b[, z_capex_rel_gas := z(capex_rel_gas), by = technology]
b[, rev_capex_rel_gas := capex_rel_gas - shift(capex_rel_gas), by = technology]
b[, rev_capex_rel_median := capex_rel_median - shift(capex_rel_median), by = technology]
b[, rev_lcoe_rel_solar_wind := lcoe_rel_solar_wind - shift(lcoe_rel_solar_wind), by = technology]
b[, rev_lcoe_policy_rel := lcoe_policy_rel_solar_wind - shift(lcoe_policy_rel_solar_wind), by = technology]
b[, rev_capex_rank := capex_rank - shift(capex_rank), by = technology]

# --- exact LCOE revision decomposition (Solar/Wind, R&D case, log-additive) ---
# LCOE = (FCR*CAPEX + FOM)/(CF*8760)*1000  =>  dlnLCOE = dln(FCR*CAPEX+FOM) - dlnCF
# split numerator change into FCR (financing), CAPEX, FOM contributions by log-mean shares.
b[, num := FCR * CAPEX + FOM]
b[, `:=`(num_prev = shift(num), FCR_prev = shift(FCR), CAPEX_prev = shift(CAPEX),
         FOM_prev = shift(FOM), CF_prev = shift(CF), LCOE_prev = shift(LCOE)), by = technology]
b[, dln_LCOE := log(LCOE / LCOE_prev)]
b[, dln_CF_contrib := -log(CF / CF_prev)]
b[, s_capex := ((FCR * CAPEX) / num + (FCR_prev * CAPEX_prev) / num_prev) / 2]
b[, s_fom   := 1 - s_capex]
b[, dln_FCR_contrib   := s_capex * log(FCR / FCR_prev)]
b[, dln_CAPEX_contrib := s_capex * log(CAPEX / CAPEX_prev)]
b[, dln_FOM_contrib   := s_fom * log(FOM / FOM_prev)]
b[, dln_resid := dln_LCOE - (dln_CF_contrib + dln_FCR_contrib + dln_CAPEX_contrib + dln_FOM_contrib)]
b[technology %in% c("Gas", "Battery"), c("dln_LCOE", "dln_CF_contrib", "dln_FCR_contrib",
                                          "dln_CAPEX_contrib", "dln_FOM_contrib", "dln_resid") := NA_real_]
b[, c("num", "num_prev", "FCR_prev", "CAPEX_prev", "FOM_prev", "CF_prev", "LCOE_prev") := NULL]

# --- Gas: constructed fixed-cost benchmark ($/MWh at 55% CF, no fuel) ---
b[technology == "Gas", gas_fixed_cost_mwh := (FCR * CAPEX + FOM) / (0.55 * 8760) * 1000 + VOM]

fwrite(b, file.path(OUT, "ATB_annual_baseline_panel.csv"))

# ---------------------------------------------------------------------------
# C. ERCOT queue outcomes (quarterly new entries -> annual & release-aligned)
# ---------------------------------------------------------------------------
q <- fread(file.path(ROOT, "../Stage 2.5/rawdata/ERCOT_stage1_queue_merged_quarterly.csv"))
ql <- melt(q[, .(quarter, Gas = new_gas_mw, Solar = new_solar_mw, Battery = new_battery_mw, Wind = new_wind_mw,
                 avg_dam_price, henry_hub_price, firm_headroom_gw)],
           id.vars = c("quarter", "avg_dam_price", "henry_hub_price", "firm_headroom_gw"),
           variable.name = "technology", value.name = "queue_mw")
ql[, year := as.integer(substr(quarter, 1, 4))][, qn := as.integer(substr(quarter, 7, 7))]
ql[, total_mw := sum(queue_mw), by = quarter][, share := queue_mw / total_mw]
# release-aligned window: ATB vintage v is public ~mid-year v; window = Q3(v) .. Q2(v+1)
ql[, release_vintage := fifelse(qn >= 3, year, year - 1L)]
ann <- ql[, .(queue_mw = sum(queue_mw), share_mw_weighted = sum(queue_mw) / sum(total_mw),
              share_mean_q = mean(share), n_quarters = .N,
              dam = mean(avg_dam_price), hh = mean(henry_hub_price), headroom = mean(firm_headroom_gw)),
          by = .(technology, year)]
setorder(ann, technology, year)
ann[, `:=`(d_share = share_mw_weighted - shift(share_mw_weighted),
           dlog_mw = log(queue_mw) - shift(log(queue_mw))), by = technology]
rel <- ql[, .(queue_mw_rel = sum(queue_mw), share_rel = sum(queue_mw) / sum(total_mw), n_quarters_rel = .N),
          by = .(technology, release_vintage)]
setorder(rel, technology, release_vintage)
rel[, `:=`(d_share_rel = share_rel - shift(share_rel),
           dlog_mw_rel = log(queue_mw_rel) - shift(log(queue_mw_rel))), by = technology]
fwrite(ql, file.path(OUT, "ERCOT_queue_quarterly_long.csv"))
fwrite(ann, file.path(OUT, "ERCOT_queue_annual.csv"))
fwrite(rel, file.path(OUT, "ERCOT_queue_release_aligned.csv"))

# ---------------------------------------------------------------------------
# D. Merge: ATB vintage v  ->  queue in calendar v (contemporaneous), v+1 (lead),
#    and release window Q3(v)..Q2(v+1)
# ---------------------------------------------------------------------------
m <- merge(b, ann[, .(technology, atb_vintage = year, share_t = share_mw_weighted, mw_t = queue_mw,
                      d_share_t = d_share, dlog_mw_t = dlog_mw, dam_t = dam, hh_t = hh, headroom_t = headroom)],
           by = c("technology", "atb_vintage"), all.x = TRUE)
m <- merge(m, ann[, .(technology, atb_vintage = year - 1L, share_t1 = share_mw_weighted, mw_t1 = queue_mw,
                      d_share_t1 = d_share, dlog_mw_t1 = dlog_mw)],
           by = c("technology", "atb_vintage"), all.x = TRUE)
m <- merge(m, rel[, .(technology, atb_vintage = release_vintage, share_rel, mw_rel = queue_mw_rel,
                      d_share_rel, dlog_mw_rel, n_quarters_rel)],
           by = c("technology", "atb_vintage"), all.x = TRUE)
# share_prev_window: share in the window *before* release (Q3(v-1)..Q2(v)), for a clean before/after
m <- merge(m, rel[, .(technology, atb_vintage = release_vintage + 1L, share_rel_prev = share_rel)],
           by = c("technology", "atb_vintage"), all.x = TRUE)
m[, d_share_rel_window := share_rel - share_rel_prev]
setorder(m, technology, atb_vintage)
fwrite(m, file.path(OUT, "ATB_ERCOT_annual_merged.csv"))
cat("baseline panel:", nrow(b), "rows; merged:", nrow(m), "rows\n")
print(as.data.frame(m[, .(technology, atb_vintage, CAPEX = round(CAPEX), LCOE = round(LCOE, 1),
                          LCOE_policy = round(LCOE_policy, 1), tc_wedge_pct = round(tc_wedge_pct, 2),
                          WACC_real = round(WACC_real, 4), FCR = round(FCR, 4),
                          share_t = round(share_t, 3), share_t1 = round(share_t1, 3), share_rel = round(share_rel, 3),
                          n_q = n_quarters_rel)]))
