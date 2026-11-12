# model4_battery_market_nb.R — MODEL 4: ERCOT battery market saturation / revenue compression and Battery entry
suppressMessages({library(data.table); library(MASS); library(sandwich); library(lmtest); library(clubSandwich); library(ggplot2)})
ROOT <- here::here("research/ercot/Confounding Variables Stage/monthly_model")
RES  <- file.path(ROOT, "results/model4_battery_market"); SRC <- file.path(RES, "source_data"); dir.create(file.path(RES, "plots"), showWarnings = FALSE, recursive = TRUE)
p <- fread(file.path(ROOT, "data/ercot_technology_month_panel.csv")); setorder(p, technology, month_index)
p[, technology := factor(technology, levels = c("Solar", "Wind", "Battery", "Gas"))]; p[, t_c := month_index - 42.5]
mi <- function(ym) { y <- as.integer(substr(ym, 1, 4)); m <- as.integer(substr(ym, 6, 7)); (y - 2019L) * 12L + m }

# ---------------------------------------------------------------------------
# 1. Market series (constructed in source_data/, see README section of the report)
# ---------------------------------------------------------------------------
as_m <- fread(file.path(SRC, "ercot_dam_as_prices_monthly.csv")); setnames(as_m, "month", "year_month")
ar <- fread(file.path(SRC, "ercot_dam_arbitrage_monthly.csv"))[sp == "HB_NORTH"]; setnames(ar, "month", "year_month")
op <- fread(file.path(SRC, "battery_opportunity_index_monthly.csv")); setnames(op, "month", "year_month")
mk <- Reduce(function(a, b) merge(a, b, by = "year_month"), list(as_m[, .(year_month, regup_price, regdn_price, rrs_price, nspin_price, ecrs_price, best_any_as_price, as_capture_month_per_mw)],
                                                                 ar[, .(year_month, arb_spread_4h, arb_spread_maxmin, neg_hour_share, dam_mean)], op[, .(year_month, as_capture_month, arb_month, opportunity_month_per_mw, share_days_as_best)]))
p <- merge(p, mk, by = "year_month", all.x = TRUE); setorder(p, technology, month_index)
p[, `:=`(storage_gw = installed_storage_mw / 1000, log_storage = log(installed_storage_mw), log_as = log(best_any_as_price), log_regup = log(regup_price), log_rrs = log(rrs_price), log_nspin = log(nspin_price),
         log_arb = log(arb_spread_4h), log_opp = log(opportunity_month_per_mw))]
p[, `:=`(storage_d3 = storage_gw - shift(storage_gw, 3), storage_d6 = storage_gw - shift(storage_gw, 6), storage_yoy = storage_gw / shift(storage_gw, 12) - 1, storage_l1 = shift(storage_gw, 1),
         as_l1_3 = frollmean(shift(log_as, 1), 3), as_l4_6 = frollmean(shift(log_as, 4), 3), as_l7_12 = frollmean(shift(log_as, 7), 6),
         arb_l1_3 = frollmean(shift(log_arb, 1), 3), arb_l4_6 = frollmean(shift(log_arb, 4), 3), arb_l7_12 = frollmean(shift(log_arb, 7), 6),
         opp_l1_3 = frollmean(shift(log_opp, 1), 3), opp_l4_6 = frollmean(shift(log_opp, 4), 3), opp_l7_12 = frollmean(shift(log_opp, 7), 6),
         as_lead1_3 = frollmean(shift(log_as, -3), 3), storage_lead6 = shift(storage_gw, -6)), by = technology]
