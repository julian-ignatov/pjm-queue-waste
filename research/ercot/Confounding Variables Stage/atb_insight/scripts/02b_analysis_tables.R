# 02b_analysis_tables.R — derived analysis tables used by the figures and the report
suppressMessages({library(data.table)})
ROOT <- here::here("research/ercot/Confounding Variables Stage/atb_insight")
D <- file.path(ROOT, "data"); TB <- file.path(ROOT, "tables")
m  <- fread(file.path(D, "ATB_ERCOT_annual_merged.csv"))
ql <- fread(file.path(D, "ERCOT_queue_quarterly_long.csv"))
cp <- fread(file.path(D, "ATB_case_panel_2030_2035_2040.csv"))
r  <- fread(file.path(D, "ATB_rich_long.csv"))
r[atb_vintage == 2019 & scenario == "Mid", scenario := "Moderate"]
wr <- function(x, f) fwrite(x, file.path(D, f))
wt <- function(x, f) fwrite(x, file.path(TB, f))

# ---------- 1. tax-credit wedge by forecast year (all vintages, Solar & Wind) ----------
w <- r[comparability == "Primary" & technology %in% c("Solar", "Wind") & scenario == "Moderate" & crpyears == "30" & metric == "LCOE" &
       forecast_year >= 2022 & forecast_year <= 2045]
w <- w[, .(LCOE = mean(value)), by = .(technology, atb_vintage, financial_case, forecast_year)]
rd <- w[financial_case == "R&D", .(technology, atb_vintage, forecast_year, LCOE_RD = LCOE)]
pc <- w[(atb_vintage <= 2024 & financial_case == "Market") | (atb_vintage == 2025 & financial_case == "R&D + TC")]
wf <- merge(pc, rd, by = c("technology", "atb_vintage", "forecast_year"))
wf[, wedge := LCOE - LCOE_RD][, wedge_pct := wedge / LCOE_RD]
setorder(wf, technology, atb_vintage, forecast_year)
wr(wf, "tc_wedge_by_forecast_year.csv")

# ---------- 2. Solar/Wind pair ----------
pair <- ql[technology %in% c("Wind", "Solar"), .(mw = sum(queue_mw)), by = .(technology, year)]
pair <- dcast(pair, year ~ technology, value.var = "mw")[, wind_share_pair := Wind / (Wind + Solar)]
pr <- ql[technology %in% c("Wind", "Solar"), .(mw = sum(queue_mw)), by = .(technology, release_vintage)]
pr <- dcast(pr, release_vintage ~ technology, value.var = "mw")[, wind_share_pair_rel := Wind / (Wind + Solar)]
sw <- dcast(m[technology %in% c("Solar", "Wind"), .(technology, atb_vintage, LCOE, LCOE_policy, CAPEX, capex_per_mwh_yr)],
            atb_vintage ~ technology, value.var = c("LCOE", "LCOE_policy", "CAPEX", "capex_per_mwh_yr"))
sw[, `:=`(lcoe_ratio_rd = LCOE_Solar / LCOE_Wind, lcoe_ratio_policy = LCOE_policy_Solar / LCOE_policy_Wind,
          capex_ratio = CAPEX_Solar / CAPEX_Wind, capex_mwh_ratio = capex_per_mwh_yr_Solar / capex_per_mwh_yr_Wind)]
sw <- merge(sw, pair[, .(atb_vintage = year, wind_share_pair_t = wind_share_pair)], by = "atb_vintage", all.x = TRUE)
sw <- merge(sw, pair[, .(atb_vintage = year - 1, wind_share_pair_t1 = wind_share_pair)], by = "atb_vintage", all.x = TRUE)
sw <- merge(sw, pr[, .(atb_vintage = release_vintage, wind_share_pair_rel = wind_share_pair_rel)], by = "atb_vintage", all.x = TRUE)
wr(sw, "solar_wind_pair.csv")
x <- sw[!is.na(lcoe_ratio_rd)]
pc_tab <- rbindlist(lapply(c("wind_share_pair_t", "wind_share_pair_t1", "wind_share_pair_rel"), function(o)
  rbindlist(lapply(c("lcoe_ratio_rd", "lcoe_ratio_policy", "capex_ratio", "capex_mwh_ratio"), function(p) {
    d <- x[!is.na(get(o))]
    data.table(predictor = p, outcome = o, n = nrow(d), pearson = round(cor(d[[p]], d[[o]]), 2),
               spearman = round(cor(d[[p]], d[[o]], method = "spearman"), 2))
  }))))
