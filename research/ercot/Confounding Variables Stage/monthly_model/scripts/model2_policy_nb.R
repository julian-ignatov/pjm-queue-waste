# model2_policy_nb.R — MODEL 2: policy / event structure (NB2 on new_project_count)
# Baseline structure from Model 1: technology FE + technology-specific linear trends, no seasonality.
# Associational. No reliability / load-growth / battery-market variables.
suppressMessages({library(data.table); library(MASS); library(sandwich); library(lmtest); library(clubSandwich); library(ggplot2)})
ROOT <- here::here("research/ercot/Confounding Variables Stage/monthly_model")
RES  <- file.path(ROOT, "results/model2_policy"); dir.create(file.path(RES, "plots"), showWarnings = FALSE, recursive = TRUE)
p <- fread(file.path(ROOT, "data/ercot_technology_month_panel.csv")); setorder(p, technology, month_index)
p[, technology := factor(technology, levels = c("Solar", "Wind", "Battery", "Gas"))]
p[, t_c := month_index - 42.5]; p[, lcap_base := log(capex_2030_real)]
mi <- function(ym) { y <- as.integer(substr(ym, 1, 4)); m <- as.integer(substr(ym, 6, 7)); (y - 2019L) * 12L + m }

# ---------------------------------------------------------------------------
# 1. Canonical event timeline (dates verified earlier in the research workflow)
# ---------------------------------------------------------------------------
events <- data.table(
  event_name = c("Inflation Reduction Act", "IRA: standalone storage ITC effective", "IRS Notice 2022-61 prevailing wage/apprenticeship", "IRS Notice 2023-29 energy community bonus",
                 "IRS Notice 2023-38 domestic content bonus", "Transferability final regulations", "45Y/48E tech-neutral credit final regulations",
                 "Texas SB 2627 (Texas Energy Fund) + HB 1500 (PCM cap, reliability standard, firming) signed", "Texas Proposition 7 (TEF constitutional amendment) approved",
                 "PUCT adopts TEF In-ERCOT Generation Loan rule (16 TAC 25.510)", "TEF loan application window (queue position required to apply)",
                 "PUCT advances 17 gas projects (9.8 GW) to TEF due diligence", "PUCT adopts ERCOT reliability standard", "PUCT shelves Performance Credit Mechanism",
                 "First TEF loan agreement signed", "Texas adds $5B to TEF (2025 session)", "ERCOT ECRS ancillary service launched",
                 "PUCT 16 TAC 25.195 interconnection cost allowance (SGIAs after 2025-12-31)", "House Ways & Means OBBBA text (credit termination proposed)",
                 "House passes OBBBA", "OBBBA enacted (wind/solar 45Y/48E end for COD>2027 unless construction by 2026-07-04; storage retained; FEOC)",
                 "Executive Order 14315 (strict enforcement of terminations)", "IRS Notice 2025-42 (beginning-of-construction tightened)",
                 "ERCOT 2024 long-term load forecast (+40 GW by 2030) [reserved for Model 3]", "ERCOT CEO Senate testimony: peak could reach 150 GW by 2030 [reserved for Model 3]"),
  announcement_date = c("2022-07-27", "2022-08-16", "2022-11-30", "2023-04-04", "2023-05-12", "2024-04-25", "2025-01-07", "2023-05-28", "2023-06-09", "2024-03-21", "2024-06-01", "2024-08-29", "2024-08-29", "2024-12-19", "2025-06-25", "2025-06-02", "2023-06-10", "2024-01-01", "2025-05-12", "2025-05-22", "2025-07-04", "2025-07-07", "2025-08-15", "2024-04-24", "2024-06-12"),
  enactment_date    = c("2022-08-16", "2022-08-16", "2022-11-30", "2023-04-04", "2023-05-12", "2024-04-25", "2025-01-07", "2023-06-09", "2023-11-07", "2024-03-21", NA, "2024-08-29", "2024-08-29", "2024-12-19", "2025-06-25", "2025-06-02", "2023-06-10", "2024-01-01", NA, NA, "2025-07-04", "2025-07-07", "2025-08-15", NA, NA),
  effective_date    = c("2022-08-16", "2023-01-01", "2023-01-29", "2023-04-04", "2023-05-12", "2024-04-25", "2025-01-01", "2023-09-01", "2023-11-07", "2024-03-21", "2024-06-01", "2024-08-29", "2024-08-29", "2024-12-19", "2025-06-25", "2025-09-01", "2023-06-10", "2026-01-01", NA, NA, "2025-07-04", "2025-07-07", "2025-09-02", NA, NA),
  developer_information_date = c("2022-07-27", "2022-08-16", "2022-11-30", "2023-04-04", "2023-05-12", "2023-06-14", "2024-05-29", "2023-05-28", "2023-06-09", "2024-03-21", "2024-03-21", "2024-08-29", "2024-08-29", "2024-12-19", "2025-06-25", "2025-06-02", "2023-06-10", "2024-01-01", "2025-05-12", "2025-05-22", "2025-07-04", "2025-07-07", "2025-08-15", "2024-04-24", "2024-06-12"),
  technologies_expected_to_be_affected = c("Wind, Solar, Battery", "Battery", "all credit-eligible (Solar, Wind, Battery)", "Solar, Wind, Battery", "Solar, Wind, Battery", "Solar, Wind, Battery", "Solar, Wind, Battery",
                 "Gas (TEF loans, dispatchable incentives); Solar, Wind (firming obligation from 2027)", "Gas", "Gas", "Gas", "Gas", "Gas (weak)", "Gas (weak, negative)", "Gas", "Gas",
                 "Battery", "all", "Solar, Wind, Battery", "Solar, Wind, Battery", "Solar, Wind (strong negative); Battery (negative via FEOC)", "Solar, Wind", "Solar, Wind", "Gas", "Gas"),
  expected_direction = c("Wind ++, Solar +, Battery ++, Gas 0", "Battery ++", "neutral/+ (certainty)", "+", "+", "+ (financing)", "neutral (codifies IRA)",
                 "Gas ++; Solar/Wind −", "Gas +", "Gas +", "Gas ++ (entry required for eligibility)", "Gas +", "Gas + (weak)", "Gas − (weak)", "Gas +", "Gas +",
                 "Battery + (revenue)", "all + before 2026 (rush), then −", "Solar/Wind −−, Battery −", "Solar/Wind −−, Battery −", "Solar/Wind −−, Battery −", "Solar/Wind −", "Solar/Wind −", "Gas ++", "Gas ++"),
  source = c("Public Law 117-169; Senate passage 2022-08-07; Schumer–Manchin agreement 2022-07-27", "IRC 48(a)(3)(A)(ix) as amended", "IRS Notice 2022-61", "IRS Notice 2023-29", "IRS Notice 2023-38", "IRS IR-2024-120 / T.D. 9993", "T.D. 10024 (Fed. Reg. 2025-01-15)",
                 "Texas 88th Leg. SB 2627 / HB 1500 (signed 2023-06-09 / 2023-06-18; passed late May 2023)", "Texas SOS election results", "PUCT Project 55826", "PUCT news release 2024-06 / 2024-07-27 close", "PUCT news release 2024-08-29", "PUCT Project 54584 order", "PUCT memo Dec 2024", "Governor's office release 2025-06-25", "89th Leg. SB 1 / HB 2",
                 "ERCOT market notice", "16 TAC §25.195 (HB 1500)", "H.R.1 W&M text", "House roll call 2025-05-22", "Public Law 119-21", "EO 14315", "IRS Notice 2025-42", "ERCOT / Utility Dive 2024-04-24", "Texas Senate B&C hearing 2024-06-12"),
  confidence = c("high", "high", "high", "high", "high", "high", "high", "high", "high", "high", "high", "high", "medium", "medium", "high", "medium", "high", "medium", "high", "high", "high", "high", "high", "high", "high"),
  modeled_in_model2 = c("yes (anchor 2022-08)", "yes (Battery onset variant 2023-01)", "no", "no", "no", "no", "no", "yes (Gas post-2023-06; Solar/Wind firming not modeled)", "no (collinear with 2023-06 regime)", "no", "yes (Gas window 2024-04..2024-07)", "yes (Gas post-2024-08)", "no", "no", "no", "no", "no (battery-market channel reserved)", "no", "yes (variant 2025-05)", "no", "yes (post-2025-07, Solar/Wind/Battery)", "no", "no", "no (Model 3)", "no (Model 3)"))