IRA <- mi("2022-08"); p[, post_ira := as.integer(month_index >= IRA)]; p[, post_ira_t := pmax(0, month_index - IRA)]; p[, post_obbba := as.integer(month_index >= mi("2025-07"))]; p[, post_itc := as.integer(month_index >= mi("2023-01"))]
p[, half := paste0(year, ifelse(month <= 6, "H1", "H2"))]
b <- p[technology == "Battery"]
fwrite(b[, .(year_month, month_index, new_project_count, new_mw, avg_project_mw, median_project_mw, storage_gw, storage_d3, storage_d6, storage_yoy, best_any_as_price, regup_price, rrs_price, ecrs_price, nspin_price, arb_spread_4h, neg_hour_share, opportunity_month_per_mw, share_days_as_best, as_l1_3, as_l4_6, as_l7_12, arb_l1_3, arb_l4_6, arb_l7_12)], file.path(RES, "battery_monthly_analysis_data.csv"))
# descriptive: half-year market conditions vs entries
hy <- b[, .(projects = sum(new_project_count), mw = sum(new_mw), storage_gw_end = last(storage_gw), best_as_price = mean(best_any_as_price), regup = mean(regup_price), rrs = mean(rrs_price), ecrs = mean(ecrs_price, na.rm = TRUE), arb_spread = mean(arb_spread_4h), opp_per_mw_month = mean(opportunity_month_per_mw), mean_project_mw = mean(avg_project_mw, na.rm = TRUE), median_project_mw = median(median_project_mw, na.rm = TRUE)), by = half]
fwrite(hy, file.path(RES, "battery_halfyear_market_and_entry.csv")); print(hy[, lapply(.SD, function(x) if (is.numeric(x)) round(x, 1) else x)])

# ---------------------------------------------------------------------------
# 2. Helpers
# ---------------------------------------------------------------------------
fit_nb <- function(f, d) glm.nb(f, data = d, control = glm.control(maxit = 500)); fit_pp <- function(f, d) glm(f, data = d, family = quasipoisson)
b[, half_f := factor(half)]
vc <- function(m, d) list(model = vcov(m), hac = NeweyWest(m, lag = 6, prewhite = FALSE, adjust = TRUE), cr2 = tryCatch(vcovCR(m, cluster = d$half_f, type = "CR2"), error = function(e) NULL))
crow <- function(m, d, term, label, scale = 1) { v <- vc(m, d); bb <- coef(m)[term] * scale; se <- function(V) if (is.null(V)) NA_real_ else sqrt(V[term, term]) * scale
  cr2 <- if (!is.null(v$cr2)) tryCatch(coef_test(m, vcov = v$cr2, test = "Satterthwaite")[term, ], error = function(e) NULL) else NULL
  data.table(model = label, term = term, n = nrow(d), coef = bb, irr = exp(bb), se_model = se(v$model), se_hac = se(v$hac), se_halfyear_cr2 = if (!is.null(cr2)) cr2$SE * scale else NA_real_, df_cr2 = if (!is.null(cr2)) cr2$df else NA_real_,
             p_hac = 2 * pnorm(-abs(bb / se(v$hac))), p_cr2 = if (!is.null(cr2)) cr2$p_Satt else NA_real_, ci_lo_hac = bb - 1.96 * se(v$hac), ci_hi_hac = bb + 1.96 * se(v$hac),
             AIC = if (inherits(m, "negbin")) AIC(m) else NA_real_, BIC = if (inherits(m, "negbin")) BIC(m) else NA_real_, alpha = if (inherits(m, "negbin")) 1 / m$theta else NA_real_) }
fits <- function(m, label) data.table(model = label, n = length(m$y), k = length(coef(m)), logLik = as.numeric(logLik(m)), AIC = AIC(m), BIC = BIC(m), alpha = 1 / m$theta, lb12_p = Box.test(residuals(m, "pearson"), lag = 12, type = "Ljung")$p.value)
oos <- function(f, d, label) rbindlist(lapply(2023:2025, function(yr) { tr <- d[year < yr]; te <- d[year == yr]
  vars <- setdiff(all.vars(f)[-1], "t_c"); te2 <- copy(te); for (v in vars) if (all(tr[[v]] == 0, na.rm = TRUE)) te2[, (v) := 0]
  m <- tryCatch(fit_nb(f, tr), error = function(e) NULL); if (is.null(m)) return(NULL); pr <- predict(m, newdata = te2, type = "response")
  data.table(model = label, test_year = yr, MAE = mean(abs(te$new_project_count - pr), na.rm = TRUE), RMSE = sqrt(mean((te$new_project_count - pr)^2, na.rm = TRUE))) }))

