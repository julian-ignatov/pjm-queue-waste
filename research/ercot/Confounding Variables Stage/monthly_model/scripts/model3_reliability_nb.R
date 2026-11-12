# model3_reliability_nb.R — MODEL 3: ERCOT load-growth / reliability expectations and Gas entry
# Gas-only NB2 (counts) and PPML (MW). Expectation variables are publication-vintage step functions.
suppressMessages({library(data.table); library(MASS); library(sandwich); library(lmtest); library(clubSandwich); library(ggplot2)})
ROOT <- here::here("research/ercot/Confounding Variables Stage/monthly_model")
RES  <- file.path(ROOT, "results/model3_reliability"); SRC <- file.path(RES, "source_data"); dir.create(file.path(RES, "plots"), showWarnings = FALSE, recursive = TRUE)
p <- fread(file.path(ROOT, "data/ercot_technology_month_panel.csv")); setorder(p, technology, month_index)
p[, technology := factor(technology, levels = c("Solar", "Wind", "Battery", "Gas"))]; p[, t_c := month_index - 42.5]
mi <- function(ym) { y <- as.integer(substr(ym, 1, 4)); m <- as.integer(substr(ym, 6, 7)); (y - 2019L) * 12L + m }
avail_month <- function(d) { d <- as.IDate(d); y <- year(d) + (month(d) == 12); m <- ifelse(month(d) == 12, 1L, month(d) + 1L); (y - 2019L) * 12L + m }  # first full month after publication

# ---------------------------------------------------------------------------
# 1. Expectation series from ERCOT publications
# ---------------------------------------------------------------------------
lt <- fread(file.path(SRC, "ercot_ltlf_vintages_raw.csv")); ld <- fread(file.path(SRC, "ercot_ltlf_publication_dates.csv"))
ltp <- lt[series != "ERCOT LTLF 2025 - TSP Provided"]                     # primary: ERCOT's own forecast (2025 = ERCOT Adjusted)
ltv <- ltp[, {y0 <- vintage; pk <- function(y) summer_peak_mw[forecast_year == y]
  .(peak_y0 = pk(y0), peak_y3 = pk(y0 + 3), peak_y5 = pk(y0 + 5), peak_2030 = if (any(forecast_year == 2030)) pk(2030) else NA_real_)}, by = .(vintage, series)]
ltv <- merge(ltv, ld[series != "ERCOT LTLF 2025 - TSP Provided", .(vintage, publication_date, developer_information_date)], by = "vintage")
setorder(ltv, vintage)
ltv[, `:=`(ltlf_growth3 = peak_y3 / peak_y0 - 1, ltlf_growth5 = peak_y5 / peak_y0 - 1)]
# revision at a fixed target year: this vintage's forecast for (vintage+3) vs previous vintage's forecast for the same calendar year
ltv[, ltlf_rev_y3 := sapply(seq_len(.N), function(i) { if (i == 1) return(NA_real_); ty <- vintage[i] + 3
  prev <- ltp[vintage == ltv$vintage[i - 1] & forecast_year == ty, summer_peak_mw]; if (!length(prev)) return(NA_real_); peak_y3[i] / prev - 1 })]
ltv[, avail_mi := avail_month(developer_information_date)]; ltv[, avail_mi_posted := avail_month(publication_date)]
tsp <- lt[series == "ERCOT LTLF 2025 - TSP Provided", .(peak_y0 = summer_peak_mw[forecast_year == 2025], peak_y5 = summer_peak_mw[forecast_year == 2030])][, growth5 := peak_y5 / peak_y0 - 1]
fwrite(ltv, file.path(RES, "ltlf_vintage_table.csv")); print(ltv[, .(vintage, publication_date, developer_information_date, peak_y0 = round(peak_y0), peak_y3 = round(peak_y3), peak_y5 = round(peak_y5), peak_2030 = round(peak_2030), growth3 = round(ltlf_growth3, 3), growth5 = round(ltlf_growth5, 3), rev_y3 = round(ltlf_rev_y3, 3))])
cat("2025 TSP-provided alternative: 5-yr growth", round(tsp$growth5, 3), "\n")

cd <- fread(file.path(SRC, "ercot_cdr_vintages.csv")); setorder(cd, publication_date)
cd[, `:=`(cdr_prm_h1 = prm_y1, cdr_prm_h2 = prm_y2, cdr_prm_h3 = prm_y3, cdr_prm_min5 = pmin(prm_y1, prm_y2, prm_y3, prm_y4, prm_y5), cdr_peak_growth = peak_y5 / peak_y1 - 1)]
# revision of the demand forecast for a fixed calendar year (this edition's y2 vs previous edition's forecast for that same year)
cd[, cdr_rev_fixed := sapply(seq_len(.N), function(i) { if (i == 1) return(NA_real_); ty <- y1[i] + 1; pr <- cd[i - 1]
  prev <- switch(as.character(ty - pr$y1 + 1), "1" = pr$peak_y1, "2" = pr$peak_y2, "3" = pr$peak_y3, "4" = pr$peak_y4, "5" = pr$peak_y5, NA_real_); peak_y2[i] / prev - 1 })]
cd[, cdr_prm_h2_change := cdr_prm_h2 - shift(cdr_prm_h2)]
cd[, avail_mi := avail_month(publication_date)]
fwrite(cd, file.path(RES, "cdr_vintage_table.csv")); print(cd[, .(cdr_edition, publication_date, y1, peak_y1, prm_h1 = cdr_prm_h1, prm_h2 = cdr_prm_h2, prm_h3 = cdr_prm_h3, prm_min5 = cdr_prm_min5, growth = round(cdr_peak_growth, 3), rev_fixed = round(cdr_rev_fixed, 3), avail_mi)])