fwrite(events, file.path(RES, "event_timeline.csv"))

# ---------------------------------------------------------------------------
# 2. Event variables
# ---------------------------------------------------------------------------
IRA <- mi("2022-08")
p[, et_ira := month_index - IRA]
p[, ira_bin := cut(et_ira, breaks = c(-Inf, -12, -7, -4, -1, 3, 6, 12, 18, Inf), labels = c("le_m12", "m11_m7", "m6_m4", "m3_m1", "p0_p3", "p4_p6", "p7_p12", "p13_p18", "p19plus"), right = TRUE)]
p[, ira_bin := relevel(factor(ira_bin), ref = "le_m12")]
p[, post_ira := as.integer(month_index >= IRA)]; p[, post_ira_t := pmax(0, month_index - IRA)]   # level and slope change
p[, post_itc := as.integer(month_index >= mi("2023-01"))]                                       # standalone-storage ITC effective
p[, post_tef_law := as.integer(month_index >= mi("2023-06"))]                                   # SB 2627 / HB 1500 passed
p[, tef_window := as.integer(month_index >= mi("2024-04") & month_index <= mi("2024-07"))]       # rule adopted -> application close
p[, post_tef_window := as.integer(month_index >= mi("2024-08"))]
p[, post_obbba := as.integer(month_index >= mi("2025-07"))]                                     # enactment
p[, post_house := as.integer(month_index >= mi("2025-05"))]                                     # House text / passage (information date)
p[, `:=`(is_solar = as.integer(technology == "Solar"), is_wind = as.integer(technology == "Wind"), is_batt = as.integer(technology == "Battery"), is_gas = as.integer(technology == "Gas"))]
p[, post_ira_solar := post_ira * is_solar]; p[, post_ira_wind := post_ira * is_wind]; p[, post_ira_batt := post_ira * is_batt]; p[, post_ira_gas := post_ira * is_gas]
p[, slope_ira_solar := post_ira_t * is_solar]; p[, slope_ira_wind := post_ira_t * is_wind]; p[, slope_ira_batt := post_ira_t * is_batt]; p[, slope_ira_gas := post_ira_t * is_gas]
p[, post_itc_batt := post_itc * is_batt]
p[, tef_law_gas := post_tef_law * is_gas]; p[, tef_window_gas := tef_window * is_gas]; p[, tef_post_gas := post_tef_window * is_gas]
p[, obbba_solar := post_obbba * is_solar]; p[, obbba_wind := post_obbba * is_wind]; p[, obbba_batt := post_obbba * is_batt]
p[, house_solar := post_house * is_solar]; p[, house_wind := post_house * is_wind]; p[, house_batt := post_house * is_batt]
p[, half := paste0(year, ifelse(month <= 6, "H1", "H2"))]; p[, qtr := quarter]