# ---------------------------------------------------------------------------
# 3. Battery-only models
# ---------------------------------------------------------------------------
bl <- b[!is.na(as_l7_12) & !is.na(storage_yoy)]      # common sample once lags exist: 2020-01 .. 2025-12 (72)
B0  <- fit_nb(new_project_count ~ t_c, bl)
BP  <- fit_nb(new_project_count ~ t_c + post_ira + post_ira_t + post_obbba, bl)                # Model 2 Battery structure (level+slope at IRA, July-2025 step)
B1a <- fit_nb(new_project_count ~ t_c + storage_l1, bl); B1b <- fit_nb(new_project_count ~ t_c + storage_yoy, bl); B1c <- fit_nb(new_project_count ~ t_c + storage_d6, bl); B1d <- fit_nb(new_project_count ~ t_c + log_storage, bl)
B2a <- fit_nb(new_project_count ~ t_c + as_l1_3, bl); B2b <- fit_nb(new_project_count ~ t_c + as_l1_3 + as_l4_6 + as_l7_12, bl); B2c <- fit_nb(new_project_count ~ t_c + log_as, bl)
B2r <- fit_nb(new_project_count ~ t_c + frollmean(shift(log_regup, 1), 3), bl); B2s <- fit_nb(new_project_count ~ t_c + frollmean(shift(log_rrs, 1), 3), bl)
B3a <- fit_nb(new_project_count ~ t_c + arb_l1_3, bl); B3b <- fit_nb(new_project_count ~ t_c + arb_l1_3 + arb_l4_6 + arb_l7_12, bl); B3o <- fit_nb(new_project_count ~ t_c + opp_l1_3, bl); B3o2 <- fit_nb(new_project_count ~ t_c + opp_l1_3 + opp_l4_6 + opp_l7_12, bl)
B4  <- fit_nb(new_project_count ~ t_c + storage_l1 + as_l1_3, bl); B4b <- fit_nb(new_project_count ~ t_c + storage_l1 + opp_l1_3, bl); B4c <- fit_nb(new_project_count ~ t_c + storage_l1 + as_l1_3 + arb_l1_3, bl)
B5  <- fit_nb(new_project_count ~ t_c + storage_l1 + as_l1_3 + post_ira + post_ira_t + post_obbba, bl); B5m <- fit_nb(new_project_count ~ t_c + storage_l1 + as_l1_3 + post_obbba, bl); B5p <- fit_nb(new_project_count ~ t_c + storage_l1 + post_obbba, bl)
cat("cor(storage_l1, as_l1_3):", round(cor(bl$storage_l1, bl$as_l1_3), 2), " cor(storage_l1, t_c):", round(cor(bl$storage_l1, bl$t_c), 2), " cor(as_l1_3, arb_l1_3):", round(cor(bl$as_l1_3, bl$arb_l1_3), 2), " cor(storage_l1, post_obbba):", round(cor(bl$storage_l1, bl$post_obbba), 2), "\n")
cmp <- rbind(fits(B0, "B0 trend"), fits(BP, "B-policy (IRA level+slope, OBBBA step)"), fits(B1a, "B1a storage GW (t-1)"), fits(B1b, "B1b storage YoY growth"), fits(B1c, "B1c storage 6-month change"), fits(B1d, "B1d log storage"),
             fits(B2a, "B2a log AS price t-1..-3"), fits(B2b, "B2b AS bins 1-3/4-6/7-12"), fits(B2c, "B2c log AS price (t)"), fits(B2r, "B2r log REGUP t-1..-3"), fits(B2s, "B2s log RRS t-1..-3"),
             fits(B3a, "B3a log arbitrage spread t-1..-3"), fits(B3b, "B3b arbitrage bins"), fits(B3o, "B3o log opportunity index t-1..-3"), fits(B3o2, "B3o2 opportunity bins"),
             fits(B4, "B4 storage + AS"), fits(B4b, "B4b storage + opportunity"), fits(B4c, "B4c storage + AS + arbitrage"), fits(B5, "B5 storage + AS + policy"), fits(B5m, "B5m storage + AS + OBBBA step only"), fits(B5p, "B5p storage + OBBBA step"))
