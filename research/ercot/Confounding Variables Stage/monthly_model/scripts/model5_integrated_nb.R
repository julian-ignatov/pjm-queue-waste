# model5_integrated_nb.R — MODEL 5: final integrated synthesis (admitted mechanisms only)
suppressMessages({library(data.table); library(MASS); library(sandwich); library(lmtest); library(clubSandwich); library(ggplot2)})
ROOT <- here::here("research/ercot/Confounding Variables Stage/monthly_model"); RES <- file.path(ROOT, "results/model5_integrated"); dir.create(file.path(RES, "plots"), showWarnings = FALSE, recursive = TRUE)
p <- fread(file.path(ROOT, "data/ercot_technology_month_panel.csv")); setorder(p, technology, month_index)
p[, technology := factor(technology, levels = c("Solar", "Wind", "Battery", "Gas"))]; p[, t_c := month_index - 42.5]
mi <- function(ym) { y <- as.integer(substr(ym, 1, 4)); m <- as.integer(substr(ym, 6, 7)); (y - 2019L) * 12L + m }
# admitted mechanism variables
rel <- fread(file.path(ROOT, "results/model3_reliability/reliability_series_monthly.csv"))[, .(month_index, ltlf_growth5, vintage_ltlf)]
p <- merge(p, rel, by = "month_index", all.x = TRUE); setorder(p, technology, month_index)
p[, storage_gw := installed_storage_mw / 1000]; p[, storage_l1 := shift(storage_gw, 1), by = technology]; p[is.na(storage_l1), storage_l1 := storage_gw]   # first month: own value
IRA <- mi("2022-08"); p[, `:=`(is_wind = as.integer(technology == "Wind"), is_gas = as.integer(technology == "Gas"), is_batt = as.integer(technology == "Battery"))]
p[, `:=`(wind_ira_level = as.integer(month_index >= IRA) * is_wind, wind_ira_slope = pmax(0, month_index - IRA) * is_wind,
         gas_ltlf = ltlf_growth5 * is_gas, batt_storage = storage_l1 * is_batt, batt_obbba = as.integer(month_index >= mi("2025-07")) * is_batt, lcap = log(capex_2030_real))]
p[, half := paste0(year, ifelse(month <= 6, "H1", "H2"))]; p[, techyear := paste(technology, year)]
S <- copy(p)

fit_nb <- function(f, d) glm.nb(f, data = d, control = glm.control(maxit = 500)); fit_pp <- function(f, d) glm(f, data = d, family = quasipoisson)
vc <- function(m, d) list(model = vcov(m), dk = vcovPL(m, cluster = d$technology, order.by = d$month_index, kernel = "Bartlett", lag = 6, aggregate = TRUE), cr2 = tryCatch(vcovCR(m, cluster = d$techyear, type = "CR2"), error = function(e) NULL))
crow <- function(m, d, term, label, scale = 1, note = "") { v <- vc(m, d); bb <- coef(m)[term] * scale; se <- function(V) if (is.null(V)) NA_real_ else sqrt(V[term, term]) * scale
  cr2 <- if (!is.null(v$cr2)) tryCatch(coef_test(m, vcov = v$cr2, test = "Satterthwaite")[term, ], error = function(e) NULL) else NULL
  data.table(model = label, term = term, scale_note = note, coef = bb, irr = exp(bb), pct_change = 100 * (exp(bb) - 1), se_model = se(v$model), se_dk = se(v$dk), se_techyear_cr2 = if (!is.null(cr2)) cr2$SE * scale else NA_real_, df_cr2 = if (!is.null(cr2)) cr2$df else NA_real_,
             ci_lo_dk = bb - 1.96 * se(v$dk), ci_hi_dk = bb + 1.96 * se(v$dk), p_dk = 2 * pnorm(-abs(bb / se(v$dk))), p_cr2 = if (!is.null(cr2)) cr2$p_Satt else NA_real_) }
fits <- function(m, d, label) { pr <- residuals(m, "pearson"); lb <- sapply(split(pr, d$technology), function(x) Box.test(x, lag = 12, type = "Ljung")$p.value)
  data.table(model = label, n = length(m$y), k = length(coef(m)), logLik = as.numeric(logLik(m)), AIC = AIC(m), BIC = BIC(m), alpha = 1 / m$theta, lb12_solar = lb["Solar"], lb12_wind = lb["Wind"], lb12_battery = lb["Battery"], lb12_gas = lb["Gas"]) }

