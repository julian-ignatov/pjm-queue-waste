# model1_capex_nb.R — FIRST MODEL FAMILY: NB2(new_project_count) ~ log(capex_2030_real)
# Follows monthly_model/MODEL_SPECIFICATION.md section 15. Associational only.
suppressMessages({library(data.table); library(MASS); library(sandwich); library(lmtest); library(clubSandwich); library(ggplot2)})
ROOT <- here::here("research/ercot/Confounding Variables Stage/monthly_model")
RES  <- file.path(ROOT, "results/model1_capex"); dir.create(RES, showWarnings = FALSE, recursive = TRUE)
dir.create(file.path(RES, "plots"), showWarnings = FALSE)
p <- fread(file.path(ROOT, "data/ercot_technology_month_panel.csv")); setorder(p, technology, month_index)
p[, technology := factor(technology, levels = c("Solar", "Wind", "Battery", "Gas"))]
p[, quarter_of_year := factor((month - 1L) %/% 3L + 1L)]
p[, year_f := factor(year)]
p[, t_c := month_index - 42.5]                         # centred month index (2019-01 = 1 ... 2025-12 = 84)

# ---- availability-alignment variants (values of the step function at t-3 and t-6) and lead placebo ----
p[, lcap_base := log(capex_2030_real)]
p[, vint_base := atb_vintage_available]
p[, `:=`(lcap_d3 = shift(lcap_base, 3L), vint_d3 = shift(vint_base, 3L),
         lcap_d6 = shift(lcap_base, 6L), vint_d6 = shift(vint_base, 6L)), by = technology]
blk <- unique(p[!is.na(vint_base), .(technology, atb_vintage = vint_base, lcap_v = lcap_base)])
blk <- blk[!is.na(lcap_v)]
p <- merge(p, blk[, .(technology, vint_base = atb_vintage - 1L, lcap_lead = lcap_v)], by = c("technology", "vint_base"), all.x = TRUE)
setorder(p, technology, month_index)
p[, block_base := paste(technology, vint_base)]; p[, block_d3 := paste(technology, vint_d3)]; p[, block_d6 := paste(technology, vint_d6)]

# ---- samples ----
S_base <- p[!is.na(lcap_base)]
S_cmn  <- p[!is.na(lcap_base) & !is.na(lcap_d3) & !is.na(lcap_d6)]     # common sample for alignment comparison
S_lead <- p[!is.na(lcap_base) & !is.na(lcap_lead)]
samp_tab <- rbind(
  S_base[, .(sample = "base", n = .N, first = min(year_month), last = max(year_month), vintages = uniqueN(vint_base), blocks = uniqueN(block_base)), by = technology],
  S_cmn[,  .(sample = "common(base,d3,d6)", n = .N, first = min(year_month), last = max(year_month), vintages = uniqueN(vint_base), blocks = uniqueN(block_base)), by = technology],
  S_lead[, .(sample = "lead placebo", n = .N, first = min(year_month), last = max(year_month), vintages = uniqueN(vint_base), blocks = uniqueN(block_base)), by = technology])
# true CAPEX changes by technology = number of block-to-block changes in the value
chg <- blk[order(technology, atb_vintage)][, .(true_capex_changes = sum(diff(lcap_v) != 0), n_blocks = .N), by = technology]
fwrite(samp_tab, file.path(RES, "sample_by_technology.csv")); fwrite(chg, file.path(RES, "true_capex_changes.csv"))
cat("Panel rows:", nrow(p), " base sample:", nrow(S_base), " common:", nrow(S_cmn), " lead:", nrow(S_lead), "\n"); print(samp_tab); print(chg)