cmp[, dAIC_vs_B0 := AIC - AIC[1]]; fwrite(cmp, file.path(RES, "battery_count_model_comparison.csv")); print(cmp[, .(model, n, k, logLik = round(logLik, 1), AIC = round(AIC, 1), BIC = round(BIC, 1), alpha = round(alpha, 3), dAIC = round(dAIC_vs_B0, 1), lb12_p = round(lb12_p, 3))])
rows <- rbind(crow(B1a, bl, "storage_l1", "B1a storage GW (t-1), per GW"), crow(B1b, bl, "storage_yoy", "B1b storage YoY growth, per +100%"), crow(B1c, bl, "storage_d6", "B1c 6-month storage change, per GW"), crow(B1d, bl, "log_storage", "B1d log storage (elasticity)"),
              crow(B2a, bl, "as_l1_3", "B2a log AS price t-1..-3 (elasticity)"), crow(B2b, bl, "as_l1_3", "B2b AS bin 1-3"), crow(B2b, bl, "as_l4_6", "B2b AS bin 4-6"), crow(B2b, bl, "as_l7_12", "B2b AS bin 7-12"), crow(B2c, bl, "log_as", "B2c log AS price (t)"),
              crow(B2r, bl, "frollmean(shift(log_regup, 1), 3)", "B2r log REGUP t-1..-3"), crow(B2s, bl, "frollmean(shift(log_rrs, 1), 3)", "B2s log RRS t-1..-3"),
              crow(B3a, bl, "arb_l1_3", "B3a log arbitrage spread t-1..-3"), crow(B3b, bl, "arb_l1_3", "B3b arb bin 1-3"), crow(B3b, bl, "arb_l4_6", "B3b arb bin 4-6"), crow(B3b, bl, "arb_l7_12", "B3b arb bin 7-12"),
              crow(B3o, bl, "opp_l1_3", "B3o log opportunity index t-1..-3"), crow(B3o2, bl, "opp_l1_3", "B3o2 opp bin 1-3"), crow(B3o2, bl, "opp_l4_6", "B3o2 opp bin 4-6"), crow(B3o2, bl, "opp_l7_12", "B3o2 opp bin 7-12"),
              crow(B4, bl, "storage_l1", "B4: storage GW"), crow(B4, bl, "as_l1_3", "B4: log AS t-1..-3"), crow(B4c, bl, "storage_l1", "B4c: storage GW"), crow(B4c, bl, "as_l1_3", "B4c: log AS"), crow(B4c, bl, "arb_l1_3", "B4c: log arb"),
              crow(B5, bl, "storage_l1", "B5: storage GW"), crow(B5, bl, "as_l1_3", "B5: log AS"), crow(B5, bl, "post_obbba", "B5: OBBBA step"), crow(B5, bl, "post_ira_t", "B5: IRA slope"),
              crow(B5m, bl, "storage_l1", "B5m: storage GW"), crow(B5m, bl, "as_l1_3", "B5m: log AS"), crow(B5m, bl, "post_obbba", "B5m: OBBBA step"), crow(B5p, bl, "storage_l1", "B5p: storage GW"), crow(B5p, bl, "post_obbba", "B5p: OBBBA step"),
              crow(BP, bl, "post_obbba", "B-policy: OBBBA step"), crow(BP, bl, "post_ira_t", "B-policy: IRA slope"))
fwrite(rows, file.path(RES, "battery_count_model_coefficients.csv")); print(rows[, .(model, coef = round(coef, 3), irr = round(irr, 3), se_hac = round(se_hac, 3), se_cr2 = round(se_halfyear_cr2, 3), p_hac = round(p_hac, 3), p_cr2 = round(p_cr2, 3))])