# ---------------------------------------------------------------------------
# 1. Nested sequence
# ---------------------------------------------------------------------------
f0 <- new_project_count ~ technology + technology:t_c
f1 <- update(f0, . ~ . + wind_ira_level + wind_ira_slope)
f2 <- update(f1, . ~ . + gas_ltlf)
f3 <- update(f2, . ~ . + batt_storage)
f4 <- update(f3, . ~ . + batt_obbba)                       # M5-primary
f5 <- update(f4, . ~ . + lcap)                             # CAPEX robustness control (248-row sample)
M0 <- fit_nb(f0, S); M1 <- fit_nb(f1, S); M2 <- fit_nb(f2, S); M3 <- fit_nb(f3, S); M4 <- fit_nb(f4, S)
Sc <- S[!is.na(lcap)]; M4c <- fit_nb(f4, Sc); M5 <- fit_nb(f5, Sc)
nest <- rbind(fits(M0, S, "M5-0 trend baseline"), fits(M1, S, "M5-1 + Wind IRA (level+slope)"), fits(M2, S, "M5-2 + Gas x LTLF growth5"), fits(M3, S, "M5-3 + Battery x installed storage"), fits(M4, S, "M5-4 = M5-primary (+ Battery July-2025 step)"),
              fits(M4c, Sc, "M5-primary on CAPEX sample (248)"), fits(M5, Sc, "M5-5 + log real CAPEX (248)"))
nest[, LR_vs_previous := c(NA, 2 * diff(logLik[1:5]), NA, 2 * (logLik[7] - logLik[6]))]; nest[, LR_df := c(NA, 2, 1, 1, 1, NA, 1)]; nest[, LR_p := pchisq(LR_vs_previous, LR_df, lower.tail = FALSE)]
fwrite(nest, file.path(RES, "nested_model_comparison.csv")); print(nest[, .(model, n, k, logLik = round(logLik, 1), AIC = round(AIC, 1), BIC = round(BIC, 1), alpha = round(alpha, 3), LR = round(LR_vs_previous, 1), LR_p = signif(LR_p, 3), lb_batt = round(lb12_battery, 3), lb_gas = round(lb12_gas, 3))])
# single-mechanism models for OOS and fit contribution
Mw <- M1; Mg <- fit_nb(update(f0, . ~ . + gas_ltlf), S); Mb <- fit_nb(update(f0, . ~ . + batt_storage), S); Mo <- fit_nb(update(f0, . ~ . + batt_obbba), S)
single <- rbind(fits(Mw, S, "single: Wind IRA"), fits(Mg, S, "single: Gas LTLF"), fits(Mb, S, "single: Battery storage"), fits(Mo, S, "single: Battery OBBBA step"))
fwrite(single, file.path(RES, "single_mechanism_fit.csv")); print(single[, .(model, AIC = round(AIC, 1), BIC = round(BIC, 1))])

# ---------------------------------------------------------------------------
# 2. Coefficients: primary model, with each mechanism alone and jointly (survival table)
# ---------------------------------------------------------------------------
terms <- c("wind_ira_level", "wind_ira_slope", "gas_ltlf", "batt_storage", "batt_obbba")
notes <- c(wind_ira_level = "Wind level shift from 2022-08", wind_ira_slope = "Wind slope change per month after 2022-08", gas_ltlf = "Gas: per +10 pp expected 5-yr peak growth", batt_storage = "Battery: per +1 GW installed storage (t-1)", batt_obbba = "Battery level shift from 2025-07")
scl <- c(wind_ira_level = 1, wind_ira_slope = 1, gas_ltlf = 0.10, batt_storage = 1, batt_obbba = 1)
coefs <- rbind(rbindlist(lapply(terms, function(t) crow(M4, S, t, "M5-primary", scl[t], notes[t]))),
               crow(Mw, S, "wind_ira_level", "single Wind IRA", 1, notes["wind_ira_level"]), crow(Mw, S, "wind_ira_slope", "single Wind IRA", 1, notes["wind_ira_slope"]),
               crow(Mg, S, "gas_ltlf", "single Gas LTLF", 0.10, notes["gas_ltlf"]), crow(Mb, S, "batt_storage", "single Battery storage", 1, notes["batt_storage"]), crow(Mo, S, "batt_obbba", "single Battery OBBBA", 1, notes["batt_obbba"]),
               crow(M3, S, "batt_storage", "M5-3 (storage without OBBBA)", 1, notes["batt_storage"]),
               rbindlist(lapply(c(terms, "lcap"), function(t) crow(M5, Sc, t, "M5-5 with CAPEX", if (t == "lcap") 1 else scl[t], if (t == "lcap") "log real CAPEX elasticity" else notes[t]))),
               rbindlist(lapply(terms, function(t) crow(M4c, Sc, t, "M5-primary on CAPEX sample", scl[t], notes[t]))))