S_full <- copy(p); S_cap <- p[!is.na(lcap_base)]
fit_nb <- function(f, d) glm.nb(f, data = d, control = glm.control(maxit = 500))
vcovs <- function(m, d, lag = 6) list(model = vcov(m),
  dk = tryCatch(vcovPL(m, cluster = d$technology, order.by = d$month_index, kernel = "Bartlett", lag = lag, aggregate = TRUE), error = function(e) NULL),
  q_hc1 = tryCatch(vcovCL(m, cluster = d$qtr, type = "HC1"), error = function(e) NULL),
  q_cr2 = tryCatch(vcovCR(m, cluster = d$qtr, type = "CR2"), error = function(e) NULL))
coefs <- function(m, d, label, terms = NULL, lag = 6) {
  v <- vcovs(m, d, lag); b <- coef(m); if (is.null(terms)) terms <- names(b)
  cr2 <- if (!is.null(v$q_cr2)) tryCatch(coef_test(m, vcov = v$q_cr2, test = "Satterthwaite"), error = function(e) NULL) else NULL
  rbindlist(lapply(terms, function(t) data.table(model = label, term = t, coef = b[t], irr = exp(b[t]), pct_change = 100 * (exp(b[t]) - 1),
    se_model = sqrt(v$model[t, t]), se_dk = if (!is.null(v$dk)) sqrt(v$dk[t, t]) else NA_real_, se_qtr_hc1 = if (!is.null(v$q_hc1)) sqrt(v$q_hc1[t, t]) else NA_real_,
    se_qtr_cr2 = if (!is.null(cr2)) cr2[t, "SE"] else NA_real_, df_cr2 = if (!is.null(cr2)) cr2[t, "df_Satt"] else NA_real_)))[
    , `:=`(ci_lo_dk = coef - 1.96 * se_dk, ci_hi_dk = coef + 1.96 * se_dk, irr_lo_dk = exp(coef - 1.96 * se_dk), irr_hi_dk = exp(coef + 1.96 * se_dk),
           p_model = 2 * pnorm(-abs(coef / se_model)), p_dk = 2 * pnorm(-abs(coef / se_dk)))]
}
wald <- function(m, V, terms) { b <- coef(m)[terms]; Vt <- V[terms, terms, drop = FALSE]; W <- as.numeric(t(b) %*% solve(Vt) %*% b); data.table(df = length(terms), wald = W, p = pchisq(W, length(terms), lower.tail = FALSE)) }
fits <- function(m, label) data.table(model = label, n = length(m$y), k = length(coef(m)), logLik = as.numeric(logLik(m)), AIC = AIC(m), BIC = BIC(m), deviance = deviance(m), alpha = 1 / m$theta, pearson_chi2_df = sum(residuals(m, "pearson")^2) / df.residual(m))

# ---------------------------------------------------------------------------
# 3. Models
# ---------------------------------------------------------------------------
f_base <- new_project_count ~ technology + technology:t_c
f_es   <- new_project_count ~ technology + technology:t_c + technology:ira_bin
f_pol  <- new_project_count ~ technology + technology:t_c + post_ira_solar + post_ira_wind + post_ira_batt + post_ira_gas + slope_ira_solar + slope_ira_wind + slope_ira_batt + slope_ira_gas +
          tef_law_gas + tef_window_gas + tef_post_gas + obbba_solar + obbba_wind + obbba_batt
f_pol_itc <- update(f_pol, . ~ . + post_itc_batt)
f_pol_house <- new_project_count ~ technology + technology:t_c + post_ira_solar + post_ira_wind + post_ira_batt + post_ira_gas + slope_ira_solar + slope_ira_wind + slope_ira_batt + slope_ira_gas +
          tef_law_gas + tef_window_gas + tef_post_gas + house_solar + house_wind + house_batt
f_pol_cap <- update(f_pol, . ~ . + lcap_base)
M1_base <- fit_nb(f_base, S_full); M2_es <- fit_nb(f_es, S_full); M2_pol <- fit_nb(f_pol, S_full); M2_pol_itc <- fit_nb(f_pol_itc, S_full); M2_pol_house <- fit_nb(f_pol_house, S_full)
# CAPEX-sample versions for like-for-like comparison with Model 1
M1_base_c <- fit_nb(f_base, S_cap); M1_capex_c <- fit_nb(update(f_base, . ~ . + lcap_base), S_cap); M2_pol_c <- fit_nb(f_pol, S_cap); M2_pol_cap_c <- fit_nb(f_pol_cap, S_cap); M2_es_c <- fit_nb(f_es, S_cap)
cmp <- rbind(fits(M1_base, "M1 baseline (tech FE + trends) [full 336]"), fits(M2_es, "M2 IRA event study (tech x 8 bins) [full]"), fits(M2_pol, "M2 policy (IRA level+slope, TEF, OBBBA) [full]"),
             fits(M2_pol_itc, "M2 policy + Battery ITC onset 2023-01 [full]"), fits(M2_pol_house, "M2 policy, 2025 anchor = House bill 2025-05 [full]"),
             fits(M1_base_c, "M1 baseline [CAPEX sample 248]"), fits(M1_capex_c, "M1 CAPEX (A1) [248]"), fits(M2_es_c, "M2 IRA event study [248]"), fits(M2_pol_c, "M2 policy [248]"), fits(M2_pol_cap_c, "M2 policy + CAPEX [248]"))