wt(pc_tab, "T_pair_correlations.csv")

# ---------- 3. financing exposure: LCOE effect of 2022->2023 WACC/FCR change, costs at 2022 ----------
crf <- function(w, n) w * (1 + w)^n / ((1 + w)^n - 1)
s22 <- m[atb_vintage == 2022]; s23 <- m[atb_vintage == 2023]
fx <- rbindlist(lapply(c("Solar", "Wind"), function(tt) {
  a <- s22[technology == tt]; b <- s23[technology == tt]
  l0 <- (a$FCR * a$CAPEX + a$FOM) / (a$CF * 8760) * 1000
  l1 <- (b$FCR * a$CAPEX + a$FOM) / (a$CF * 8760) * 1000
  data.table(technology = tt, lcoe_2022_costs = l0, lcoe_2022_costs_2023_fcr = l1, lcoe_effect_pct = l1 / l0 - 1,
             wacc_2022 = a$WACC_real, wacc_2023 = b$WACC_real, fcr_2022 = a$FCR, fcr_2023 = b$FCR, method = "exact (ATB LCOE identity)")
}))
g22 <- s22[technology == "Gas"]; g23 <- s23[technology == "Gas"]
pff <- m[technology == "Gas" & atb_vintage == 2020, FCR / crf(WACC_real, 30)]  # 2020 project-finance factor
hr <- r[technology == "Gas" & atb_vintage == 2023 & metric == "Heat Rate" & forecast_year == 2030 & scenario == "Moderate", mean(value)]
fuel <- hr * 3.5
gl <- function(fcr, capex, fom, vom) (fcr * capex + fom) / (0.55 * 8760) * 1000 + vom + fuel
f22 <- crf(g22$WACC_real, 30) * pff; f23 <- crf(g23$WACC_real, 30) * pff
l0 <- gl(f22, g22$CAPEX, g22$FOM, g22$VOM); l1 <- gl(f23, g22$CAPEX, g22$FOM, g22$VOM)
fx <- rbind(fx, data.table(technology = "Gas", lcoe_2022_costs = l0, lcoe_2022_costs_2023_fcr = l1, lcoe_effect_pct = l1 / l0 - 1,
                           wacc_2022 = g22$WACC_real, wacc_2023 = g23$WACC_real, fcr_2022 = f22, fcr_2023 = f23,
                           method = sprintf("constructed: 55%% CF, $3.50/MMBtu, heat rate %.3f, PFF %.3f from 2020", hr, pff)))
wr(fx, "financing_exposure.csv"); wt(fx, "T_financing_exposure.csv")

# ---------- 4. association summary (pooled annual, all technologies) ----------
m[, rev_tc_wedge_pct := tc_wedge_pct - shift(tc_wedge_pct), by = technology]
m[, rev_WACC_policy := WACC_real_policy - shift(WACC_real_policy), by = technology]
preds <- c(z_CAPEX = "CAPEX level (within-tech z-score)", revpct_CAPEX = "CAPEX revision (%)", revpct_CAPEX_2023usd = "CAPEX revision, 2023$ (%)",
           revpct_OCC = "OCC revision (%)", revpct_LCOE = "R&D LCOE revision (%)", revpct_LCOE_policy = "Policy LCOE revision (%)",
           capex_rel_gas = "CAPEX relative to Gas", rev_capex_rel_gas = "Change in CAPEX / Gas", rev_capex_rel_median = "Change in CAPEX / cross-tech median",
           capex_rank = "CAPEX rank in vintage", lcoe_rel_solar_wind = "LCOE relative to Solar-Wind mean", rev_lcoe_rel_solar_wind = "Change in relative LCOE",
           tc_wedge_pct = "Tax-credit wedge (% of R&D LCOE)", rev_tc_wedge_pct = "Change in tax-credit wedge",
           rev_WACC_real = "Real WACC revision (R&D)", rev_WACC_policy = "Real WACC revision (policy)", rev_FCR = "FCR revision",
           revpct_CF = "Capacity-factor revision (%)", revpct_FOM = "Fixed O&M revision (%)", revpct_capex_per_mwh_yr = "CAPEX per expected MWh revision (%)",
           capex_slope_pct = "Expected 2030->2040 CAPEX decline", lcoe_slope_pct = "Expected 2030->2040 LCOE decline", revpct_CAPEX_2040 = "2040 CAPEX revision (%)")