# ---- helpers ----
fit_nb <- function(f, d) glm.nb(f, data = d, control = glm.control(maxit = 200))
fit_po <- function(f, d) glm(f, data = d, family = poisson)
ses <- function(m, d, blockvar, lag = 6) {
  # returns list of vcovs: model-based, Driscoll-Kraay (Bartlett, lag), block cluster HC1, block cluster CR2
  out <- list(model = vcov(m))
  out$dk <- tryCatch(vcovPL(m, cluster = d$technology, order.by = d$month_index, kernel = "Bartlett", lag = lag, aggregate = TRUE), error = function(e) NULL)
  out$blk_hc1 <- tryCatch(vcovCL(m, cluster = d[[blockvar]], type = "HC1"), error = function(e) NULL)
  out$blk_cr2 <- tryCatch(vcovCR(m, cluster = d[[blockvar]], type = "CR2"), error = function(e) NULL)
  out
}
coef_row <- function(m, d, blockvar, term = "lcap_base", label, lag = 6) {
  v <- ses(m, d, blockvar, lag); b <- coef(m)[term]
  se_m <- sqrt(v$model[term, term]); se_dk <- if (!is.null(v$dk)) sqrt(v$dk[term, term]) else NA
  se_b1 <- if (!is.null(v$blk_hc1)) sqrt(v$blk_hc1[term, term]) else NA
  cr2 <- if (!is.null(v$blk_cr2)) tryCatch(coef_test(m, vcov = v$blk_cr2, test = "Satterthwaite")[term, ], error = function(e) NULL) else NULL
  se_cr2 <- if (!is.null(cr2)) cr2$SE else NA; p_cr2 <- if (!is.null(cr2)) cr2$p_Satt else NA; df_cr2 <- if (!is.null(cr2)) cr2$df else NA
  data.table(model = label, term = term, n = nrow(d), n_blocks = uniqueN(d[[blockvar]]), coef = b, irr = exp(b),
             se_model = se_m, se_dk = se_dk, se_block_hc1 = se_b1, se_block_cr2 = se_cr2, df_cr2 = df_cr2,
             ci_lo_dk = b - 1.96 * se_dk, ci_hi_dk = b + 1.96 * se_dk, ci_lo_cr2 = b - qt(.975, df_cr2) * se_cr2, ci_hi_cr2 = b + qt(.975, df_cr2) * se_cr2,
             p_model = 2 * pnorm(-abs(b / se_m)), p_dk = 2 * pnorm(-abs(b / se_dk)), p_cr2 = p_cr2,
             eff_1pct = 100 * (1.01^b - 1), eff_10pct = 100 * (1.10^b - 1),
             theta = m$theta, alpha = 1 / m$theta, logLik = as.numeric(logLik(m)), AIC = AIC(m), BIC = BIC(m), deviance = deviance(m), df_resid = df.residual(m))
}
fitstats <- function(m, label) data.table(model = label, n = length(m$y), k = length(coef(m)), theta = if (!is.null(m$theta)) m$theta else NA,
                                          logLik = as.numeric(logLik(m)), AIC = AIC(m), BIC = BIC(m), deviance = deviance(m), df_resid = df.residual(m),
                                          pearson_chi2_df = sum(residuals(m, "pearson")^2) / df.residual(m))

# ---------------------------------------------------------------------------
# 2. Null / benchmark models (identical base sample)
# ---------------------------------------------------------------------------
fM0A <- new_project_count ~ technology
fM0B <- new_project_count ~ technology + technology:t_c
fM0C <- new_project_count ~ technology + technology:t_c + quarter_of_year
M0A <- fit_nb(fM0A, S_base); M0B <- fit_nb(fM0B, S_base); M0C <- fit_nb(fM0C, S_base)
lr_BA <- anova(M0A, M0B); lr_CB <- anova(M0B, M0C)
bench <- rbind(fitstats(M0A, "M0A tech FE"), fitstats(M0B, "M0B + tech trends"), fitstats(M0C, "M0C + quarter"))
bench[, LR_vs_previous := c(NA, lr_BA$`LR stat.`[2], lr_CB$`LR stat.`[2])]; bench[, LR_p := c(NA, lr_BA$`Pr(Chi)`[2], lr_CB$`Pr(Chi)`[2])]
fwrite(bench, file.path(RES, "benchmark_models.csv")); print(bench)
keep_quarter <- (bench$LR_p[3] < 0.05) & (bench$BIC[3] < bench$BIC[2])
cat("Quarter seasonality retained (LR p<0.05 AND BIC improves):", keep_quarter, "\n")