# step functions on the monthly grid (value available on the first day of the month)
grid <- data.table(month_index = 1:84)
step <- function(tab, key, val, out) { grid[, (out) := sapply(month_index, function(t) { v <- tab[get(key) <= t]; if (nrow(v)) tail(v[[val]], 1) else NA_real_ })] }
for (v in c("ltlf_growth3", "ltlf_growth5", "ltlf_rev_y3", "peak_2030", "vintage")) step(ltv, "avail_mi", v, paste0(v, if (v == "vintage") "_ltlf" else ""))
setnames(grid, "peak_2030", "ltlf_peak_2030")
ltv_p <- copy(ltv)[, avail_mi := avail_mi_posted]; step(ltv_p, "avail_mi", "ltlf_growth5", "ltlf_growth5_posted")
for (v in c("cdr_prm_h1", "cdr_prm_h2", "cdr_prm_h3", "cdr_prm_min5", "cdr_peak_growth", "cdr_rev_fixed", "cdr_prm_h2_change")) step(cd, "avail_mi", v, v)
grid[, cdr_edition := sapply(month_index, function(t) { v <- cd[avail_mi <= t]; if (nrow(v)) tail(v$cdr_edition, 1) else NA_character_ })]
# lead placebos: next vintage's value
lead_step <- function(tab, key, val, out) { grid[, (out) := sapply(month_index, function(t) { v <- tab[get(key) > t]; if (nrow(v)) head(v[[val]], 1) else NA_real_ })] }
lead_step(ltv, "avail_mi", "ltlf_growth5", "ltlf_growth5_lead"); lead_step(cd, "avail_mi", "cdr_prm_h2", "cdr_prm_h2_lead")
grid[, ltlf_block := paste0("L", vintage_ltlf)]; grid[, cdr_block := cdr_edition]
# major-revision flags by ex ante rule: |LTLF 3-yr-ahead revision| > 10% ; CDR h2 PRM change < -10 pp
ltv[, major_ltlf := !is.na(ltlf_rev_y3) & abs(ltlf_rev_y3) > 0.10]; cd[, major_cdr := !is.na(cdr_prm_h2_change) & cdr_prm_h2_change < -10]
cat("Major LTLF revisions:", paste(ltv[major_ltlf == TRUE, paste(vintage, round(ltlf_rev_y3, 3))], collapse = "; "), "\n")
cat("Major CDR PRM drops:", paste(cd[major_cdr == TRUE, paste(cdr_edition, cdr_prm_h2_change)], collapse = "; "), "\n")
fwrite(grid, file.path(RES, "reliability_series_monthly.csv"))
p <- merge(p, grid, by = "month_index", all.x = TRUE); setorder(p, technology, month_index)
# realized headroom bins (non-overlapping, lagged)
p[, `:=`(hr_l1_3 = frollmean(shift(firm_headroom_gw, 1), 3), hr_l4_9 = frollmean(shift(firm_headroom_gw, 4), 6)), by = technology]
# policy terms (Model 2 Gas benchmark)
p[, `:=`(post_tef_law = as.integer(month_index >= mi("2023-06")), tef_window = as.integer(month_index >= mi("2024-04") & month_index <= mi("2024-07")), post_tef_window = as.integer(month_index >= mi("2024-08")))]
p[, half := paste0(year, ifelse(month <= 6, "H1", "H2"))]
g <- p[technology == "Gas"]
fwrite(g[, .(year_month, month_index, new_project_count, new_mw, avg_project_mw, median_project_mw, firm_headroom_gw, hr_l1_3, hr_l4_9, ltlf_growth5, ltlf_growth3, ltlf_rev_y3, ltlf_peak_2030, cdr_prm_h2, cdr_prm_h3, cdr_prm_min5, cdr_peak_growth, cdr_rev_fixed, vintage_ltlf, cdr_edition)], file.path(RES, "gas_monthly_analysis_data.csv"))

# ---------------------------------------------------------------------------
# 2. Estimation helpers (single series: HAC Newey-West; block clusters by vintage)
# ---------------------------------------------------------------------------
fit_nb <- function(f, d) glm.nb(f, data = d, control = glm.control(maxit = 500))
fit_pp <- function(f, d) glm(f, data = d, family = quasipoisson)
vc <- function(m, d, blockvar) list(model = vcov(m), hac = NeweyWest(m, lag = 6, prewhite = FALSE, adjust = TRUE),
  blk = if (!is.null(blockvar)) tryCatch(vcovCL(m, cluster = d[[blockvar]], type = "HC1"), error = function(e) NULL) else NULL,
  cr2 = if (!is.null(blockvar)) tryCatch(vcovCR(m, cluster = d[[blockvar]], type = "CR2"), error = function(e) NULL) else NULL)