# ---------------------------------------------------------------------------
# 4. Structural break in the market series (defined from the series itself): supF for a mean shift in log AS price
# ---------------------------------------------------------------------------
s <- b[, .(month_index, year_month, log_as, log_arb, log_opp)]; cand <- s$month_index[13:(nrow(s) - 12)]
supf <- function(y) { f <- sapply(cand, function(k) { d <- data.table(y = y, post = as.integer(s$month_index >= k)); m0 <- lm(y ~ 1, d); m1 <- lm(y ~ post, d); (deviance(m0) - deviance(m1)) / (deviance(m1) / (nrow(d) - 2)) }); data.table(cand, F = f) }
fa <- supf(s$log_as); fo <- supf(s$log_opp); brk_as <- fa[which.max(F), cand]; brk_op <- fo[which.max(F), cand]
cat("AS price break (supF):", s[month_index == brk_as, year_month], " opportunity index break:", s[month_index == brk_op, year_month], "\n")
fwrite(rbind(fa[, series := "log_as"], fo[, series := "log_opp"]), file.path(RES, "market_series_supF.csv"))
pre_as <- s[month_index < brk_as, mean(exp(log_as))]; post_as <- s[month_index >= brk_as, mean(exp(log_as))]
cat("Mean best-AS price before/after break: $", round(pre_as, 2), "/", round(post_as, 2), " per MW-h\n")
# event-style bins for Battery entry around the AS break
b[, et := month_index - brk_as]; b[, ev_bin := cut(et, c(-Inf, -7, -1, 5, 11, 17, Inf), labels = c("le_m7", "m6_m1", "p0_p5", "p6_p11", "p12_p17", "p18plus"), right = TRUE)]; b[, ev_bin := relevel(factor(ev_bin), ref = "le_m7")]
ES <- fit_nb(new_project_count ~ t_c + ev_bin, b); Ves <- NeweyWest(ES, lag = 6, prewhite = FALSE)
es_tab <- rbindlist(lapply(grep("ev_bin", names(coef(ES)), value = TRUE), function(t) data.table(bin = sub("ev_bin", "", t), coef = coef(ES)[t], irr = exp(coef(ES)[t]), se_hac = sqrt(Ves[t, t])))); es_tab[, `:=`(ci_lo = coef - 1.96 * se_hac, ci_hi = coef + 1.96 * se_hac)]
fwrite(es_tab, file.path(RES, "event_study_as_break.csv")); print(es_tab)
plc <- rbindlist(lapply(c(-6, 0, 6, 12), function(sh) { d <- copy(b); a <- brk_as + sh; d[, post := as.integer(month_index >= a)]; d[, post_t := pmax(0, month_index - a)]
  m <- fit_nb(new_project_count ~ t_c + post + post_t, d); V <- NeweyWest(m, lag = 6, prewhite = FALSE)
  data.table(shift = sh, anchor = d[month_index == a, year_month], level = coef(m)["post"], level_se = sqrt(V["post", "post"]), slope = coef(m)["post_t"], slope_se = sqrt(V["post_t", "post_t"]), AIC = AIC(m)) }))
fwrite(plc, file.path(RES, "placebo_as_break_timing.csv")); print(plc)

# ---------------------------------------------------------------------------
# 5. Placebos: lead; technology
# ---------------------------------------------------------------------------
LeadA <- fit_nb(new_project_count ~ t_c + as_lead1_3, b[!is.na(as_lead1_3)]); LeadS <- fit_nb(new_project_count ~ t_c + storage_lead6, b[!is.na(storage_lead6)])
BaseA <- fit_nb(new_project_count ~ t_c + as_l1_3, b[!is.na(as_lead1_3) & !is.na(as_l1_3)]); JointA <- fit_nb(new_project_count ~ t_c + as_l1_3 + as_lead1_3, b[!is.na(as_lead1_3) & !is.na(as_l1_3)])
lead_tab <- rbind(crow(LeadA, b[!is.na(as_lead1_3)], "as_lead1_3", "Lead placebo: log AS price t+1..+3"), crow(BaseA, b[!is.na(as_lead1_3) & !is.na(as_l1_3)], "as_l1_3", "Base AS t-1..-3 on lead sample"),
                  crow(JointA, b[!is.na(as_lead1_3) & !is.na(as_l1_3)], "as_l1_3", "Joint: lag term"), crow(JointA, b[!is.na(as_lead1_3) & !is.na(as_l1_3)], "as_lead1_3", "Joint: lead term"), crow(LeadS, b[!is.na(storage_lead6)], "storage_lead6", "Lead placebo: storage GW t+6"))