# ---------------------------------------------------------------------------
# 3-4. Scheme A and Scheme B CAPEX models (base sample)
# ---------------------------------------------------------------------------
fA1 <- new_project_count ~ lcap_base + technology + technology:t_c
fA2 <- new_project_count ~ lcap_base + technology + technology:t_c + quarter_of_year
fB1 <- new_project_count ~ lcap_base + technology + year_f + technology:t_c
fB2 <- new_project_count ~ lcap_base + technology + year_f + technology:t_c + quarter_of_year
A1 <- fit_nb(fA1, S_base); A2 <- fit_nb(fA2, S_base); B1 <- fit_nb(fB1, S_base); B2 <- fit_nb(fB2, S_base)
M0B_yr <- fit_nb(new_project_count ~ technology + year_f + technology:t_c, S_base)      # Scheme-B null
M0C_yr <- fit_nb(new_project_count ~ technology + year_f + technology:t_c + quarter_of_year, S_base)
A1_po <- fit_po(fA1, S_base); B1_po <- fit_po(fB1, S_base)
rows <- rbind(coef_row(A1, S_base, "block_base", label = "A1 base (tech FE + tech trends)"),
              coef_row(A2, S_base, "block_base", label = "A2 base + quarter"),
              coef_row(B1, S_base, "block_base", label = "B1 base (+ year FE)"),
              coef_row(B2, S_base, "block_base", label = "B2 base + year FE + quarter"))
# LR: CAPEX vs nested null on identical sample
lr_tab <- data.table(comparison = c("A1 vs M0B", "A2 vs M0C", "B1 vs M0B+yearFE", "B2 vs M0C+yearFE"),
                     LR = c(anova(M0B, A1)$`LR stat.`[2], anova(M0C, A2)$`LR stat.`[2], anova(M0B_yr, B1)$`LR stat.`[2], anova(M0C_yr, B2)$`LR stat.`[2]),
                     p = c(anova(M0B, A1)$`Pr(Chi)`[2], anova(M0C, A2)$`Pr(Chi)`[2], anova(M0B_yr, B1)$`Pr(Chi)`[2], anova(M0C_yr, B2)$`Pr(Chi)`[2]),
                     dAIC = c(AIC(A1) - AIC(M0B), AIC(A2) - AIC(M0C), AIC(B1) - AIC(M0B_yr), AIC(B2) - AIC(M0C_yr)),
                     dBIC = c(BIC(A1) - BIC(M0B), BIC(A2) - BIC(M0C), BIC(B1) - BIC(M0B_yr), BIC(B2) - BIC(M0C_yr)))
fwrite(lr_tab, file.path(RES, "capex_vs_null_LR.csv")); print(lr_tab)
# Poisson vs NB (boundary LR: p = 0.5 * P(chi2_1 > stat))
po_tab <- data.table(model = c("A1", "B1"), logLik_poisson = c(as.numeric(logLik(A1_po)), as.numeric(logLik(B1_po))), logLik_nb = c(as.numeric(logLik(A1)), as.numeric(logLik(B1))),
                     theta = c(A1$theta, B1$theta), alpha = 1 / c(A1$theta, B1$theta))
po_tab[, LR_stat := 2 * (logLik_nb - logLik_poisson)][, p_boundary := 0.5 * pchisq(LR_stat, 1, lower.tail = FALSE)]
po_tab[, pearson_chi2_df_poisson := c(sum(residuals(A1_po, "pearson")^2) / df.residual(A1_po), sum(residuals(B1_po, "pearson")^2) / df.residual(B1_po))]
po_tab[, pearson_chi2_df_nb := c(sum(residuals(A1, "pearson")^2) / df.residual(A1), sum(residuals(B1, "pearson")^2) / df.residual(B1))]
po_tab[, AIC_poisson := c(AIC(A1_po), AIC(B1_po))][, AIC_nb := c(AIC(A1), AIC(B1))]
fwrite(po_tab, file.path(RES, "poisson_vs_nb.csv")); print(po_tab)