crow <- function(m, d, term, label, blockvar = NULL, scale = 1) {
  v <- vc(m, d, blockvar); b <- coef(m)[term] * scale
  se <- function(V) if (is.null(V)) NA_real_ else sqrt(V[term, term]) * scale
  cr2 <- if (!is.null(v$cr2)) tryCatch(coef_test(m, vcov = v$cr2, test = "Satterthwaite")[term, ], error = function(e) NULL) else NULL
  data.table(model = label, term = term, n = nrow(d), n_blocks = if (!is.null(blockvar)) uniqueN(d[[blockvar]]) else NA_integer_, coef = b, irr = exp(b),
             se_model = se(v$model), se_hac = se(v$hac), se_block_hc1 = se(v$blk), se_block_cr2 = if (!is.null(cr2)) cr2$SE * scale else NA_real_, df_cr2 = if (!is.null(cr2)) cr2$df else NA_real_,
             p_hac = 2 * pnorm(-abs(b / se(v$hac))), p_cr2 = if (!is.null(cr2)) cr2$p_Satt else NA_real_,
             ci_lo_hac = b - 1.96 * se(v$hac), ci_hi_hac = b + 1.96 * se(v$hac),
             logLik = if (inherits(m, "negbin")) as.numeric(logLik(m)) else NA_real_, AIC = if (inherits(m, "negbin")) AIC(m) else NA_real_, BIC = if (inherits(m, "negbin")) BIC(m) else NA_real_,
             alpha = if (inherits(m, "negbin")) 1 / m$theta else NA_real_, deviance = deviance(m))
}
fits <- function(m, label) data.table(model = label, n = length(m$y), k = length(coef(m)), logLik = as.numeric(logLik(m)), AIC = AIC(m), BIC = BIC(m), deviance = deviance(m), alpha = 1 / m$theta,
                                       lb12_p = Box.test(residuals(m, "pearson"), lag = 12, type = "Ljung")$p.value)
oos <- function(f, d, label, drop_unknown = character(0)) rbindlist(lapply(2023:2025, function(yr) {
  tr <- d[year < yr]; te <- d[year == yr]; te2 <- copy(te)
  usable <- setdiff(all.vars(f)[-1], c("t_c", "quarter_of_year")); if (length(usable)) usable <- usable[vapply(usable, function(v) any(tr[[v]] != 0, na.rm = TRUE), logical(1))]
  for (v in setdiff(drop_unknown, usable)) te2[, (v) := 0]
  m <- tryCatch(fit_nb(f, tr), error = function(e) NULL); if (is.null(m)) return(NULL)
  pr <- predict(m, newdata = te2, type = "response"); dev <- 2 * sum(ifelse(te$new_project_count > 0, te$new_project_count * log(te$new_project_count / pr), 0) - (te$new_project_count - pr))
  data.table(model = label, test_year = yr, MAE = mean(abs(te$new_project_count - pr)), RMSE = sqrt(mean((te$new_project_count - pr)^2)), poisson_dev = dev) }))

# ---------------------------------------------------------------------------
# 3. Gas-only models
# ---------------------------------------------------------------------------
g[, quarter_of_year := factor((month - 1) %/% 3 + 1)]
G0  <- fit_nb(new_project_count ~ t_c, g); G0q <- fit_nb(new_project_count ~ t_c + quarter_of_year, g)
cat("Seasonality LR (G0q vs G0): stat", round(2 * (logLik(G0q) - logLik(G0)), 2), " p", round(pchisq(2 * (logLik(G0q) - logLik(G0)), 3, lower.tail = FALSE), 3), " dAIC", round(AIC(G0q) - AIC(G0), 1), "\n")
GP  <- fit_nb(new_project_count ~ t_c + post_tef_law + tef_window + post_tef_window, g)
gh <- g[!is.na(hr_l4_9)]
G1a <- fit_nb(new_project_count ~ t_c + firm_headroom_gw, g); G1b <- fit_nb(new_project_count ~ t_c + hr_l1_3 + hr_l4_9, gh)
gl <- g[!is.na(ltlf_growth5)]
G2a <- fit_nb(new_project_count ~ t_c + ltlf_growth5, gl); G2b <- fit_nb(new_project_count ~ t_c + ltlf_growth3, gl); G2c <- fit_nb(new_project_count ~ t_c + I(ltlf_peak_2030 / 1000), g[!is.na(ltlf_peak_2030)])
gr <- g[!is.na(ltlf_rev_y3)]
G3a <- fit_nb(new_project_count ~ t_c + ltlf_rev_y3, gr); G3b <- fit_nb(new_project_count ~ t_c + cdr_rev_fixed, g[!is.na(cdr_rev_fixed)])
gc <- g[!is.na(cdr_prm_h2)]
G4a <- fit_nb(new_project_count ~ t_c + cdr_prm_h2, gc); G4b <- fit_nb(new_project_count ~ t_c + cdr_prm_h3, gc); G4c <- fit_nb(new_project_count ~ t_c + cdr_prm_min5, gc); G4d <- fit_nb(new_project_count ~ t_c + cdr_peak_growth, gc)
# nulls on each sub-sample for fair LR
G0_l <- fit_nb(new_project_count ~ t_c, gl); G0_r <- fit_nb(new_project_count ~ t_c, gr); G0_c <- fit_nb(new_project_count ~ t_c, gc); G0_h <- fit_nb(new_project_count ~ t_c, gh)
rows <- rbind(
  crow(G1a, g, "firm_headroom_gw", "G1a realized headroom (t)"), crow(G1b, gh, "hr_l1_3", "G1b headroom bin t-1..-3"), crow(G1b, gh, "hr_l4_9", "G1b headroom bin t-4..-9"),
  crow(G2a, gl, "ltlf_growth5", "G2a LTLF expected 5-yr peak growth", "ltlf_block", scale = 0.10), crow(G2b, gl, "ltlf_growth3", "G2b LTLF expected 3-yr growth", "ltlf_block", scale = 0.10),
  crow(G2c, g[!is.na(ltlf_peak_2030)], "I(ltlf_peak_2030/1000)", "G2c LTLF 2030 peak (GW)", "ltlf_block"),
  crow(G3a, gr, "ltlf_rev_y3", "G3a LTLF 3-yr-ahead revision", "ltlf_block", scale = 0.10), crow(G3b, g[!is.na(cdr_rev_fixed)], "cdr_rev_fixed", "G3b CDR fixed-year demand revision", "cdr_block", scale = 0.10),
  crow(G4a, gc, "cdr_prm_h2", "G4a CDR PRM 2nd summer (per pp)", "cdr_block"), crow(G4b, gc, "cdr_prm_h3", "G4b CDR PRM 3rd summer (per pp)", "cdr_block"), crow(G4c, gc, "cdr_prm_min5", "G4c CDR min 5-yr PRM (per pp)", "cdr_block"),
  crow(G4d, gc, "cdr_peak_growth", "G4d CDR 5-yr demand growth", "cdr_block", scale = 0.10))