fwrite(coefs, file.path(RES, "coefficient_table.csv")); print(coefs[, .(model, term, coef = round(coef, 3), irr = round(irr, 3), se_dk = round(se_dk, 3), se_cr2 = round(se_techyear_cr2, 3), p_dk = round(p_dk, 3), p_cr2 = round(p_cr2, 3))])

# ---------------------------------------------------------------------------
# 3. Collinearity / identification audit
# ---------------------------------------------------------------------------
X <- S[, .(t_c, ira_regime = as.integer(month_index >= IRA), ltlf_growth5, storage_l1, obbba = as.integer(month_index >= mi("2025-07")))]
cm <- cor(X); fwrite(as.data.table(round(cm, 3), keep.rownames = "variable"), file.path(RES, "collinearity_common_series.csv")); print(round(cm, 2))
Xw <- S[technology == "Wind", .(t_c, wind_ira_level, wind_ira_slope)]; Xg <- S[technology == "Gas", .(t_c, gas_ltlf)]; Xb <- S[technology == "Battery", .(t_c, batt_storage, batt_obbba)]
within <- rbind(data.table(technology = "Wind", pair = "t_c ~ ira_level", r = cor(Xw$t_c, Xw$wind_ira_level)), data.table(technology = "Wind", pair = "t_c ~ ira_slope", r = cor(Xw$t_c, Xw$wind_ira_slope)), data.table(technology = "Wind", pair = "ira_level ~ ira_slope", r = cor(Xw$wind_ira_level, Xw$wind_ira_slope)),
                data.table(technology = "Gas", pair = "t_c ~ ltlf_growth5", r = cor(Xg$t_c, Xg$gas_ltlf)), data.table(technology = "Battery", pair = "t_c ~ storage", r = cor(Xb$t_c, Xb$batt_storage)), data.table(technology = "Battery", pair = "storage ~ obbba", r = cor(Xb$batt_storage, Xb$batt_obbba)), data.table(technology = "Battery", pair = "t_c ~ obbba", r = cor(Xb$t_c, Xb$batt_obbba)))
# VIF on the linear predictor design of M5-primary (weighted by NB working weights)
mm <- model.matrix(M4); w <- M4$weights; mmw <- sweep(mm[, -1], 1, sqrt(w), "*"); vif <- sapply(colnames(mmw), function(v) { r2 <- summary(lm(mmw[, v] ~ mmw[, colnames(mmw) != v]))$r.squared; 1 / (1 - r2) })
fwrite(within, file.path(RES, "collinearity_within_technology.csv")); fwrite(data.table(term = names(vif), vif = vif), file.path(RES, "vif_M5_primary.csv")); print(within); print(round(vif[terms], 1)); cat("condition number of weighted design:", round(kappa(mmw, exact = TRUE), 1), "\n")

# ---------------------------------------------------------------------------
# 4. Episode decomposition under successive models
# ---------------------------------------------------------------------------
S[, `:=`(fit_M0 = fitted(M0), fit_M1 = fitted(M1), fit_M2 = fitted(M2), fit_M3 = fitted(M3), fit_M4 = fitted(M4))]
epi <- list(c("Wind", "2023H1"), c("Battery", "2023H1"), c("Gas", "2024H2"), c("Gas", "2025H1"), c("Gas", "2025H2"), c("Battery", "2025H2"), c("Wind", "2022H1"), c("Battery", "2025H1"))
acct <- rbindlist(lapply(epi, function(e) S[technology == e[1] & half == e[2], .(technology = e[1], episode = e[2], observed = sum(new_project_count), trend = sum(fit_M0), plus_wind_policy = sum(fit_M1), plus_gas_loadgrowth = sum(fit_M2), plus_battery_saturation = sum(fit_M3), final_integrated = sum(fit_M4))]))
acct[, `:=`(resid_trend = observed - trend, resid_final = observed - final_integrated, pct_explained_final = 100 * (1 - abs(observed - final_integrated) / abs(observed - trend)), pct_explained_before_obbba = 100 * (1 - abs(observed - plus_battery_saturation) / abs(observed - trend)))]
fwrite(acct, file.path(RES, "episode_decomposition.csv")); print(acct[, lapply(.SD, function(x) if (is.numeric(x)) round(x, 1) else x)])
fwrite(S[, .(technology, year_month, month_index, new_project_count, new_mw, fit_M0, fit_M1, fit_M2, fit_M3, fit_M4, pearson_final = residuals(M4, "pearson"))], file.path(RES, "fitted_monthly_nested.csv"))