# ---------------------------------------------------------------------------
# 5. Availability-alignment variants on the common sample (+ base re-estimated on the same sample)
# ---------------------------------------------------------------------------
var_rows <- list()
for (sch in c("A", "B")) for (v in c("base", "d3", "d6")) {
  term <- paste0("lcap_", v); bl <- paste0("block_", v)
  f <- if (sch == "A") as.formula(paste("new_project_count ~", term, "+ technology + technology:t_c")) else as.formula(paste("new_project_count ~", term, "+ technology + year_f + technology:t_c"))
  m <- fit_nb(f, S_cmn)
  var_rows[[paste(sch, v)]] <- coef_row(m, S_cmn, bl, term = term, label = sprintf("%s-%s (common sample)", sch, v))
}
var_tab <- rbindlist(var_rows); fwrite(var_tab, file.path(RES, "alignment_variants.csv")); print(var_tab[, .(model, n, n_blocks, coef, irr, se_dk, se_block_cr2, AIC, BIC)])

# ---------------------------------------------------------------------------
# 6. Lead placebo (next vintage's CAPEX): lead-only and joint (base + lead), Schemes A and B
# ---------------------------------------------------------------------------
Lead_A <- fit_nb(new_project_count ~ lcap_lead + technology + technology:t_c, S_lead)
Lead_B <- fit_nb(new_project_count ~ lcap_lead + technology + year_f + technology:t_c, S_lead)
Base_onLead_A <- fit_nb(new_project_count ~ lcap_base + technology + technology:t_c, S_lead)
Base_onLead_B <- fit_nb(new_project_count ~ lcap_base + technology + year_f + technology:t_c, S_lead)
Joint_A <- fit_nb(new_project_count ~ lcap_base + lcap_lead + technology + technology:t_c, S_lead)
Joint_B <- fit_nb(new_project_count ~ lcap_base + lcap_lead + technology + year_f + technology:t_c, S_lead)
lead_rows <- rbind(coef_row(Lead_A, S_lead, "block_base", term = "lcap_lead", label = "Lead placebo A (lead only)"),
                   coef_row(Lead_B, S_lead, "block_base", term = "lcap_lead", label = "Lead placebo B (lead only)"),
                   coef_row(Base_onLead_A, S_lead, "block_base", label = "A base on lead sample"),
                   coef_row(Base_onLead_B, S_lead, "block_base", label = "B base on lead sample"),
                   coef_row(Joint_A, S_lead, "block_base", term = "lcap_base", label = "Joint A: base term"),
                   coef_row(Joint_A, S_lead, "block_base", term = "lcap_lead", label = "Joint A: lead term"),
                   coef_row(Joint_B, S_lead, "block_base", term = "lcap_base", label = "Joint B: base term"),
                   coef_row(Joint_B, S_lead, "block_base", term = "lcap_lead", label = "Joint B: lead term"))
fwrite(lead_rows, file.path(RES, "lead_placebo.csv")); print(lead_rows[, .(model, n, coef, irr, se_dk, se_block_cr2, p_cr2, AIC)])

# ---------------------------------------------------------------------------
# 7b. Block-level companion regressions (one observation per technology x vintage block)
# ---------------------------------------------------------------------------
bl <- S_base[, .(months = .N, total = sum(new_project_count), mean_count = mean(new_project_count), lcap = lcap_base[1], vintage = vint_base[1],
                 mid_t = mean(t_c)), by = .(technology, block_base)]
bl[, log_mean := log(mean_count)]
blA <- lm(log_mean ~ lcap + technology + technology:mid_t, bl)
blB <- lm(log_mean ~ lcap + technology + factor(vintage) + technology:mid_t, bl)
blA_nb <- glm.nb(total ~ lcap + technology + technology:mid_t + offset(log(months)), bl)
blB_nb <- glm.nb(total ~ lcap + technology + factor(vintage) + technology:mid_t + offset(log(months)), bl)
blk_tab <- data.table(model = c("Block OLS A (log mean count)", "Block OLS B (+ vintage FE)", "Block NB A (total, offset)", "Block NB B (+ vintage FE)"),
                      n_blocks = nrow(bl), coef = c(coef(blA)["lcap"], coef(blB)["lcap"], coef(blA_nb)["lcap"], coef(blB_nb)["lcap"]),
                      se = c(sqrt(vcov(blA)["lcap", "lcap"]), sqrt(vcov(blB)["lcap", "lcap"]), sqrt(vcov(blA_nb)["lcap", "lcap"]), sqrt(vcov(blB_nb)["lcap", "lcap"])),
                      se_hc3 = c(sqrt(vcovHC(blA, "HC3")["lcap", "lcap"]), sqrt(vcovHC(blB, "HC3")["lcap", "lcap"]), NA, NA),
                      df_resid = c(df.residual(blA), df.residual(blB), df.residual(blA_nb), df.residual(blB_nb)))