cmp[, LR_vs_M1_same_sample := c(NA, 2 * (logLik[2] - logLik[1]), 2 * (logLik[3] - logLik[1]), 2 * (logLik[4] - logLik[1]), 2 * (logLik[5] - logLik[1]), NA, 2 * (logLik[7] - logLik[6]), 2 * (logLik[8] - logLik[6]), 2 * (logLik[9] - logLik[6]), 2 * (logLik[10] - logLik[6]))]
cmp[, LR_df := c(NA, k[2] - k[1], k[3] - k[1], k[4] - k[1], k[5] - k[1], NA, k[7] - k[6], k[8] - k[6], k[9] - k[6], k[10] - k[6])]
cmp[, LR_p := pchisq(LR_vs_M1_same_sample, LR_df, lower.tail = FALSE)]
fwrite(cmp, file.path(RES, "model_comparison.csv")); print(cmp[, .(model, n, k, logLik = round(logLik, 1), AIC = round(AIC, 1), BIC = round(BIC, 1), alpha = round(alpha, 3), LR = round(LR_vs_M1_same_sample, 1), LR_df, LR_p = signif(LR_p, 3))])
cat("CAPEX in M2 policy + CAPEX [248]:", round(coef(M2_pol_cap_c)["lcap_base"], 3), " DK SE:", round(sqrt(vcovPL(M2_pol_cap_c, cluster = S_cap$technology, order.by = S_cap$month_index, kernel = "Bartlett", lag = 6)["lcap_base", "lcap_base"]), 3), "\n")

# ---------------------------------------------------------------------------
# 4. Event-study coefficients, pre-trend and post joint tests
# ---------------------------------------------------------------------------
es_terms <- grep("ira_bin", names(coef(M2_es)), value = TRUE)
es_tab <- coefs(M2_es, S_full, "M2 IRA event study", es_terms)
es_tab[, technology := sub("technology(\\w+):ira_bin.*", "\\1", term)][, bin := sub(".*ira_bin", "", term)]
es_tab[, bin := factor(bin, levels = c("m11_m7", "m6_m4", "m3_m1", "p0_p3", "p4_p6", "p7_p12", "p13_p18", "p19plus"))]
fwrite(es_tab, file.path(RES, "event_study_coefficients.csv"))
Vdk <- vcovPL(M2_es, cluster = S_full$technology, order.by = S_full$month_index, kernel = "Bartlett", lag = 6, aggregate = TRUE); Vm <- vcov(M2_es)
jt <- rbindlist(lapply(c("Solar", "Wind", "Battery", "Gas"), function(tt) {
  pre <- grep(paste0("technology", tt, ":ira_bin(m11_m7|m6_m4|m3_m1)$"), names(coef(M2_es)), value = TRUE)
  post <- grep(paste0("technology", tt, ":ira_bin(p0_p3|p4_p6|p7_p12|p13_p18|p19plus)$"), names(coef(M2_es)), value = TRUE)
  early <- grep(paste0("technology", tt, ":ira_bin(p0_p3|p4_p6)$"), names(coef(M2_es)), value = TRUE)
  rbind(cbind(technology = tt, test = "pre-trend bins = 0 (DK)", wald(M2_es, Vdk, pre)), cbind(technology = tt, test = "pre-trend bins = 0 (model)", wald(M2_es, Vm, pre)),
        cbind(technology = tt, test = "post bins = 0 (DK)", wald(M2_es, Vdk, post)), cbind(technology = tt, test = "immediate bins 0..+6 = 0 (DK)", wald(M2_es, Vdk, early)))
}))
# --- coarse pre-bins (-6..-1 merged): Wind has zero entries in every month of the -6..-4 bin (Feb-Apr 2022), which separates ---
S_full[, ira_bin_c := cut(et_ira, breaks = c(-Inf, -12, -7, -1, 3, 6, 12, 18, Inf), labels = c("le_m12", "m11_m7", "m6_m1", "p0_p3", "p4_p6", "p7_p12", "p13_p18", "p19plus"), right = TRUE)]
S_full[, ira_bin_c := relevel(factor(ira_bin_c), ref = "le_m12")]
M2_es_c2 <- fit_nb(new_project_count ~ technology + technology:t_c + technology:ira_bin_c, S_full)
Vdk2 <- vcovPL(M2_es_c2, cluster = S_full$technology, order.by = S_full$month_index, kernel = "Bartlett", lag = 6, aggregate = TRUE)
es_tab_c <- coefs(M2_es_c2, S_full, "M2 IRA event study (coarse pre-bins)", grep("ira_bin_c", names(coef(M2_es_c2)), value = TRUE))
es_tab_c[, technology := sub("technology(\\w+):ira_bin_c.*", "\\1", term)][, bin := sub(".*ira_bin_c", "", term)]
fwrite(es_tab_c, file.path(RES, "event_study_coefficients_coarse_pre.csv"))
jt2 <- rbindlist(lapply(c("Solar", "Wind", "Battery", "Gas"), function(tt) {
  pre <- grep(paste0("technology", tt, ":ira_bin_c(m11_m7|m6_m1)$"), names(coef(M2_es_c2)), value = TRUE)
  post <- grep(paste0("technology", tt, ":ira_bin_c(p0_p3|p4_p6|p7_p12|p13_p18|p19plus)$"), names(coef(M2_es_c2)), value = TRUE)
  early <- grep(paste0("technology", tt, ":ira_bin_c(p0_p3|p4_p6)$"), names(coef(M2_es_c2)), value = TRUE)
  rbind(cbind(technology = tt, test = "coarse: pre-trend bins = 0 (DK)", wald(M2_es_c2, Vdk2, pre)), cbind(technology = tt, test = "coarse: post bins = 0 (DK)", wald(M2_es_c2, Vdk2, post)),
        cbind(technology = tt, test = "coarse: immediate 0..+6 = 0 (DK)", wald(M2_es_c2, Vdk2, early)))
}))
jt <- rbind(jt, jt2); cat("coarse event study AIC:", AIC(M2_es_c2), " BIC:", BIC(M2_es_c2), "\n"); print(jt2)
print(es_tab_c[, .(technology, bin, coef = round(coef, 2), se_dk = round(se_dk, 2), ci_lo_dk = round(ci_lo_dk, 2), ci_hi_dk = round(ci_hi_dk, 2))])
# --- attribution variant: policy model without the Gas post-IRA level/slope (a trend break, not a policy term) ---
M2_pol_noGasIRA <- fit_nb(update(f_pol, . ~ . - post_ira_gas - slope_ira_gas), S_full)
cat("M2 policy without Gas IRA break: AIC", AIC(M2_pol_noGasIRA), " vs with:", AIC(M2_pol), "\n")
print(coefs(M2_pol_noGasIRA, S_full, "M2 policy, no Gas IRA break", c("tef_law_gas", "tef_window_gas", "tef_post_gas"))[, .(model, term, coef = round(coef, 3), irr = round(irr, 2), se_dk = round(se_dk, 3), p_dk = round(p_dk, 3))])
fwrite(jt, file.path(RES, "event_study_joint_tests.csv")); print(jt)
print(es_tab[, .(technology, bin, coef = round(coef, 2), irr = round(irr, 2), se_model = round(se_model, 2), se_dk = round(se_dk, 2), se_qtr_cr2 = round(se_qtr_cr2, 2))])