outs <- c(d_share_t1 = "Share change, calendar t+1 vs t", d_share_rel_window = "Share change, release window vs prior window")
as <- rbindlist(lapply(names(preds), function(p) rbindlist(lapply(names(outs), function(o) {
  d <- m[!is.na(get(p)) & !is.na(get(o))]
  if (nrow(d) < 5) return(NULL)
  rho <- cor(d[[p]], d[[o]], method = "spearman"); pr <- cor(d[[p]], d[[o]])
  data.table(predictor = p, predictor_label = preds[[p]], outcome = o, outcome_label = outs[[o]], n = nrow(d), techs = uniqueN(d$technology),
             pearson = round(pr, 2), spearman = round(rho, 2),
             expected_sign_ok = fifelse(abs(rho) < 0.2, "Ambiguous (|rho| < 0.2)", fifelse(rho < 0, "Sign consistent with cost hypothesis", "Sign inconsistent")))
}))))
wr(as, "association_summary.csv"); wt(as, "T_association_summary.csv")
# per-technology version
pt <- rbindlist(lapply(c("Gas", "Solar", "Wind", "Battery"), function(tt) rbindlist(lapply(names(preds), function(p) {
  d <- m[technology == tt & !is.na(get(p)) & !is.na(d_share_t1)]
  if (nrow(d) < 4 || sd(d[[p]]) == 0) return(NULL)
  data.table(technology = tt, predictor = p, predictor_label = preds[[p]], n = nrow(d),
             spearman = round(cor(d[[p]], d$d_share_t1, method = "spearman"), 2), pearson = round(cor(d[[p]], d$d_share_t1), 2))
}))))
wt(pt, "T_association_by_technology.csv")

# ---------- 5. scenario dispersion ----------
s <- r[comparability == "Primary" & financial_case == "R&D" & crpyears %in% c("30", "*") & forecast_year %in% c(2030, 2040) & metric %in% c("CAPEX", "LCOE")]
s <- dcast(s[, .(value = mean(value)), by = .(technology, atb_vintage, forecast_year, metric, scenario)],
           technology + atb_vintage + forecast_year + metric ~ scenario, value.var = "value")
s[, spread := (Conservative - Advanced) / Moderate]
wr(s, "scenario_dispersion.csv"); wt(dcast(s, technology + metric + forecast_year ~ atb_vintage, value.var = "spread"), "T_scenario_dispersion.csv")

# ---------- 6. report tables ----------
# 6a levels & revisions
wt(m[, .(technology, atb_vintage, CAPEX = round(CAPEX), rev_CAPEX_pct = round(100 * revpct_CAPEX, 1), gap = gap_CAPEX,
         CAPEX_2023usd = round(CAPEX_2023usd), rev_CAPEX_real_pct = round(100 * revpct_CAPEX_2023usd, 1),
         OCC = round(OCC), CFC = round(CFC, 1), GCC = round(GCC, 1), FOM = round(FOM, 1), rev_FOM_pct = round(100 * revpct_FOM, 1),
         CF = round(CF, 3), LCOE = round(LCOE, 1), rev_LCOE_pct = round(100 * revpct_LCOE, 1), LCOE_policy = round(LCOE_policy, 1),
         tc_wedge_pct = round(100 * tc_wedge_pct, 1), WACC_real = round(100 * WACC_real, 2), WACC_real_policy = round(100 * WACC_real_policy, 2),
         FCR = round(FCR, 4), capex_rel_gas = round(capex_rel_gas, 3), capex_per_mwh_yr = round(capex_per_mwh_yr),
         CAPEX_2040 = round(CAPEX_2040), slope_2030_2040_pct = round(100 * capex_slope_pct, 1))], "T_levels_revisions.csv")
# 6b LCOE decomposition
wt(m[technology %in% c("Solar", "Wind") & !is.na(dln_LCOE), .(technology, atb_vintage, net_lcoe_logpts = round(100 * dln_LCOE, 1),
     CAPEX = round(100 * dln_CAPEX_contrib, 1), financing_FCR = round(100 * dln_FCR_contrib, 1), FOM = round(100 * dln_FOM_contrib, 1),
     CF = round(100 * dln_CF_contrib, 1), residual = round(100 * dln_resid, 2))], "T_lcoe_decomposition.csv")