rows[, scale_note := fifelse(grepl("growth|revision", model), "coef per +10 percentage points", fifelse(grepl("PRM", model), "coef per +1 pp reserve margin", fifelse(grepl("headroom", model), "coef per +1 GW", "coef per +1 GW")))]
fwrite(rows, file.path(RES, "gas_count_model_coefficients.csv"))
print(rows[, .(model, n, n_blocks, coef = round(coef, 3), irr = round(irr, 3), se_model = round(se_model, 3), se_hac = round(se_hac, 3), se_cr2 = round(se_block_cr2, 3), p_hac = round(p_hac, 3), p_cr2 = round(p_cr2, 3), AIC = round(AIC, 1))])
cmp <- rbind(fits(G0, "G0 trend [84]"), fits(G0q, "G0 + quarter [84]"), fits(GP, "G-policy (TEF) [84]"), fits(G1a, "G1a realized headroom [84]"), fits(G0_h, "G0 on headroom-bin sample [75]"), fits(G1b, "G1b headroom bins [75]"),
             fits(G0_l, "G0 on LTLF sample"), fits(G2a, "G2a LTLF growth5"), fits(G2b, "G2b LTLF growth3"), fits(G0_r, "G0 on LTLF-revision sample"), fits(G3a, "G3a LTLF revision"),
             fits(G0_c, "G0 on CDR sample"), fits(G4a, "G4a CDR PRM h2"), fits(G4b, "G4b CDR PRM h3"), fits(G4c, "G4c CDR min PRM"), fits(G4d, "G4d CDR growth"), fits(G3b, "G3b CDR revision"))
# preferred: lowest AIC among expectation families on their samples (compared to own null)
cmp[, dAIC_vs_own_null := AIC - c(NA, NA, AIC[1], AIC[1], NA, AIC[5], NA, AIC[7], AIC[7], NA, AIC[10], NA, AIC[12], AIC[12], AIC[12], AIC[12], AIC[12])]
fwrite(cmp, file.path(RES, "gas_count_model_comparison.csv")); print(cmp[, .(model, n, k, logLik = round(logLik, 1), AIC = round(AIC, 1), BIC = round(BIC, 1), alpha = round(alpha, 3), dAIC = round(dAIC_vs_own_null, 1), lb12_p = round(lb12_p, 3))])