# policy model coefficients + effect sizes
pol_terms <- setdiff(names(coef(M2_pol)), grep("technology", names(coef(M2_pol)), value = TRUE))
pol_tab <- coefs(M2_pol, S_full, "M2 policy", pol_terms)
pol_tab_itc <- coefs(M2_pol_itc, S_full, "M2 policy + ITC onset", c(pol_terms, "post_itc_batt"))
pol_tab_house <- coefs(M2_pol_house, S_full, "M2 policy (House anchor)", setdiff(names(coef(M2_pol_house)), grep("technology", names(coef(M2_pol_house)), value = TRUE)))
fwrite(rbind(pol_tab, pol_tab_itc, pol_tab_house), file.path(RES, "policy_model_coefficients.csv"))
print(pol_tab[, .(term, coef = round(coef, 3), irr = round(irr, 2), pct = round(pct_change, 1), se_model = round(se_model, 3), se_dk = round(se_dk, 3), se_qtr_cr2 = round(se_qtr_cr2, 3), p_dk = round(p_dk, 3))])
# joint tests in the policy model (DK)
Vp <- vcovPL(M2_pol, cluster = S_full$technology, order.by = S_full$month_index, kernel = "Bartlett", lag = 6, aggregate = TRUE)
jp <- rbind(cbind(test = "IRA level+slope, all tech", wald(M2_pol, Vp, grep("ira", pol_terms, value = TRUE))),
            cbind(test = "IRA Wind level+slope", wald(M2_pol, Vp, c("post_ira_wind", "slope_ira_wind"))), cbind(test = "IRA Battery level+slope", wald(M2_pol, Vp, c("post_ira_batt", "slope_ira_batt"))),
            cbind(test = "IRA Solar level+slope", wald(M2_pol, Vp, c("post_ira_solar", "slope_ira_solar"))), cbind(test = "IRA Gas level+slope (control)", wald(M2_pol, Vp, c("post_ira_gas", "slope_ira_gas"))),
            cbind(test = "TEF terms (Gas)", wald(M2_pol, Vp, c("tef_law_gas", "tef_window_gas", "tef_post_gas"))), cbind(test = "OBBBA terms", wald(M2_pol, Vp, c("obbba_solar", "obbba_wind", "obbba_batt"))))
fwrite(jp, file.path(RES, "policy_model_joint_tests.csv")); print(jp)
# effect sizes: mean observed count before/after each event window per technology and model-implied change
eff <- rbind(
  S_full[technology == "Wind", .(event = "IRA (2022-08)", technology = "Wind", mean_pre12 = mean(new_project_count[et_ira %in% -12:-1]), mean_post12 = mean(new_project_count[et_ira %in% 0:11]), fit_pre12_M1 = mean(fitted(M1_base)[technology == "Wind" & et_ira %in% -12:-1]), fit_post12_M1 = mean(fitted(M1_base)[technology == "Wind" & et_ira %in% 0:11]), fit_pre12_M2 = mean(fitted(M2_pol)[technology == "Wind" & et_ira %in% -12:-1]), fit_post12_M2 = mean(fitted(M2_pol)[technology == "Wind" & et_ira %in% 0:11]))],
  S_full[technology == "Battery", .(event = "IRA (2022-08)", technology = "Battery", mean_pre12 = mean(new_project_count[et_ira %in% -12:-1]), mean_post12 = mean(new_project_count[et_ira %in% 0:11]), fit_pre12_M1 = mean(fitted(M1_base)[technology == "Battery" & et_ira %in% -12:-1]), fit_post12_M1 = mean(fitted(M1_base)[technology == "Battery" & et_ira %in% 0:11]), fit_pre12_M2 = mean(fitted(M2_pol)[technology == "Battery" & et_ira %in% -12:-1]), fit_post12_M2 = mean(fitted(M2_pol)[technology == "Battery" & et_ira %in% 0:11]))],
  S_full[technology == "Solar", .(event = "IRA (2022-08)", technology = "Solar", mean_pre12 = mean(new_project_count[et_ira %in% -12:-1]), mean_post12 = mean(new_project_count[et_ira %in% 0:11]), fit_pre12_M1 = mean(fitted(M1_base)[technology == "Solar" & et_ira %in% -12:-1]), fit_post12_M1 = mean(fitted(M1_base)[technology == "Solar" & et_ira %in% 0:11]), fit_pre12_M2 = mean(fitted(M2_pol)[technology == "Solar" & et_ira %in% -12:-1]), fit_post12_M2 = mean(fitted(M2_pol)[technology == "Solar" & et_ira %in% 0:11]))],
  S_full[technology == "Gas", .(event = "TEF window (2024-04..07) vs prior 12m", technology = "Gas", mean_pre12 = mean(new_project_count[month_index %in% (mi("2024-04") - 12):(mi("2024-04") - 1)]), mean_post12 = mean(new_project_count[tef_window == 1]), fit_pre12_M1 = mean(fitted(M1_base)[technology == "Gas" & month_index %in% (mi("2024-04") - 12):(mi("2024-04") - 1)]), fit_post12_M1 = mean(fitted(M1_base)[technology == "Gas" & tef_window == 1]), fit_pre12_M2 = mean(fitted(M2_pol)[technology == "Gas" & month_index %in% (mi("2024-04") - 12):(mi("2024-04") - 1)]), fit_post12_M2 = mean(fitted(M2_pol)[technology == "Gas" & tef_window == 1]))],
  S_full[technology == "Battery", .(event = "OBBBA (2025-07) vs prior 12m", technology = "Battery", mean_pre12 = mean(new_project_count[month_index %in% (mi("2025-07") - 12):(mi("2025-07") - 1)]), mean_post12 = mean(new_project_count[post_obbba == 1]), fit_pre12_M1 = mean(fitted(M1_base)[technology == "Battery" & month_index %in% (mi("2025-07") - 12):(mi("2025-07") - 1)]), fit_post12_M1 = mean(fitted(M1_base)[technology == "Battery" & post_obbba == 1]), fit_pre12_M2 = mean(fitted(M2_pol)[technology == "Battery" & month_index %in% (mi("2025-07") - 12):(mi("2025-07") - 1)]), fit_post12_M2 = mean(fitted(M2_pol)[technology == "Battery" & post_obbba == 1]))])