blk_tab[, `:=`(irr = exp(coef), ci_lo = coef - 1.96 * se, ci_hi = coef + 1.96 * se, p = 2 * pnorm(-abs(coef / se)))]
fwrite(blk_tab, file.path(RES, "block_level_companion.csv")); fwrite(bl, file.path(RES, "block_level_data.csv")); print(blk_tab)

# ---------------------------------------------------------------------------
# 10. Technology heterogeneity (exploratory): log CAPEX x technology
# ---------------------------------------------------------------------------
HA <- fit_nb(new_project_count ~ lcap_base:technology + technology + technology:t_c, S_base)
HB <- fit_nb(new_project_count ~ lcap_base:technology + technology + year_f + technology:t_c, S_base)
het <- function(m, lab) {
  v <- ses(m, S_base, "block_base"); tm <- grep("lcap_base:technology", names(coef(m)), value = TRUE)
  cr2 <- tryCatch(coef_test(m, vcov = v$blk_cr2, test = "Satterthwaite"), error = function(e) NULL)
  rbindlist(lapply(tm, function(t) data.table(model = lab, technology = sub("lcap_base:technology", "", t), coef = coef(m)[t], irr = exp(coef(m)[t]),
    se_model = sqrt(v$model[t, t]), se_dk = if (!is.null(v$dk)) sqrt(v$dk[t, t]) else NA, se_cr2 = if (!is.null(cr2)) cr2[t, "SE"] else NA_real_,
    df_cr2 = if (!is.null(cr2)) cr2[t, "df_Satt"] else NA_real_)))
}
het_tab <- rbind(het(HA, "Heterogeneous A"), het(HB, "Heterogeneous B"))
het_tab[, `:=`(ci_lo_dk = coef - 1.96 * se_dk, ci_hi_dk = coef + 1.96 * se_dk, ci_lo_cr2 = coef - qt(.975, df_cr2) * se_cr2, ci_hi_cr2 = coef + qt(.975, df_cr2) * se_cr2, eff_10pct = 100 * (1.1^coef - 1))]
het_lr <- data.table(comparison = c("HA vs A1 (common slope)", "HB vs B1"), LR = c(anova(A1, HA)$`LR stat.`[2], anova(B1, HB)$`LR stat.`[2]),
                     p = c(anova(A1, HA)$`Pr(Chi)`[2], anova(B1, HB)$`Pr(Chi)`[2]), dAIC = c(AIC(HA) - AIC(A1), AIC(HB) - AIC(B1)), dBIC = c(BIC(HA) - BIC(A1), BIC(HB) - BIC(B1)))
fwrite(het_tab, file.path(RES, "heterogeneity_exploratory.csv")); fwrite(het_lr, file.path(RES, "heterogeneity_LR.csv")); print(het_tab); print(het_lr)