# ---------------------------------------------------------------------------
# 5. Out-of-sample (expanding window by year); step/event terms usable only if non-zero in training
# ---------------------------------------------------------------------------
oos <- function(f, label) rbindlist(lapply(2023:2025, function(yr) { tr <- S[year < yr]; te <- S[year == yr]; te2 <- copy(te)
  vars <- setdiff(all.vars(f)[-1], c("t_c", "technology")); for (v in vars) if (all(tr[[v]] == 0, na.rm = TRUE)) te2[, (v) := 0]
  m <- fit_nb(f, tr); pr <- predict(m, newdata = te2, type = "response"); dev <- 2 * sum(ifelse(te$new_project_count > 0, te$new_project_count * log(te$new_project_count / pr), 0) - (te$new_project_count - pr))
  rbind(data.table(model = label, test_year = yr, technology = "all", MAE = mean(abs(te$new_project_count - pr)), RMSE = sqrt(mean((te$new_project_count - pr)^2)), poisson_dev = dev),
        te[, .(model = label, test_year = yr, MAE = mean(abs(new_project_count - pr[.I])), RMSE = NA_real_, poisson_dev = NA_real_), by = technology][, .(model, test_year, technology = as.character(technology), MAE, RMSE, poisson_dev)]) }))
oo <- rbind(oos(f0, "trend"), oos(update(f0, . ~ . + wind_ira_level + wind_ira_slope), "single Wind IRA"), oos(update(f0, . ~ . + gas_ltlf), "single Gas LTLF"), oos(update(f0, . ~ . + batt_storage), "single Battery storage"), oos(f3, "integrated without OBBBA step"), oos(f4, "final integrated"))
fwrite(oo, file.path(RES, "oos_expanding_window.csv")); print(dcast(oo[technology == "all"], model ~ test_year, value.var = "MAE")); print(dcast(oo[technology != "all" & test_year == 2025], model ~ technology, value.var = "MAE"))

# ---------------------------------------------------------------------------
# 6. PPML MW confirmation and size decomposition
# ---------------------------------------------------------------------------
P4 <- fit_pp(update(f4, new_mw ~ .), S); P0 <- fit_pp(update(f0, new_mw ~ .), S)
mw <- rbindlist(lapply(terms, function(t) crow(P4, S, t, "PPML MW final spec", scl[t], notes[t])))
fwrite(mw, file.path(RES, "ppml_mw_confirmation.csv")); print(mw[, .(term, coef = round(coef, 3), irr = round(irr, 3), se_dk = round(se_dk, 3), p_dk = round(p_dk, 3))])
sz <- S[, .(projects = sum(new_project_count), mw = sum(new_mw), mw_per_project = sum(new_mw) / pmax(1, sum(new_project_count))), by = .(technology, half)]
fwrite(dcast(sz, half ~ technology, value.var = c("projects", "mw_per_project")), file.path(RES, "size_decomposition_halfyear.csv"))

# ---------------------------------------------------------------------------
# 7. Diagnostics for the final model
# ---------------------------------------------------------------------------
S[, pr := residuals(M4, "pearson")]; S[, cooks := cooks.distance(M4)]
acf_tab <- S[, {a <- acf(pr, lag.max = 12, plot = FALSE)$acf[, 1, 1]; pa <- pacf(pr, lag.max = 12, plot = FALSE)$acf[, 1, 1]; .(lag = 1:12, acf = a[2:13], pacf = pa[1:12])}, by = technology]
fwrite(acf_tab, file.path(RES, "diag_resid_acf_pacf.csv")); fwrite(S[order(-cooks)][1:15, .(technology, year_month, new_project_count, fitted = round(fit_M4, 2), pearson = round(pr, 2), cooks = signif(cooks, 3))], file.path(RES, "diag_influential.csv"))
ep <- S[, .(mean_pearson = mean(pr), obs = sum(new_project_count), fit = sum(fit_M4)), by = .(technology, half)]; fwrite(ep, file.path(RES, "diag_halfyear_residuals.csv")); print(ep[abs(mean_pearson) > 0.5])
cc <- cor(dcast(S, year_month ~ technology, value.var = "pr")[, -1]); fwrite(as.data.table(round(cc, 3), keep.rownames = "technology"), file.path(RES, "diag_resid_crosscorr.csv"))