fwrite(lead_tab, file.path(RES, "placebo_lead.csv")); print(lead_tab[, .(model, n, coef = round(coef, 3), se_hac = round(se_hac, 3), p_hac = round(p_hac, 3), AIC = round(AIC, 1))])
pt <- p[!is.na(as_l1_3) & !is.na(storage_l1)]
TP1 <- fit_nb(new_project_count ~ technology + technology:t_c + technology:as_l1_3, pt); TP2 <- fit_nb(new_project_count ~ technology + technology:t_c + technology:storage_l1, pt)
V1 <- vcovPL(TP1, cluster = pt$technology, order.by = pt$month_index, kernel = "Bartlett", lag = 6, aggregate = TRUE); V2 <- vcovPL(TP2, cluster = pt$technology, order.by = pt$month_index, kernel = "Bartlett", lag = 6, aggregate = TRUE)
tp <- rbindlist(lapply(c("Solar", "Wind", "Battery", "Gas"), function(tt) data.table(technology = tt, as_elasticity = coef(TP1)[paste0("technology", tt, ":as_l1_3")], as_se_dk = sqrt(V1[paste0("technology", tt, ":as_l1_3"), paste0("technology", tt, ":as_l1_3")]),
  storage_per_gw = coef(TP2)[paste0("technology", tt, ":storage_l1")], storage_se_dk = sqrt(V2[paste0("technology", tt, ":storage_l1"), paste0("technology", tt, ":storage_l1")]))))
fwrite(tp, file.path(RES, "placebo_technology.csv")); print(tp)

# ---------------------------------------------------------------------------
# 6. MW model (PPML) and size decomposition
# ---------------------------------------------------------------------------
M0 <- fit_pp(new_mw ~ t_c, bl); M4 <- fit_pp(new_mw ~ t_c + storage_l1 + as_l1_3, bl); M5 <- fit_pp(new_mw ~ t_c + storage_l1 + as_l1_3 + post_ira + post_ira_t + post_obbba, bl)
Msz <- glm(avg_project_mw ~ t_c + storage_l1 + as_l1_3, data = bl[new_project_count > 0], family = Gamma(link = "log"))
mw_tab <- rbind(crow(M4, bl, "storage_l1", "PPML MW: storage GW"), crow(M4, bl, "as_l1_3", "PPML MW: log AS t-1..-3"), crow(M5, bl, "storage_l1", "PPML MW + policy: storage"), crow(M5, bl, "as_l1_3", "PPML MW + policy: log AS"), crow(M5, bl, "post_obbba", "PPML MW + policy: OBBBA"),
                crow(Msz, bl[new_project_count > 0], "storage_l1", "Gamma avg MW | entry: storage"), crow(Msz, bl[new_project_count > 0], "as_l1_3", "Gamma avg MW | entry: log AS"))
fwrite(mw_tab, file.path(RES, "battery_mw_ppml_coefficients.csv")); print(mw_tab[, .(model, coef = round(coef, 3), irr = round(irr, 3), se_hac = round(se_hac, 3), p_hac = round(p_hac, 3))])
sz <- b[, .(projects = sum(new_project_count), mw = sum(new_mw), mw_per_project = sum(new_mw) / pmax(1, sum(new_project_count)), mean_project_mw = mean(avg_project_mw, na.rm = TRUE), median_project_mw = median(median_project_mw, na.rm = TRUE)), by = half]
fwrite(sz, file.path(RES, "battery_size_decomposition_halfyear.csv")); print(sz)