# ---------------------------------------------------------------------------
# 8-9. Diagnostics for preferred models (A1 and B1)
# ---------------------------------------------------------------------------
diag_one <- function(m, d, lab) {
  d <- copy(d); d[, `:=`(fitted = fitted(m), resid_pearson = residuals(m, "pearson"), resid_dev = residuals(m, "deviance"))]
  d[, cooks := cooks.distance(m)]
  acf_tab <- d[, {a <- acf(resid_pearson, lag.max = 12, plot = FALSE)$acf[, 1, 1]; pa <- pacf(resid_pearson, lag.max = 12, plot = FALSE)$acf[, 1, 1]
                  .(lag = 1:12, acf = a[2:13], pacf = pa[1:12])}, by = technology]
  lb <- d[, .(ljung_box_12_p = Box.test(resid_pearson, lag = 12, type = "Ljung")$p.value, ljung_box_6_p = Box.test(resid_pearson, lag = 6, type = "Ljung")$p.value,
              resid_sd = sd(resid_pearson), mean_resid = mean(resid_pearson)), by = technology]
  seas <- d[, .(mean_pearson_resid = mean(resid_pearson)), by = .(technology, quarter_of_year)]
  # cross-technology residual correlation within month
  wr <- dcast(d, year_month ~ technology, value.var = "resid_pearson"); cc <- cor(wr[, -1], use = "pairwise")
  # episodes: mean Pearson residual by technology-half-year
  d[, half := paste0(year, ifelse(month <= 6, "H1", "H2"))]
  ep <- d[, .(mean_pearson = mean(resid_pearson), sum_obs = sum(new_project_count), sum_fit = sum(fitted)), by = .(technology, half)]
  infl <- d[order(-cooks)][1:15, .(technology, year_month, new_project_count, fitted = round(fitted, 2), resid_pearson = round(resid_pearson, 2), cooks = signif(cooks, 3))]
  fwrite(acf_tab, file.path(RES, paste0("diag_", lab, "_resid_acf_pacf.csv"))); fwrite(lb, file.path(RES, paste0("diag_", lab, "_ljungbox.csv")))
  fwrite(seas, file.path(RES, paste0("diag_", lab, "_resid_by_quarter.csv"))); fwrite(as.data.table(cc, keep.rownames = "technology"), file.path(RES, paste0("diag_", lab, "_resid_crosscorr.csv")))
  fwrite(ep, file.path(RES, paste0("diag_", lab, "_episodes_halfyear.csv"))); fwrite(infl, file.path(RES, paste0("diag_", lab, "_influential.csv")))
  fwrite(d[, .(technology, year_month, month_index, new_project_count, fitted, resid_pearson, resid_dev, cooks, lcap_base, vint_base)], file.path(RES, paste0("fitted_", lab, ".csv")))
  list(d = d, lb = lb, ep = ep, infl = infl, cc = cc)
}
DA <- diag_one(A1, S_base, "A1"); DB <- diag_one(B1, S_base, "B1")
print(DA$lb); print(DB$lb); print(DA$ep[abs(mean_pearson) > 0.5]); print(DA$infl)
# leave-one-vintage-out for A1 and B1
lovo <- rbindlist(lapply(sort(unique(S_base$vint_base)), function(v) {
  dd <- S_base[vint_base != v]; ma <- fit_nb(fA1, dd); mb <- fit_nb(fB1, dd)
  data.table(dropped_vintage = v, n = nrow(dd), coef_A1 = coef(ma)["lcap_base"], coef_B1 = coef(mb)["lcap_base"]) }))
fwrite(lovo, file.path(RES, "leave_one_vintage_out.csv")); print(lovo)
# influential-month sensitivity: drop 2021-02, 2024-Q3, 2025-Q3, 2025-Q4 (one at a time)
sens <- rbindlist(lapply(list(c("2021-02"), c("2024-07", "2024-08", "2024-09"), c("2025-07", "2025-08", "2025-09"), c("2025-10", "2025-11", "2025-12")), function(ms) {
  dd <- S_base[!year_month %in% ms]; data.table(dropped = paste(ms, collapse = ","), coef_A1 = coef(fit_nb(fA1, dd))["lcap_base"], coef_B1 = coef(fit_nb(fB1, dd))["lcap_base"]) }))
fwrite(sens, file.path(RES, "influential_month_sensitivity.csv")); print(sens)

# ---------------------------------------------------------------------------
# 11. Effect sizes and predicted counts at representative CAPEX levels (A1 and B1)
# ---------------------------------------------------------------------------
eff <- rbindlist(lapply(list(list(A1, "A1"), list(B1, "B1")), function(x) {
  m <- x[[1]]; b <- coef(m)["lcap_base"]
  S_base[, .(mean_count = mean(new_project_count), capex_min = exp(min(lcap_base)), capex_med = exp(median(lcap_base)), capex_max = exp(max(lcap_base))), by = technology][
    , .(model = x[[2]], technology, mean_count = round(mean_count, 2), capex_min = round(capex_min), capex_med = round(capex_med), capex_max = round(capex_max),
        pred_at_min_rel_med = round(mean_count * (capex_min / capex_med)^b, 2), pred_at_med = round(mean_count, 2), pred_at_max_rel_med = round(mean_count * (capex_max / capex_med)^b, 2),
        change_min_to_max_pct = round(100 * ((capex_max / capex_min)^b - 1), 1), eff_10pct_counts = round(mean_count * (1.1^b - 1), 3))]
}))
fwrite(eff, file.path(RES, "effect_sizes_by_technology.csv")); print(eff)