# ---------------------------------------------------------------------------
# 8. Plots
# ---------------------------------------------------------------------------
PAL <- c(Battery = "#2a78d6", Solar = "#eb6834", Wind = "#1baf7a", Gas = "#52514e"); SURF <- "#fcfcfb"
thm <- theme_minimal(base_size = 11) + theme(plot.background = element_rect(fill = SURF, colour = NA), panel.grid.minor = element_blank(), legend.position = "top", legend.title = element_blank())
S[, date := as.Date(paste0(year_month, "-01"))]
g1 <- ggplot(S, aes(date)) + geom_col(aes(y = new_project_count, fill = technology), width = 25, alpha = 0.45) + geom_line(aes(y = fit_M0, linetype = "Trend baseline"), colour = "#0b0b0b", linewidth = 0.6) + geom_line(aes(y = fit_M4, linetype = "Final integrated model"), colour = "#1f5b8e", linewidth = 1) +
  facet_wrap(~technology, scales = "free_y", ncol = 1) + scale_fill_manual(values = PAL, guide = "none") + scale_linetype_manual(values = c("solid", "22")) + thm + labs(title = "Observed monthly entries (bars) vs trend baseline and final integrated model", x = NULL, y = "Projects per month")
ggsave(file.path(RES, "plots/P1_observed_vs_fitted_final.png"), g1, width = 10, height = 9, dpi = 150, bg = SURF)
g2 <- ggplot(S, aes(date, pr, colour = technology)) + geom_hline(yintercept = 0, colour = "#52514e") + geom_line(linewidth = 0.6) + geom_point(size = 1) + facet_wrap(~technology, ncol = 1) + scale_colour_manual(values = PAL, guide = "none") + thm + labs(title = "Pearson residuals, final integrated model", x = NULL, y = "Pearson residual")
ggsave(file.path(RES, "plots/P2_residuals_final.png"), g2, width = 10, height = 8, dpi = 150, bg = SURF)
ap <- melt(acct[, .(episode = paste(technology, episode), Trend = resid_trend, `+ Wind policy` = observed - plus_wind_policy, `+ Gas load growth` = observed - plus_gas_loadgrowth, `+ Battery saturation` = observed - plus_battery_saturation, `Final (+ July-2025 step)` = resid_final)], id.vars = "episode")
g3 <- ggplot(ap, aes(episode, value, fill = variable)) + geom_hline(yintercept = 0, colour = "#52514e") + geom_col(position = position_dodge(width = 0.85), width = 0.8) + scale_fill_manual(values = c("#9a9891", "#b7d3f6", "#6da7ec", "#256abf", "#0d366b")) + thm + theme(axis.text.x = element_text(angle = 25, hjust = 1)) +
  labs(title = "Episode residuals (observed - fitted, half-year sums) as mechanisms are added", x = NULL, y = "Observed - fitted (projects)")
ggsave(file.path(RES, "plots/P3_episode_decomposition.png"), g3, width = 10, height = 5.5, dpi = 150, bg = SURF)
cf <- coefs[model %in% c("M5-primary", "single Wind IRA", "single Gas LTLF", "single Battery storage", "single Battery OBBBA", "M5-5 with CAPEX") & term != "lcap"]
cf[, model := factor(model, levels = c("single Wind IRA", "single Gas LTLF", "single Battery storage", "single Battery OBBBA", "M5-primary", "M5-5 with CAPEX"))]
g4 <- ggplot(cf, aes(coef, term, colour = model)) + geom_vline(xintercept = 0, colour = "#52514e") + geom_errorbarh(aes(xmin = ci_lo_dk, xmax = ci_hi_dk), height = 0.2, position = position_dodge(width = 0.6)) + geom_point(position = position_dodge(width = 0.6), size = 2.5) +
  scale_colour_manual(values = c("#9a9891", "#9a9891", "#9a9891", "#9a9891", "#1f5b8e", "#eb6834")) + thm + labs(title = "Mechanism coefficients alone vs jointly (95% CI, Driscoll-Kraay)", subtitle = "gas_ltlf per +10 pp expected growth; batt_storage per +1 GW; IRA slope per month", x = "Coefficient (log expected entries)", y = NULL)
ggsave(file.path(RES, "plots/P4_coefficients_alone_vs_joint.png"), g4, width = 10, height = 5.5, dpi = 150, bg = SURF)
saveRDS(list(M0 = M0, M1 = M1, M2 = M2, M3 = M3, M4 = M4, M5 = M5, P4 = P4), file.path(RES, "model_objects.rds"))
cat("\nDone.\n")