# ---------------------------------------------------------------------------
# 7. Episode accounting, OOS, diagnostics, stability
# ---------------------------------------------------------------------------
m2 <- fread(file.path(ROOT, "results/model2_policy/fitted_monthly_all_models.csv"))[technology == "Battery", .(year_month, fit_M1, fit_M2pol)]
bl[, `:=`(fit_B0 = fitted(B0), fit_BP = fitted(BP), fit_B1 = fitted(B1a), fit_B2 = fitted(B2a), fit_B3 = fitted(B3a), fit_B4 = fitted(B4), fit_B5 = fitted(B5), fit_B5m = fitted(B5m), fit_B5p = fitted(B5p))]
bl <- merge(bl, m2, by = "year_month", all.x = TRUE); setorder(bl, month_index)
acct <- bl[half %in% c("2022H2", "2023H1", "2023H2", "2024H1", "2024H2", "2025H1", "2025H2"), .(observed = sum(new_project_count), M1_pooled_trend = sum(fit_M1), M2_pooled_policy = sum(fit_M2pol), B0_trend = sum(fit_B0), B_policy = sum(fit_BP), B1_storage = sum(fit_B1), B2_as = sum(fit_B2), B3_arb = sum(fit_B3), B4_storage_as = sum(fit_B4), B5_market_policy = sum(fit_B5), B5m_market_obbba = sum(fit_B5m)), by = half]
for (v in c("B_policy", "B1_storage", "B2_as", "B4_storage_as", "B5_market_policy")) acct[, paste0("pct_explained_", v) := 100 * (1 - abs(observed - get(v)) / abs(observed - B0_trend))]
fwrite(acct, file.path(RES, "episode_accounting_battery.csv")); print(acct[, lapply(.SD, function(x) if (is.numeric(x)) round(x, 1) else x)])
fwrite(bl[, .(year_month, new_project_count, new_mw, fit_M1, fit_M2pol, fit_B0, fit_BP, fit_B1, fit_B2, fit_B4, fit_B5, storage_gw, best_any_as_price, arb_spread_4h)], file.path(RES, "battery_fitted_monthly.csv"))
oo <- rbind(oos(new_project_count ~ t_c, bl, "B0"), oos(new_project_count ~ t_c + post_ira + post_ira_t + post_obbba, bl, "B-policy"), oos(new_project_count ~ t_c + storage_l1, bl, "B1 storage"), oos(new_project_count ~ t_c + as_l1_3, bl, "B2 AS"), oos(new_project_count ~ t_c + arb_l1_3, bl, "B3 arb"), oos(new_project_count ~ t_c + storage_l1 + as_l1_3, bl, "B4 storage+AS"), oos(new_project_count ~ t_c + storage_l1 + as_l1_3 + post_ira + post_ira_t + post_obbba, bl, "B5 market+policy"))
fwrite(oo, file.path(RES, "oos_expanding_window_battery.csv")); print(dcast(oo, model ~ test_year, value.var = "MAE"))
bl[, pr := residuals(B4, "pearson")]; bl[, cooks := cooks.distance(B4)]
ac <- acf(bl$pr, lag.max = 12, plot = FALSE)$acf[2:13, 1, 1]; pac <- pacf(bl$pr, lag.max = 12, plot = FALSE)$acf[1:12, 1, 1]; fwrite(data.table(lag = 1:12, acf = ac, pacf = pac), file.path(RES, "diag_B4_resid_acf_pacf.csv"))
fwrite(bl[order(-cooks)][1:10, .(year_month, new_project_count, fitted = round(fit_B4, 2), pearson = round(pr, 2), cooks = signif(cooks, 3))], file.path(RES, "diag_B4_influential.csv"))
cat("B4 Ljung-Box(12) p:", round(Box.test(bl$pr, lag = 12, type = "Ljung")$p.value, 3), "\n")
loyo <- rbindlist(lapply(2020:2025, function(y) { d <- bl[year != y]; m <- fit_nb(new_project_count ~ t_c + storage_l1 + as_l1_3, d); data.table(dropped_year = y, storage_per_gw = coef(m)["storage_l1"], as_elasticity = coef(m)["as_l1_3"]) }))
fwrite(loyo, file.path(RES, "leave_one_year_out_B4.csv")); print(loyo)
# market-only fit of the 2025 decline: does B4 predict the H2 drop from H1 information? (in-sample fitted path)
print(bl[month_index >= mi("2025-01"), .(year_month, new_project_count, fit_B0 = round(fit_B0, 1), fit_BP = round(fit_BP, 1), fit_B4 = round(fit_B4, 1), fit_B5m = round(fit_B5m, 1), storage_gw = round(storage_gw, 1), as_price = round(best_any_as_price, 2), arb = round(arb_spread_4h, 1))])