# ---------------------------------------------------------------------------
# 12. Model comparison table
# ---------------------------------------------------------------------------
cmp <- rbind(
  data.table(model = "M0B (null, tech FE + trends)", sample = "base", n = nrow(S_base), n_blocks = uniqueN(S_base$block_base), coef = NA, irr = NA, se_dk = NA, se_block_cr2 = NA, ci_lo_dk = NA, ci_hi_dk = NA, p_dk = NA, p_cr2 = NA, AIC = AIC(M0B), BIC = BIC(M0B), alpha = 1 / M0B$theta),
  data.table(model = "M0B + year FE (null)", sample = "base", n = nrow(S_base), n_blocks = uniqueN(S_base$block_base), coef = NA, irr = NA, se_dk = NA, se_block_cr2 = NA, ci_lo_dk = NA, ci_hi_dk = NA, p_dk = NA, p_cr2 = NA, AIC = AIC(M0B_yr), BIC = BIC(M0B_yr), alpha = 1 / M0B_yr$theta),
  rows[, .(model, sample = "base", n, n_blocks, coef, irr, se_dk, se_block_cr2, ci_lo_dk, ci_hi_dk, p_dk, p_cr2, AIC, BIC, alpha)],
  var_tab[, .(model, sample = "common", n, n_blocks, coef, irr, se_dk, se_block_cr2, ci_lo_dk, ci_hi_dk, p_dk, p_cr2, AIC, BIC, alpha)],
  lead_rows[model %in% c("Lead placebo A (lead only)", "Lead placebo B (lead only)", "A base on lead sample", "B base on lead sample"), .(model, sample = "lead", n, n_blocks, coef, irr, se_dk, se_block_cr2, ci_lo_dk, ci_hi_dk, p_dk, p_cr2, AIC, BIC, alpha)])
cmp[, eff_10pct := 100 * (1.1^coef - 1)]
fwrite(cmp, file.path(RES, "model_comparison.csv")); print(cmp[, .(model, n, n_blocks, coef = round(coef, 3), irr = round(irr, 3), se_dk = round(se_dk, 3), se_cr2 = round(se_block_cr2, 3), AIC = round(AIC, 1), BIC = round(BIC, 1), alpha = round(alpha, 3))])
# full coefficient tables for A1 and B1
ct <- function(m, lab) { v <- ses(m, S_base, "block_base"); data.table(model = lab, term = names(coef(m)), coef = coef(m), se_model = sqrt(diag(v$model)), se_dk = sqrt(diag(v$dk)), se_block_hc1 = sqrt(diag(v$blk_hc1))) }
fwrite(rbind(ct(A1, "A1"), ct(A2, "A2"), ct(B1, "B1"), ct(B2, "B2")), file.path(RES, "coefficient_tables.csv"))

# ---------------------------------------------------------------------------
# 13. Plots
# ---------------------------------------------------------------------------
PAL <- c(Battery = "#2a78d6", Solar = "#eb6834", Wind = "#1baf7a", Gas = "#52514e"); SURF <- "#fcfcfb"
thm <- theme_minimal(base_size = 11) + theme(plot.background = element_rect(fill = SURF, colour = NA), panel.grid.minor = element_blank(), legend.position = "top", legend.title = element_blank())
dA <- DA$d; dA[, date := as.Date(paste0(year_month, "-01"))]
g1 <- ggplot(dA, aes(date)) + geom_col(aes(y = new_project_count, fill = technology), width = 25, alpha = 0.55) +
  geom_line(aes(y = fitted, colour = technology), linewidth = 0.9) + facet_wrap(~technology, scales = "free_y", ncol = 1) +
  scale_fill_manual(values = PAL, guide = "none") + scale_colour_manual(values = PAL, guide = "none") + thm +
  labs(title = "Observed (bars) vs fitted (line) monthly project entries — model A1",
       subtitle = "Estimation sample: rows with a comparable real 2030 CAPEX (Solar/Wind from 2021-08; Battery excludes the 2023 vintage block)", x = NULL, y = "Projects per month")