# preferred reliability variables: LTLF growth5 (expectations) and CDR PRM h2 (balance); combined and with policy
G4  <- fit_nb(new_project_count ~ t_c + ltlf_growth5 + cdr_prm_h2, gc)
G4P <- fit_nb(new_project_count ~ t_c + ltlf_growth5 + cdr_prm_h2 + post_tef_law + tef_window + post_tef_window, gc)
GPc <- fit_nb(new_project_count ~ t_c + post_tef_law + tef_window + post_tef_window, gc); G2c_ <- fit_nb(new_project_count ~ t_c + ltlf_growth5, gc); G4a_ <- fit_nb(new_project_count ~ t_c + cdr_prm_h2, gc)
G2P <- fit_nb(new_project_count ~ t_c + ltlf_growth5 + post_tef_law + tef_window + post_tef_window, gc)
G4q <- fit_nb(new_project_count ~ t_c + quarter_of_year + ltlf_growth5 + cdr_prm_h2, gc)
cat("G4 with quarter dummies: AIC", round(AIC(G4q),1), " vs G4", round(AIC(G4),1), "; LTLF growth5 per 10pp", round(0.1*coef(G4q)["ltlf_growth5"],3), " CDR PRM h2", round(coef(G4q)["cdr_prm_h2"],3), "
")
cat("VIF-type check: cor(ltlf_growth5, cdr_prm_h2) on CDR sample =", round(cor(gc$ltlf_growth5, gc$cdr_prm_h2), 3), "\n")
comb <- rbind(fits(G0_c, "G0 [CDR sample]"), fits(GPc, "policy only"), fits(G2c_, "LTLF growth5 only"), fits(G4a_, "CDR PRM h2 only"), fits(G4, "LTLF growth5 + CDR PRM h2"), fits(G2P, "LTLF growth5 + policy"), fits(G4P, "LTLF growth5 + CDR PRM h2 + policy"))
fwrite(comb, file.path(RES, "gas_reliability_vs_policy.csv")); print(comb[, .(model, k, AIC = round(AIC, 1), BIC = round(BIC, 1), alpha = round(alpha, 3), lb12_p = round(lb12_p, 3))])
comb_coef <- rbind(crow(G4, gc, "ltlf_growth5", "G4 combined: LTLF growth5", "ltlf_block", 0.10), crow(G4, gc, "cdr_prm_h2", "G4 combined: CDR PRM h2", "cdr_block"),
                   crow(G4P, gc, "ltlf_growth5", "G4+policy: LTLF growth5", "ltlf_block", 0.10), crow(G4P, gc, "cdr_prm_h2", "G4+policy: CDR PRM h2", "cdr_block"),
                   crow(G2P, gc, "ltlf_growth5", "LTLF growth5 + policy", "ltlf_block", 0.10), crow(G4P, gc, "tef_window", "G4+policy: TEF window"), crow(G4P, gc, "post_tef_window", "G4+policy: TEF post"))
fwrite(comb_coef, file.path(RES, "gas_reliability_vs_policy_coefficients.csv")); print(comb_coef[, .(model, coef = round(coef, 3), irr = round(irr, 3), se_hac = round(se_hac, 3), se_cr2 = round(se_block_cr2, 3), p_hac = round(p_hac, 3), p_cr2 = round(p_cr2, 3))])

# ---------------------------------------------------------------------------
# 4. Block-level companions (one obs per vintage block)
# ---------------------------------------------------------------------------
blk <- function(d, bvar, xvar, lab) { b <- d[!is.na(get(xvar)), .(months = .N, total = sum(new_project_count), mean_count = mean(new_project_count), x = get(xvar)[1], mid_t = mean(t_c)), by = c(bvar)]
  m1 <- lm(log(mean_count + 0.5) ~ x + mid_t, b); m2 <- glm.nb(total ~ x + mid_t + offset(log(months)), b)
  data.table(companion = lab, n_blocks = nrow(b), ols_coef = coef(m1)["x"], ols_se = sqrt(vcov(m1)["x", "x"]), nb_coef = coef(m2)["x"], nb_se = sqrt(vcov(m2)["x", "x"]), data = list(b)) }
bl <- rbind(blk(g, "ltlf_block", "ltlf_growth5", "LTLF growth5 (per unit)"), blk(g, "cdr_block", "cdr_prm_h2", "CDR PRM h2 (per pp)"), blk(g, "ltlf_block", "ltlf_rev_y3", "LTLF revision y3 (per unit)"))
fwrite(bl[, !"data"], file.path(RES, "block_level_companions.csv")); print(bl[, !"data"])
fwrite(rbindlist(lapply(bl$data, function(x) x), fill = TRUE, idcol = "companion"), file.path(RES, "block_level_data.csv"))

# ---------------------------------------------------------------------------
# 5. Event study around the major LTLF revision (2024 vintage, info date 2024-04-24 -> month 2024-05)
# ---------------------------------------------------------------------------
ev_mi <- ltv[major_ltlf == TRUE][1, avail_mi]; cat("Event month index:", ev_mi, "=", g[month_index == ev_mi, year_month], "\n")
g[, et := month_index - ev_mi]
g[, ev_bin := cut(et, breaks = c(-Inf, -7, -1, 3, 9, 15, Inf), labels = c("le_m7", "m6_m1", "p0_p3", "p4_p9", "p10_p15", "p16plus"), right = TRUE)]
g[, ev_bin := relevel(factor(ev_bin), ref = "le_m7")]
ES <- fit_nb(new_project_count ~ t_c + ev_bin, g); Ves <- NeweyWest(ES, lag = 6, prewhite = FALSE)
es_tab <- rbindlist(lapply(grep("ev_bin", names(coef(ES)), value = TRUE), function(t) data.table(bin = sub("ev_bin", "", t), coef = coef(ES)[t], irr = exp(coef(ES)[t]), se_model = sqrt(vcov(ES)[t, t]), se_hac = sqrt(Ves[t, t]))))
es_tab[, `:=`(ci_lo = coef - 1.96 * se_hac, ci_hi = coef + 1.96 * se_hac)]
wald <- function(m, V, terms) { b <- coef(m)[terms]; W <- as.numeric(t(b) %*% solve(V[terms, terms]) %*% b); c(wald = W, df = length(terms), p = pchisq(W, length(terms), lower.tail = FALSE)) }
es_tests <- rbind(data.table(test = "pre-trend (-6..-1) = 0", t(wald(ES, Ves, "ev_binm6_m1"))), data.table(test = "post 0..+9 = 0", t(wald(ES, Ves, c("ev_binp0_p3", "ev_binp4_p9")))), data.table(test = "all post = 0", t(wald(ES, Ves, c("ev_binp0_p3", "ev_binp4_p9", "ev_binp10_p15", "ev_binp16plus")))))
fwrite(es_tab, file.path(RES, "event_study_ltlf2024_coefficients.csv")); fwrite(es_tests, file.path(RES, "event_study_ltlf2024_tests.csv")); print(es_tab); print(es_tests)
cat("AIC event study:", AIC(ES), " vs G0:", AIC(G0), "\n")
# timing placebos: shift the event month by -6, +3 (posting date 2024-07-18 -> 2024-08), +6; pre-event pseudo-break -12
plc <- rbindlist(lapply(list(c(0, "actual (2024-05)"), c(-6, "-6 months"), c(3, "+3 months (xlsx posting)"), c(6, "+6 months"), c(-12, "-12 months pseudo")), function(x) {
  d <- copy(g); a <- ev_mi + as.integer(x[1]); d[, post := as.integer(month_index >= a)]; d[, post_t := pmax(0, month_index - a)]
  m <- fit_nb(new_project_count ~ t_c + post + post_t, d); V <- NeweyWest(m, lag = 6, prewhite = FALSE)
  data.table(placebo = x[2], anchor = d[month_index == a, year_month], level = coef(m)["post"], level_se_hac = sqrt(V["post", "post"]), slope = coef(m)["post_t"], slope_se_hac = sqrt(V["post_t", "post_t"]), joint_p = wald(m, V, c("post", "post_t"))["p"], AIC = AIC(m)) }))
fwrite(plc, file.path(RES, "placebo_event_timing.csv")); print(plc)
# lead placebos and posting-date sensitivity
LeadL <- fit_nb(new_project_count ~ t_c + ltlf_growth5_lead, g[!is.na(ltlf_growth5_lead)]); LeadC <- fit_nb(new_project_count ~ t_c + cdr_prm_h2_lead, g[!is.na(cdr_prm_h2_lead)])
Post  <- fit_nb(new_project_count ~ t_c + ltlf_growth5_posted, g[!is.na(ltlf_growth5_posted)])
lead_tab <- rbind(crow(LeadL, g[!is.na(ltlf_growth5_lead)], "ltlf_growth5_lead", "Lead placebo: next LTLF growth5", NULL, 0.10), crow(LeadC, g[!is.na(cdr_prm_h2_lead)], "cdr_prm_h2_lead", "Lead placebo: next CDR PRM h2"),
                  crow(Post, g[!is.na(ltlf_growth5_posted)], "ltlf_growth5_posted", "LTLF growth5, availability = xlsx posting date", NULL, 0.10))
fwrite(lead_tab, file.path(RES, "placebo_lead_and_posting.csv")); print(lead_tab[, .(model, n, coef = round(coef, 3), se_hac = round(se_hac, 3), p_hac = round(p_hac, 3), AIC = round(AIC, 1))])
# leave-one-vintage-out for LTLF growth5 (G2a)
lovo <- rbindlist(lapply(sort(unique(gl$vintage_ltlf)), function(v) { d <- gl[vintage_ltlf != v]; m <- fit_nb(new_project_count ~ t_c + ltlf_growth5, d); data.table(dropped_ltlf_vintage = v, n = nrow(d), coef_per10pp = 0.1 * coef(m)["ltlf_growth5"]) }))
lovo_c <- rbindlist(lapply(unique(gc$cdr_edition), function(v) { d <- gc[cdr_edition != v]; m <- fit_nb(new_project_count ~ t_c + cdr_prm_h2, d); data.table(dropped_cdr_edition = v, n = nrow(d), coef_per_pp = coef(m)["cdr_prm_h2"]) }))
fwrite(lovo, file.path(RES, "leave_one_ltlf_vintage_out.csv")); fwrite(lovo_c, file.path(RES, "leave_one_cdr_edition_out.csv")); print(lovo); print(lovo_c)

# ---------------------------------------------------------------------------
# 6. Pooled technology interaction (secondary): preferred variable x technology
# ---------------------------------------------------------------------------
pl <- p[!is.na(ltlf_growth5)]
PI <- fit_nb(new_project_count ~ technology + technology:t_c + technology:ltlf_growth5, pl)
Vpi <- vcovPL(PI, cluster = pl$technology, order.by = pl$month_index, kernel = "Bartlett", lag = 6, aggregate = TRUE)
pi_tab <- rbindlist(lapply(c("Solar", "Wind", "Battery", "Gas"), function(tt) { t <- paste0("technology", tt, ":ltlf_growth5"); data.table(technology = tt, coef_per10pp = 0.1 * coef(PI)[t], se_dk_per10pp = 0.1 * sqrt(Vpi[t, t]), irr_per10pp = exp(0.1 * coef(PI)[t])) }))
pc <- p[!is.na(cdr_prm_h2)]
PI2 <- fit_nb(new_project_count ~ technology + technology:t_c + technology:cdr_prm_h2, pc)
Vpi2 <- vcovPL(PI2, cluster = pc$technology, order.by = pc$month_index, kernel = "Bartlett", lag = 6, aggregate = TRUE)
pi_tab2 <- rbindlist(lapply(c("Solar", "Wind", "Battery", "Gas"), function(tt) { t <- paste0("technology", tt, ":cdr_prm_h2"); data.table(technology = tt, coef_per_pp = coef(PI2)[t], se_dk = sqrt(Vpi2[t, t]), irr_per_pp = exp(coef(PI2)[t])) }))
fwrite(pi_tab, file.path(RES, "pooled_interaction_ltlf_growth5.csv")); fwrite(pi_tab2, file.path(RES, "pooled_interaction_cdr_prm_h2.csv")); print(pi_tab); print(pi_tab2)
# technology placebo: same-slope pooled model vs technology-specific
PIc <- fit_nb(new_project_count ~ technology + technology:t_c + ltlf_growth5, pl); cat("Common-slope LTLF growth5 (per 10pp):", round(0.1 * coef(PIc)["ltlf_growth5"], 3), " LR het:", round(2 * (logLik(PI) - logLik(PIc)), 2), " p", round(pchisq(2 * (logLik(PI) - logLik(PIc)), 3, lower.tail = FALSE), 4), "\n")

# ---------------------------------------------------------------------------
# 7. MW model (PPML) and size decomposition
# ---------------------------------------------------------------------------
M0 <- fit_pp(new_mw ~ t_c, g); M2 <- fit_pp(new_mw ~ t_c + ltlf_growth5, gl); M4 <- fit_pp(new_mw ~ t_c + cdr_prm_h2, gc); M4P <- fit_pp(new_mw ~ t_c + ltlf_growth5 + cdr_prm_h2 + post_tef_law + tef_window + post_tef_window, gc)
Msz <- glm(avg_project_mw ~ t_c + ltlf_growth5, data = gl[new_project_count > 0], family = Gamma(link = "log"))
mw_tab <- rbind(crow(M2, gl, "ltlf_growth5", "PPML MW: LTLF growth5", "ltlf_block", 0.10), crow(M4, gc, "cdr_prm_h2", "PPML MW: CDR PRM h2", "cdr_block"),
                crow(M4P, gc, "ltlf_growth5", "PPML MW + policy: LTLF growth5", "ltlf_block", 0.10), crow(M4P, gc, "cdr_prm_h2", "PPML MW + policy: CDR PRM h2", "cdr_block"),
                crow(Msz, gl[new_project_count > 0], "ltlf_growth5", "Gamma avg project MW | entry: LTLF growth5", "ltlf_block", 0.10))
fwrite(mw_tab, file.path(RES, "gas_mw_ppml_coefficients.csv")); print(mw_tab[, .(model, n, coef = round(coef, 3), irr = round(irr, 3), se_hac = round(se_hac, 3), se_cr2 = round(se_block_cr2, 3), p_hac = round(p_hac, 3), p_cr2 = round(p_cr2, 3))])
sz <- g[, .(projects = sum(new_project_count), mw = sum(new_mw), mean_project_mw = mean(avg_project_mw, na.rm = TRUE), median_project_mw = median(median_project_mw, na.rm = TRUE), mw_per_project = sum(new_mw) / pmax(1, sum(new_project_count)), max_project_month_mw = max(max_project_mw, na.rm = TRUE)), by = half]
fwrite(sz, file.path(RES, "gas_size_decomposition_halfyear.csv")); print(sz)

# ---------------------------------------------------------------------------
# 8. Episode accounting and OOS
# ---------------------------------------------------------------------------
m2fit <- fread(file.path(ROOT, "results/model2_policy/fitted_monthly_all_models.csv"))[technology == "Gas", .(year_month, fit_M1, fit_M2pol)]
g[, fit_G0 := fitted(G0)]; g[, fit_GP := fitted(GP)]
gc[, `:=`(fit_G4 = fitted(G4), fit_G4P = fitted(G4P), fit_G2 = fitted(G2c_), fit_G4a = fitted(G4a_))]
g <- merge(g, gc[, .(year_month, fit_G4, fit_G4P, fit_G2, fit_G4a)], by = "year_month", all.x = TRUE); g <- merge(g, m2fit, by = "year_month", all.x = TRUE); setorder(g, month_index)
acct <- g[half %in% c("2024H1", "2024H2", "2025H1", "2025H2"), .(observed = sum(new_project_count), M1_trend_pooled = sum(fit_M1), M2_policy_pooled = sum(fit_M2pol), G0_gas_trend = sum(fit_G0), G_policy = sum(fit_GP),
  G2_ltlf = sum(fit_G2), G4a_cdr = sum(fit_G4a), G4_ltlf_cdr = sum(fit_G4), G4_policy = sum(fit_G4P)), by = half]
acct[, `:=`(resid_M1 = observed - M1_trend_pooled, resid_M2 = observed - M2_policy_pooled, resid_G0 = observed - G0_gas_trend, resid_G4 = observed - G4_ltlf_cdr, resid_G4P = observed - G4_policy, resid_G2 = observed - G2_ltlf)]
acct[, `:=`(pct_explained_G4_vs_M1 = 100 * (1 - abs(resid_G4) / abs(resid_M1)), pct_explained_G4_vs_G0 = 100 * (1 - abs(resid_G4) / abs(resid_G0)), pct_explained_G2_vs_G0 = 100 * (1 - abs(resid_G2) / abs(resid_G0)), pct_explained_G4P_vs_M1 = 100 * (1 - abs(resid_G4P) / abs(resid_M1)))]
fwrite(acct, file.path(RES, "episode_accounting_gas.csv")); print(acct[, lapply(.SD, function(x) if (is.numeric(x)) round(x, 1) else x)])
fwrite(g[, .(year_month, new_project_count, new_mw, fit_M1, fit_M2pol, fit_G0, fit_GP, fit_G2, fit_G4a, fit_G4, fit_G4P, ltlf_growth5, cdr_prm_h2, vintage_ltlf, cdr_edition)], file.path(RES, "gas_fitted_monthly.csv"))
oo <- rbind(oos(new_project_count ~ t_c, g, "G0 trend"), oos(new_project_count ~ t_c + post_tef_law + tef_window + post_tef_window, g, "G-policy", c("post_tef_law", "tef_window", "post_tef_window")),
            oos(new_project_count ~ t_c + ltlf_growth5, g[!is.na(ltlf_growth5)], "G2 LTLF growth5"), oos(new_project_count ~ t_c + cdr_prm_h2, g[!is.na(cdr_prm_h2)], "G4a CDR PRM h2"),
            oos(new_project_count ~ t_c + ltlf_growth5 + cdr_prm_h2, g[!is.na(cdr_prm_h2)], "G4 LTLF + CDR"))
fwrite(oo, file.path(RES, "oos_expanding_window_gas.csv")); print(oo[, .(model, test_year, MAE = round(MAE, 2), RMSE = round(RMSE, 2), dev = round(poisson_dev, 1))])
# diagnostics for G4
gc[, pr := residuals(G4, "pearson")]; gc[, cooks := cooks.distance(G4)]
ac <- acf(gc$pr, lag.max = 12, plot = FALSE)$acf[2:13, 1, 1]; pac <- pacf(gc$pr, lag.max = 12, plot = FALSE)$acf[1:12, 1, 1]
fwrite(data.table(lag = 1:12, acf = ac, pacf = pac), file.path(RES, "diag_G4_resid_acf_pacf.csv"))
fwrite(gc[order(-cooks)][1:10, .(year_month, new_project_count, fitted = round(fit_G4, 2), pearson = round(pr, 2), cooks = signif(cooks, 3))], file.path(RES, "diag_G4_influential.csv"))
cat("G4 Ljung-Box(12) p:", round(Box.test(gc$pr, lag = 12, type = "Ljung")$p.value, 3), " alpha:", round(1 / G4$theta, 3), "\n"); print(gc[order(-cooks)][1:6, .(year_month, new_project_count, fit_G4 = round(fit_G4, 2), pr = round(pr, 2), cooks = signif(cooks, 3))])

# ---------------------------------------------------------------------------
# 9. Plots
# ---------------------------------------------------------------------------
SURF <- "#fcfcfb"; thm <- theme_minimal(base_size = 11) + theme(plot.background = element_rect(fill = SURF, colour = NA), panel.grid.minor = element_blank(), legend.position = "top", legend.title = element_blank())
g[, date := as.Date(paste0(year_month, "-01"))]
s1 <- melt(g[, .(date, `LTLF expected 5-yr peak growth (%)` = 100 * ltlf_growth5, `CDR planning reserve margin, 2nd summer (pp)` = cdr_prm_h2, `Realized firm headroom (GW)` = firm_headroom_gw)], id.vars = "date")
g1 <- ggplot(s1, aes(date, value)) + geom_step(colour = "#1f5b8e", linewidth = 0.9) + facet_wrap(~variable, ncol = 1, scales = "free_y") + thm +
  labs(title = "Load-growth and reliability expectation series (publication-vintage step functions) vs realized headroom", x = NULL, y = NULL,
       subtitle = "LTLF: 7 vintages (2024 available from 2024-05, 2025 ERCOT-adjusted from 2025-05); CDR: 15 editions, available the month after publication; headroom = thermal nameplate - realized monthly peak")
ggsave(file.path(RES, "plots/P1_expectation_series.png"), g1, width = 10, height = 8, dpi = 150, bg = SURF)
g2 <- ggplot(g, aes(date)) + geom_col(aes(y = new_project_count), fill = "#52514e", alpha = 0.45, width = 25) +
  geom_line(aes(y = fit_G0, linetype = "G0 Gas trend"), colour = "#0b0b0b", linewidth = 0.7) + geom_line(aes(y = fit_M2pol, linetype = "M2 policy (pooled)"), colour = "#9a9891", linewidth = 0.7) +
  geom_line(aes(y = fit_G4, linetype = "G4 LTLF growth + CDR PRM"), colour = "#1f5b8e", linewidth = 1) + scale_linetype_manual(values = c("solid", "22", "11")) + thm +
  labs(title = "Gas monthly entries (bars) vs fitted: trend, policy, and load/reliability expectations", x = NULL, y = "Gas projects per month")
ggsave(file.path(RES, "plots/P2_gas_observed_vs_fitted.png"), g2, width = 10, height = 5.5, dpi = 150, bg = SURF)
es_plot <- rbind(data.table(bin = "le_m7", coef = 0, ci_lo = 0, ci_hi = 0), es_tab[, .(bin, coef, ci_lo, ci_hi)]); es_plot[, bin := factor(bin, levels = c("le_m7", "m6_m1", "p0_p3", "p4_p9", "p10_p15", "p16plus"), labels = c("<= -7 (ref)", "-6..-1", "0..+3", "+4..+9", "+10..+15", "+16 and later"))]
g3 <- ggplot(es_plot, aes(bin, coef)) + geom_hline(yintercept = 0, colour = "#52514e") + geom_vline(xintercept = 2.5, linetype = "22", colour = "#9a9891") + geom_errorbar(aes(ymin = ci_lo, ymax = ci_hi), width = 0.2, colour = "#0b0b0b") + geom_point(size = 3, colour = "#1f5b8e") + thm +
  labs(title = "Gas entry around the 2024 ERCOT load-forecast revision (+37% at 3 years ahead; public 2024-04-24, event month 2024-05)", subtitle = "NB2 with Gas trend; bars = 95% CI Newey-West (6 lags); reference = 7+ months before", x = "Months relative to event", y = "Coefficient (log expected Gas entries)")
ggsave(file.path(RES, "plots/P3_event_study_ltlf2024.png"), g3, width = 9, height = 5, dpi = 150, bg = SURF)
ap <- melt(acct[, .(half, `M1 trend (pooled)` = resid_M1, `M2 policy (pooled)` = resid_M2, `G0 Gas trend` = resid_G0, `G4 LTLF + CDR` = resid_G4, `G4 + policy` = resid_G4P)], id.vars = "half")
g4 <- ggplot(ap, aes(half, value, fill = variable)) + geom_hline(yintercept = 0, colour = "#52514e") + geom_col(position = position_dodge(width = 0.8), width = 0.7) + scale_fill_manual(values = c("#9a9891", "#52514e", "#b7d3f6", "#1f5b8e", "#0d366b")) + thm +
  labs(title = "Gas episode residuals (observed - fitted, half-year sums) by model", x = NULL, y = "Observed - fitted (projects)")
ggsave(file.path(RES, "plots/P4_gas_episode_residuals.png"), g4, width = 9, height = 5, dpi = 150, bg = SURF)
saveRDS(list(G0 = G0, GP = GP, G1a = G1a, G1b = G1b, G2a = G2a, G3a = G3a, G4a = G4a, G4 = G4, G4P = G4P, ES = ES, PI = PI, PI2 = PI2, M2 = M2, M4 = M4, M4P = M4P), file.path(RES, "model_objects.rds"))
cat("\nDone.\n")