fwrite(eff, file.path(RES, "effect_sizes_windows.csv")); print(eff)

# ---------------------------------------------------------------------------
# 5. Residual accounting for the target episodes
# ---------------------------------------------------------------------------
S_full[, `:=`(fit_M1 = fitted(M1_base), fit_M2es = fitted(M2_es), fit_M2pol = fitted(M2_pol), fit_M2itc = fitted(M2_pol_itc), fit_M2noGasIRA = fitted(M2_pol_noGasIRA),
              pr1 = residuals(M1_base, "pearson"), pr2 = residuals(M2_pol, "pearson"), cooks = cooks.distance(M2_pol))]   # all in model (pre-merge) row order
stopifnot(all.equal(S_full$pr2, (S_full$new_project_count - S_full$fit_M2pol) / sqrt(S_full$fit_M2pol * (1 + S_full$fit_M2pol / M2_pol$theta))))
S_cap[, fit_M1capex := fitted(M1_capex_c)]
S_full <- merge(S_full, S_cap[, .(technology, year_month, fit_M1capex)], by = c("technology", "year_month"), all.x = TRUE); setorder(S_full, technology, month_index)
epi <- list(c("Wind", "2023H1"), c("Battery", "2023H1"), c("Gas", "2024H2"), c("Gas", "2025H1"), c("Gas", "2025H2"), c("Battery", "2025H2"), c("Wind", "2022H1"), c("Battery", "2025H1"))
acct <- rbindlist(lapply(epi, function(e) S_full[technology == e[1] & half == e[2], .(technology = e[1], episode = e[2], observed = sum(new_project_count), fit_M1_trend = sum(fit_M1), fit_M1_capex = sum(fit_M1capex),
  fit_M2_es = sum(fit_M2es), fit_M2_policy = sum(fit_M2pol), fit_M2_policy_itc = sum(fit_M2itc), fit_M2_policy_noGasIRA = sum(fit_M2noGasIRA))]))
acct[, `:=`(resid_M1 = observed - fit_M1_trend, resid_capex = observed - fit_M1_capex, resid_M2_es = observed - fit_M2_es, resid_M2_pol = observed - fit_M2_policy)]
acct[, `:=`(pct_explained_M2_es = 100 * (1 - abs(resid_M2_es) / abs(resid_M1)), pct_explained_M2_pol = 100 * (1 - abs(resid_M2_pol) / abs(resid_M1)), pct_explained_capex = 100 * (1 - abs(resid_capex) / abs(resid_M1)))]
fwrite(acct, file.path(RES, "residual_accounting_episodes.csv")); print(acct[, lapply(.SD, function(x) if (is.numeric(x)) round(x, 1) else x)])
# monthly detail for Wind and Battery around IRA and Gas/Battery 2024-25
fwrite(S_full[, .(technology, year_month, month_index, et_ira, new_project_count, fit_M1, fit_M1capex, fit_M2es, fit_M2pol, resid_M1 = new_project_count - fit_M1, resid_M2pol = new_project_count - fit_M2pol,
                  pearson_M2pol = pr2)], file.path(RES, "fitted_monthly_all_models.csv"))