ggsave(file.path(RES, "plots/P1_observed_vs_fitted_A1.png"), g1, width = 10, height = 9, dpi = 150, bg = SURF)
cf <- rbind(rows[model %in% c("A1 base (tech FE + tech trends)", "B1 base (+ year FE)"), .(label = c("A base", "B base"), coef, lo = ci_lo_dk, hi = ci_hi_dk, lo2 = ci_lo_cr2, hi2 = ci_hi_cr2)],
            var_tab[, .(label = sub(" \\(common sample\\)", " (common)", model), coef, lo = ci_lo_dk, hi = ci_hi_dk, lo2 = ci_lo_cr2, hi2 = ci_hi_cr2)],
            lead_rows[model %in% c("Lead placebo A (lead only)", "Lead placebo B (lead only)"), .(label = c("Lead placebo A", "Lead placebo B"), coef, lo = ci_lo_dk, hi = ci_hi_dk, lo2 = ci_lo_cr2, hi2 = ci_hi_cr2)])
cf[, label := factor(label, levels = rev(label))]
g2 <- ggplot(cf, aes(y = label)) + geom_vline(xintercept = 0, colour = "#52514e") +
  geom_errorbarh(aes(xmin = lo2, xmax = hi2), height = 0, colour = "#9a9891", linewidth = 2, alpha = 0.6) +
  geom_errorbarh(aes(xmin = lo, xmax = hi), height = 0.25, colour = "#0b0b0b") + geom_point(aes(x = coef), size = 3, colour = "#1f5b8e") + thm +
  labs(title = "log real CAPEX coefficient (elasticity of expected monthly entries) across specifications",
       subtitle = "Point = NB2 estimate; black bar = 95% CI Driscoll-Kraay (6 lags);
grey band = 95% CI clustered by technology x vintage block (CR2, Satterthwaite df)", x = "Elasticity (coefficient on log real CAPEX)", y = NULL)
ggsave(file.path(RES, "plots/P2_capex_coefficient_across_specs.png"), g2, width = 10, height = 6, dpi = 150, bg = SURF)
g3 <- ggplot(dA, aes(date, resid_pearson, colour = technology)) + geom_hline(yintercept = 0, colour = "#52514e") + geom_line(linewidth = 0.7) + geom_point(size = 1.2) +
  facet_wrap(~technology, ncol = 1) + scale_colour_manual(values = PAL, guide = "none") + thm +
  labs(title = "Pearson residuals over time — A1", subtitle = "Positive = more entries than the model expects", x = NULL, y = "Pearson residual")
ggsave(file.path(RES, "plots/P3_residuals_time_A1.png"), g3, width = 10, height = 8, dpi = 150, bg = SURF)
acfA <- fread(file.path(RES, "diag_A1_resid_acf_pacf.csv")); acfA <- melt(acfA, id.vars = c("technology", "lag"))
g4 <- ggplot(acfA, aes(lag, value)) + geom_hline(yintercept = c(-1, 1) * 1.96 / sqrt(84), linetype = "22", colour = "#9a9891") + geom_hline(yintercept = 0, colour = "#52514e") +
  geom_col(width = 0.5, fill = "#1f5b8e") + facet_grid(variable ~ technology) + thm + labs(title = "Pearson residual ACF / PACF by technology — A1", x = "Lag (months)", y = NULL)
ggsave(file.path(RES, "plots/P4_residual_acf_pacf_A1.png"), g4, width = 11, height = 5, dpi = 150, bg = SURF)
# save objects
saveRDS(list(M0A = M0A, M0B = M0B, M0C = M0C, A1 = A1, A2 = A2, B1 = B1, B2 = B2, HA = HA, HB = HB, Lead_A = Lead_A, Lead_B = Lead_B, Joint_A = Joint_A, Joint_B = Joint_B), file.path(RES, "model_objects.rds"))
cat("\nDone. Results in", RES, "\n")