# ---------------------------------------------------------------------------
# 8. Plots
# ---------------------------------------------------------------------------
SURF <- "#fcfcfb"; thm <- theme_minimal(base_size = 11) + theme(plot.background = element_rect(fill = SURF, colour = NA), panel.grid.minor = element_blank(), legend.position = "top", legend.title = element_blank())
b[, date := as.Date(paste0(year_month, "-01"))]
s1 <- melt(b[, .(date, `Installed storage (GW)` = storage_gw, `Best available AS clearing price ($/MW-h, monthly mean)` = best_any_as_price, `DA arbitrage spread, top-4 minus bottom-4 hours ($/MWh)` = arb_spread_4h, `Battery entries (projects)` = as.numeric(new_project_count))], id.vars = "date")
g1 <- ggplot(s1, aes(date, value)) + geom_line(colour = "#2a78d6", linewidth = 0.8) + facet_wrap(~variable, ncol = 1, scales = "free_y") + thm + labs(title = "ERCOT battery market conditions and Battery queue entries, 2019-2025", x = NULL, y = NULL)
ggsave(file.path(RES, "plots/P1_market_series.png"), g1, width = 10, height = 9, dpi = 150, bg = SURF)
bl[, date := as.Date(paste0(year_month, "-01"))]
g2 <- ggplot(bl, aes(date)) + geom_col(aes(y = new_project_count), fill = "#2a78d6", alpha = 0.4, width = 25) + geom_line(aes(y = fit_B0, linetype = "B0 trend"), colour = "#0b0b0b", linewidth = 0.7) + geom_line(aes(y = fit_BP, linetype = "B-policy"), colour = "#9a9891", linewidth = 0.8) +
  geom_line(aes(y = fit_B4, linetype = "B4 storage + AS price"), colour = "#1f5b8e", linewidth = 1) + scale_linetype_manual(values = c("solid", "22", "11")) + thm + labs(title = "Battery monthly entries (bars) vs fitted: trend, policy, and market (installed storage + AS price)", x = NULL, y = "Battery projects per month")
ggsave(file.path(RES, "plots/P2_battery_observed_vs_fitted.png"), g2, width = 10, height = 5.5, dpi = 150, bg = SURF)
ap <- melt(acct[, .(half, `B0 trend` = observed - B0_trend, `B-policy` = observed - B_policy, `B1 storage` = observed - B1_storage, `B2 AS price` = observed - B2_as, `B4 storage + AS` = observed - B4_storage_as, `B5 market + policy` = observed - B5_market_policy)], id.vars = "half")
g3 <- ggplot(ap, aes(half, value, fill = variable)) + geom_hline(yintercept = 0, colour = "#52514e") + geom_col(position = position_dodge(width = 0.8), width = 0.7) + scale_fill_manual(values = c("#9a9891", "#52514e", "#b7d3f6", "#6da7ec", "#1f5b8e", "#0d366b")) + thm + labs(title = "Battery episode residuals (observed - fitted, half-year sums) by model", x = NULL, y = "Observed - fitted (projects)")
ggsave(file.path(RES, "plots/P3_battery_episode_residuals.png"), g3, width = 10, height = 5.5, dpi = 150, bg = SURF)
saveRDS(list(B0 = B0, BP = BP, B1a = B1a, B2a = B2a, B3a = B3a, B4 = B4, B5 = B5, B5m = B5m, ES = ES, TP1 = TP1, TP2 = TP2, M4 = M4, M5 = M5), file.path(RES, "model_objects.rds"))
cat("\nDone.\n")