# ---------------------------------------------------------------------------
# 6. Placebos: IRA anchor shifted -6 / +6; pseudo-break 12 months before (2021-08); TEF/OBBBA anchors shifted
# ---------------------------------------------------------------------------
plac <- function(anchor_ym, label) {
  d <- copy(S_full); A <- mi(anchor_ym); d[, post := as.integer(month_index >= A)]; d[, post_t := pmax(0, month_index - A)]
  d[, `:=`(ps = post * is_solar, pw = post * is_wind, pb = post * is_batt, pg = post * is_gas, ss = post_t * is_solar, sw = post_t * is_wind, sb = post_t * is_batt, sg = post_t * is_gas)]
  m <- fit_nb(new_project_count ~ technology + technology:t_c + ps + pw + pb + pg + ss + sw + sb + sg, d)
  V <- vcovPL(m, cluster = d$technology, order.by = d$month_index, kernel = "Bartlett", lag = 6, aggregate = TRUE)
  rbindlist(lapply(list(c("Solar", "ps", "ss"), c("Wind", "pw", "sw"), c("Battery", "pb", "sb"), c("Gas", "pg", "sg")), function(x) data.table(placebo = label, anchor = anchor_ym, technology = x[1],
    level = coef(m)[x[2]], level_se_dk = sqrt(V[x[2], x[2]]), slope = coef(m)[x[3]], slope_se_dk = sqrt(V[x[3], x[3]]), joint_p_dk = wald(m, V, x[2:3])$p, AIC = AIC(m))))
}
plc <- rbind(plac("2022-08", "actual IRA"), plac("2022-02", "IRA -6 months"), plac("2023-02", "IRA +6 months"), plac("2021-08", "pseudo-break -12 months"), plac("2023-01", "storage ITC effective"))
fwrite(plc, file.path(RES, "placebo_ira_anchor.csv")); print(plc[, .(placebo, technology, level = round(level, 2), level_se_dk = round(level_se_dk, 2), slope = round(slope, 4), slope_se_dk = round(slope_se_dk, 4), joint_p_dk = round(joint_p_dk, 3), AIC = round(AIC, 1))])
# Battery 2025: pre-trend check in the 6 months before the House bill / OBBBA
pre25 <- S_full[technology == "Battery" & month_index %in% (mi("2024-11")):(mi("2025-06")), .(year_month, new_project_count, fit_M1 = round(fit_M1, 1), pearson_M1 = round((new_project_count - fit_M1) / sqrt(fit_M1 * (1 + fit_M1 / M1_base$theta)), 2))]
fwrite(pre25, file.path(RES, "battery_2025_pre_event_months.csv")); print(pre25)
gas2425 <- S_full[technology == "Gas" & month_index >= mi("2024-01"), .(year_month, new_project_count, fit_M1 = round(fit_M1, 2), fit_M2pol = round(fit_M2pol, 2))]
fwrite(gas2425, file.path(RES, "gas_2024_2025_monthly.csv"))
wind_ira <- S_full[technology == "Wind" & et_ira %in% -12:18, .(year_month, et_ira, new_project_count, fit_M1 = round(fit_M1, 2), fit_M2es = round(fit_M2es, 2), fit_M2pol = round(fit_M2pol, 2))]
fwrite(wind_ira, file.path(RES, "wind_around_ira_monthly.csv")); print(wind_ira)
batt_ira <- S_full[technology == "Battery" & et_ira %in% -12:18, .(year_month, et_ira, new_project_count, fit_M1 = round(fit_M1, 2), fit_M2es = round(fit_M2es, 2), fit_M2pol = round(fit_M2pol, 2), fit_M2itc = round(fit_M2itc, 2))]
fwrite(batt_ira, file.path(RES, "battery_around_ira_monthly.csv")); print(batt_ira)

# ---------------------------------------------------------------------------
# 7. Diagnostics on M2 policy
# ---------------------------------------------------------------------------
# pr1, pr2 computed in model order above
lb <- S_full[, .(ljung_box12_M1 = Box.test(pr1, lag = 12, type = "Ljung")$p.value, ljung_box12_M2 = Box.test(pr2, lag = 12, type = "Ljung")$p.value, sd_M1 = sd(pr1), sd_M2 = sd(pr2)), by = technology]
fwrite(lb, file.path(RES, "diag_ljungbox.csv")); print(lb)
cc <- cor(dcast(S_full, year_month ~ technology, value.var = "pr2")[, -1]); fwrite(as.data.table(cc, keep.rownames = "technology"), file.path(RES, "diag_resid_crosscorr_M2.csv"))
fwrite(S_full[order(-cooks)][1:15, .(technology, year_month, new_project_count, fit_M2pol = round(fit_M2pol, 2), pr2 = round(pr2, 2), cooks = signif(cooks, 3))], file.path(RES, "diag_influential_M2.csv"))
ep2 <- S_full[, .(mean_pearson_M1 = mean(pr1), mean_pearson_M2 = mean(pr2), obs = sum(new_project_count), fit_M1 = sum(fit_M1), fit_M2 = sum(fit_M2pol)), by = .(technology, half)]
fwrite(ep2, file.path(RES, "diag_episodes_halfyear_M1_M2.csv")); print(ep2[abs(mean_pearson_M2) > 0.5])

# ---------------------------------------------------------------------------
# 8. Expanding-window out-of-sample (events only usable once inside the training window)
# ---------------------------------------------------------------------------
oos <- rbindlist(lapply(2023:2025, function(yr) {
  tr <- S_full[year < yr]; te <- S_full[year == yr]
  # policy terms that are identically zero in training are dropped (not estimable); test-period post-event values are set to 0 for those terms
  pol_all <- c("post_ira_solar", "post_ira_wind", "post_ira_batt", "post_ira_gas", "slope_ira_solar", "slope_ira_wind", "slope_ira_batt", "slope_ira_gas", "tef_law_gas", "tef_window_gas", "tef_post_gas", "obbba_solar", "obbba_wind", "obbba_batt")
  usable <- pol_all[sapply(pol_all, function(v) any(tr[[v]] != 0))]
  te2 <- copy(te); for (v in setdiff(pol_all, usable)) te2[, (v) := 0]
  m1 <- fit_nb(f_base, tr); m2 <- if (length(usable)) fit_nb(as.formula(paste("new_project_count ~ technology + technology:t_c +", paste(usable, collapse = " + "))), tr) else m1
  pr1 <- predict(m1, newdata = te, type = "response"); pr2 <- predict(m2, newdata = te2, type = "response")
  dev <- function(y, mu) 2 * sum(ifelse(y > 0, y * log(y / mu), 0) - (y - mu))
  rbind(data.table(test_year = yr, model = "M1 baseline", usable_policy_terms = NA_character_, MAE = mean(abs(te$new_project_count - pr1)), RMSE = sqrt(mean((te$new_project_count - pr1)^2)), poisson_dev = dev(te$new_project_count, pr1)),
        data.table(test_year = yr, model = "M2 policy (terms known at training end)", usable_policy_terms = paste(usable, collapse = ","), MAE = mean(abs(te$new_project_count - pr2)), RMSE = sqrt(mean((te$new_project_count - pr2)^2)), poisson_dev = dev(te$new_project_count, pr2)))
}))
fwrite(oos, file.path(RES, "oos_expanding_window.csv")); print(oos)