# cumulative 2022 -> 2025 decomposition
cum <- m[technology %in% c("Solar", "Wind") & atb_vintage %in% 2023:2025,
         .(net = sum(dln_LCOE), CAPEX = sum(dln_CAPEX_contrib), financing = sum(dln_FCR_contrib), FOM = sum(dln_FOM_contrib), CF = sum(dln_CF_contrib)), by = technology]
cum[, dollar_year_rebasing := log(304.702 / 258.811)]  # 2020$ -> 2023$ (inside CAPEX & FOM terms)
wt(cum[, lapply(.SD, function(x) if (is.numeric(x)) round(100 * x, 1) else x)], "T_lcoe_decomposition_cumulative_2022_2025.csv")
# 6c policy wedge decomposition at 2030 (Solar/Wind): policy LCOE = R&D LCOE + WACC effect + credit term
pw <- m[technology %in% c("Solar", "Wind") & !is.na(LCOE_policy), .(technology, atb_vintage, policy_case, LCOE_RD = round(LCOE, 2), LCOE_policy = round(LCOE_policy, 2),
        wacc_effect = round((FCR_policy - FCR) * CAPEX_policy / (CF * 8760) * 1000, 2), credit_term = round(credit_term_policy, 2),
        capex_diff_effect = round(FCR * (CAPEX_policy - CAPEX) / (CF * 8760) * 1000, 2), wedge = round(tc_wedge, 2), wedge_pct = round(100 * tc_wedge_pct, 1))]
wt(pw, "T_policy_wedge_decomposition.csv")
# 6d queue outcomes
wt(m[, .(technology, atb_vintage, share_calendar = round(share_t, 3), d_share_next_year = round(d_share_t1, 3),
         share_release_window = round(share_rel, 3), share_prior_window = round(share_rel_prev, 3), d_share_release = round(d_share_rel_window, 3),
         n_quarters_release_window = n_quarters_rel, queue_mw_calendar = round(mw_t))], "T_queue_outcomes.csv")
# 6e Battery
wt(m[technology == "Battery" & atb_vintage >= 2020, .(atb_vintage, CAPEX = round(CAPEX), OCC = round(OCC), CFC = round(CFC, 1), GCC = round(GCC, 1),
     FOM = round(FOM, 1), CAPEX_2023usd = round(CAPEX_2023usd), capex_rel_gas = round(capex_rel_gas, 3), CAPEX_2040 = round(CAPEX_2040),
     share_calendar = round(share_t, 3), share_release_window = round(share_rel, 3), d_share_next_year = round(d_share_t1, 3))], "T_battery.csv")
# 6f horizons
hz <- cp[financial_case == "R&D", .(technology, atb_vintage, forecast_year, CAPEX = round(CAPEX), LCOE = round(LCOE, 1))]
wt(dcast(hz, technology + atb_vintage ~ forecast_year, value.var = c("CAPEX", "LCOE")), "T_horizons.csv")
# horizon associations (gen techs): revision at 2030 vs 2035 vs 2040 against d_share_t1
setorder(cp, technology, forecast_year, atb_vintage)
hr2 <- cp[financial_case == "R&D"][, `:=`(rev = CAPEX / shift(CAPEX) - 1, gap = atb_vintage - shift(atb_vintage)), by = .(technology, forecast_year)]
hr2 <- merge(hr2[gap == 1, .(technology, atb_vintage, forecast_year, rev)], m[, .(technology, atb_vintage, d_share_t1, d_share_rel_window)], by = c("technology", "atb_vintage"))
ha <- hr2[, .(n = sum(!is.na(d_share_t1)), spearman_next_year = round(cor(rev, d_share_t1, method = "spearman", use = "complete.obs"), 2),
              spearman_release = round(cor(rev, d_share_rel_window, method = "spearman", use = "complete.obs"), 2)), by = forecast_year]
wt(ha, "T_horizon_associations.csv")
# 6g financing table
wt(m[!is.na(WACC_real) | !is.na(interest_real), .(technology, atb_vintage, WACC_real = round(100 * WACC_real, 2), WACC_nominal = round(100 * WACC_nominal, 2),
     debt_fraction = round(100 * debt_fraction, 1), interest_real = round(100 * interest_real, 2), ROE_real = round(100 * ROE_real, 2),
     FCR = round(FCR, 4), CRF = round(CRF, 4), WACC_real_policy = round(100 * WACC_real_policy, 2), FCR_policy = round(FCR_policy, 4))], "T_financing.csv")
cat("analysis tables written\n"); print(as[order(outcome, spearman)])
print(fx[, .(technology, round(lcoe_effect_pct, 3))]); print(cum)