# ---------------------------------------------------------------------------
# 9. Plots
# ---------------------------------------------------------------------------
PAL <- c(Battery = "#2a78d6", Solar = "#eb6834", Wind = "#1baf7a", Gas = "#52514e"); SURF <- "#fcfcfb"
thm <- theme_minimal(base_size = 11) + theme(plot.background = element_rect(fill = SURF, colour = NA), panel.grid.minor = element_blank(), legend.position = "top", legend.title = element_blank())
es_plot <- copy(es_tab_c); es_plot[, technology := factor(technology, levels = c("Solar", "Wind", "Battery", "Gas"))]
ref <- data.table(technology = factor(c("Solar", "Wind", "Battery", "Gas"), levels = c("Solar", "Wind", "Battery", "Gas")), bin = "le_m12", coef = 0, ci_lo_dk = 0, ci_hi_dk = 0)
es_plot <- rbind(es_plot[, .(technology, bin = as.character(bin), coef, ci_lo_dk, ci_hi_dk)], ref)
es_plot[, bin := factor(bin, levels = c("le_m12", "m11_m7", "m6_m1", "p0_p3", "p4_p6", "p7_p12", "p13_p18", "p19plus"), labels = c("<= -12 (ref)", "-11..-7", "-6..-1", "0..+3", "+4..+6", "+7..+12", "+13..+18", "+19 and later"))]
g1 <- ggplot(es_plot, aes(bin, coef, colour = technology, group = technology)) + geom_hline(yintercept = 0, colour = "#52514e") + geom_vline(xintercept = 3.5, linetype = "22", colour = "#9a9891") +
  geom_errorbar(aes(ymin = ci_lo_dk, ymax = ci_hi_dk), width = 0.2) + geom_point(size = 2.6) + geom_line(linewidth = 0.6, alpha = 0.6) + facet_wrap(~technology, ncol = 2) +
  scale_colour_manual(values = PAL, guide = "none") + thm + theme(axis.text.x = element_text(angle = 40, hjust = 1)) +
  labs(title = "IRA event study: technology-specific event-time coefficients, reference = 12+ months before Aug 2022",
       subtitle = "NB2 with technology FE and technology-specific trends; pre-bins -6..-1 merged (Wind has zero entries Feb-Apr 2022).\nBars = 95% CI Driscoll-Kraay (6 lags). Dashed line = enactment.", x = "Months relative to Aug 2022 (bins)", y = "Coefficient (log expected entries)")
ggsave(file.path(RES, "plots/P1_ira_event_study.png"), g1, width = 10, height = 7, dpi = 150, bg = SURF)
S_full[, date := as.Date(paste0(year_month, "-01"))]
g2 <- ggplot(S_full, aes(date)) + geom_col(aes(y = new_project_count, fill = technology), width = 25, alpha = 0.45) +
  geom_line(aes(y = fit_M1, linetype = "M1 baseline (trends)"), colour = "#0b0b0b", linewidth = 0.7) + geom_line(aes(y = fit_M2pol, linetype = "M2 policy"), colour = "#1f5b8e", linewidth = 0.9) +
  facet_wrap(~technology, scales = "free_y", ncol = 1) + scale_fill_manual(values = PAL, guide = "none") + scale_linetype_manual(values = c("22", "solid")) + thm +
  labs(title = "Observed monthly entries (bars) vs fitted: M1 baseline and M2 policy/event model", x = NULL, y = "Projects per month")
ggsave(file.path(RES, "plots/P2_observed_vs_fitted_M1_M2.png"), g2, width = 10, height = 9, dpi = 150, bg = SURF)
g3 <- ggplot(S_full, aes(date, pr2, colour = technology)) + geom_hline(yintercept = 0, colour = "#52514e") + geom_line(linewidth = 0.7) + geom_point(size = 1.1) + facet_wrap(~technology, ncol = 1) +
  scale_colour_manual(values = PAL, guide = "none") + thm + labs(title = "Pearson residuals after M2 policy/event model", x = NULL, y = "Pearson residual")
ggsave(file.path(RES, "plots/P3_residuals_M2.png"), g3, width = 10, height = 8, dpi = 150, bg = SURF)
ap <- melt(acct[, .(episode = paste(technology, episode), `M1 trend` = resid_M1, `M1 CAPEX` = resid_capex, `M2 event study` = resid_M2_es, `M2 policy` = resid_M2_pol)], id.vars = "episode")
g4 <- ggplot(ap, aes(episode, value, fill = variable)) + geom_hline(yintercept = 0, colour = "#52514e") + geom_col(position = position_dodge(width = 0.8), width = 0.7) +
  scale_fill_manual(values = c("#9a9891", "#52514e", "#6da7ec", "#1f5b8e")) + thm + theme(axis.text.x = element_text(angle = 30, hjust = 1)) +
  labs(title = "Episode residuals (observed minus fitted entries, summed over the half-year) by model", x = NULL, y = "Observed − fitted (projects)")
ggsave(file.path(RES, "plots/P4_episode_residuals.png"), g4, width = 10, height = 5.5, dpi = 150, bg = SURF)
saveRDS(list(M1_base = M1_base, M2_es = M2_es, M2_pol = M2_pol, M2_pol_itc = M2_pol_itc, M2_pol_house = M2_pol_house, M1_capex_c = M1_capex_c, M2_pol_cap_c = M2_pol_cap_c), file.path(RES, "model_objects.rds"))
cat("\nDone. Results in", RES, "\n")
