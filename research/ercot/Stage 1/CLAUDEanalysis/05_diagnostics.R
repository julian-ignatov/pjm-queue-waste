# =============================================================================
# 05_diagnostics.R -- assumption testing and alternative estimators
# =============================================================================
source("00_setup.R")
REG <- readRDS("output/registry.rds")
sink("output/05_diagnostics.txt", split = TRUE)
hdr <- function(x) cat("\n\n########## ", x, " ##########\n", sep = "")

FOCUS <- c(
  "A_FULL"    = "A levels, full",
  "A_NORMAL"  = "A levels, price<=200 (prior preferred)",
  "F_FULL"    = "F log-log, full",
  "F_NORMAL"  = "F log-log, price<=200",
  "G1L_FULL"  = "G1L log ~ util_peak + lnHH, full",
  "G4L_FULL"  = "G4L log ~ firm headroom + lnHH, full",
  "G4L_NORMAL"= "G4L log ~ firm headroom + lnHH, price<=200",
  "H2_NORMAL" = "H2 log ~ load + gas + VRE + storage shares",
  "J5_FULL"   = "J5 dynamic, full",
  "E_prior"   = "E prior first difference",
  "E_log"     = "E log first difference",
  "E_log_full"= "E log first difference, all months")

hdr("1. DIAGNOSTIC BATTERY")
DG <- do.call(rbind, lapply(names(FOCUS),
       function(id) diag_tab(FOCUS[[id]], REG[[id]]$m)))
DG$id <- names(FOCUS)
print(DG, digits = 3, row.names = FALSE)
wtab(DG, "t_diagnostics.csv")
cat("
Legend: bp_p Breusch-Pagan (H0 homoskedastic); bg2_p Breusch-Godfrey order 2
(H0 no serial correlation); dw Durbin-Watson; ljung12_p Ljung-Box(12) on
residuals; reset_p Ramsey RESET powers 2-3 (H0 correct functional form);
jb_p Jarque-Bera and shapiro_p (H0 normal residuals); max_cook Cook's D.
")

hdr("2. FUNCTIONAL FORM: RESET IS THE DECIDING TEST")
for (id in c("A_FULL","A_NORMAL","F_FULL","F_NORMAL","G1L_FULL","G4L_FULL")) {
  cat("\n--", FOCUS[[id]], "--\n")
  print(resettest(REG[[id]]$m, power = 2:3, type = "fitted"))
}

hdr("3. MULTICOLLINEARITY TABLE")
vtab <- do.call(rbind, lapply(
  c("A_FULL","A_NORMAL","A_trend_NORMAL","B_NORMAL","C_NORMAL","D_NORMAL",
    "D_share_NORMAL","F_FULL","F_trend_FULL","H1_NORMAL","H2_NORMAL",
    "H3_NORMAL","G1L_FULL","G4L_FULL","J5_FULL","E_prior","E_log"),
  function(id) {
    v <- tryCatch(vif(REG[[id]]$m), error = function(e) NA)
    if (all(is.na(v))) return(NULL)
    data.frame(id = id, model = REG[[id]]$label, sample = REG[[id]]$sample,
               term = names(v), vif = as.numeric(v), row.names = NULL)
  }))
print(vtab, digits = 4, row.names = FALSE)
wtab(vtab, "t_vif.csv")
cat("\nMax VIF per model:\n")
print(aggregate(vif ~ id + model + sample, vtab, max), digits = 4, row.names = FALSE)

hdr("4. ROBUST STANDARD ERRORS (HC3 and Newey-West lag 3)")
for (id in c("A_NORMAL","F_FULL","F_NORMAL","G1L_FULL","G4L_FULL","G4L_NORMAL",
             "H2_NORMAL","J5_FULL","E_prior","E_log")) {
  cat("\n--", if (id %in% names(FOCUS)) FOCUS[[id]] else REG[[id]]$label, "--\n")
  print(robust_tab(REG[[id]]$m), digits = 4, row.names = FALSE)
}

hdr("5. ROBUST REGRESSION (MM-estimator) vs OLS")
for (id in c("A_FULL","F_FULL","G1L_FULL","G4L_FULL")) {
  z <- REG[[id]]
  r <- rlm(formula(z$m), data = z$data, method = "MM", maxit = 200)
  cat("\n--", id, "--\n")
  cmp <- data.frame(term = names(coef(z$m)), ols = coef(z$m),
                    rlm_MM = coef(r)[names(coef(z$m))], row.names = NULL)
  cmp$pct_diff <- round(100 * (cmp$rlm_MM - cmp$ols) / abs(cmp$ols), 1)
  print(cmp, digits = 4, row.names = FALSE)
  w <- r$w; names(w) <- z$data$month
  cat("months downweighted below 0.5 by the MM estimator:",
      paste(names(w)[w < 0.5], collapse = ", "), "\n")
}

hdr("6. QUANTILE REGRESSION -- does the driver mix change across the price distribution?")
cat("
Median regression answers a different question from OLS: what moves the TYPICAL
month, rather than the average month (which scarcity rent dominates).
")
qs <- c(0.10, 0.25, 0.50, 0.75, 0.90)
qr_report <- function(f, dat, label) {
  cat("\n--", label, "--\n")
  out <- do.call(rbind, lapply(qs, function(q) {
    m <- rq(f, tau = q, data = dat)
    s <- summary(m, se = "boot", R = 2000)
    data.frame(tau = q, term = rownames(s$coefficients),
               coef = s$coefficients[, 1], se = s$coefficients[, 2],
               p = s$coefficients[, 4], row.names = NULL)
  }))
  print(out, digits = 4, row.names = FALSE)
  invisible(out)
}
set.seed(20260909)
Q1 <- qr_report(ln_price ~ ln_load + ln_cap + ln_hh, d, "log-log, full sample")
Q2 <- qr_report(ln_price ~ util_peak + ln_hh, d, "G1L tightness, full sample")
Q3 <- qr_report(avg_dam_price ~ avg_load_mw + total_capacity_mw + henry_hub_price,
                d, "levels, full sample")
wtab(rbind(cbind(spec = "log-log", Q1), cbind(spec = "G1L", Q2),
           cbind(spec = "levels", Q3)), "t_quantile.csv")
cat("
OLS on the log scale estimates the conditional MEAN of log price, which is
close to the conditional MEDIAN of price. The quantile results show whether
the same fundamentals price the calm months and the stressed months.
")

hdr("7. NORMALITY OF RESIDUALS")
for (id in c("A_FULL","A_NORMAL","F_FULL","G1L_FULL","G4L_FULL","E_log")) {
  r <- residuals(REG[[id]]$m)
  cat(sprintf("%-12s  JB p=%.4g  Shapiro p=%.4g  AD p=%.4g  skew=%.2f  kurt=%.2f\n",
      id, jarque.bera.test(r)$p.value, shapiro.test(r)$p.value,
      ad.test(r)$p.value, mean(r^3)/sd(r)^3, mean(r^4)/sd(r)^4))
}
cat("
Non-normal residuals do not bias OLS coefficients; they invalidate small-sample
t and F distributions. With n=90 the CLT gives approximate validity EXCEPT when
one observation carries most of the residual mass, which is exactly the levels
model's problem. This is a further argument for the log scale.
")

hdr("8. SERIAL CORRELATION AND SEASONALITY IN RESIDUALS")
for (id in c("A_NORMAL","F_FULL","G1L_FULL","G4L_FULL","E_log")) {
  z <- REG[[id]]; r <- residuals(z$m)
  cat("\n--", id, "--\n")
  cat("ACF 1-6:", round(acf(r, lag.max = 6, plot = FALSE)$acf[-1], 3), "\n")
  print(bgtest(z$m, order = 12))
  moy <- z$data$moy_f
  cat("residual mean by calendar month:\n")
  print(round(tapply(r, moy, mean), 3))
  print(anova(lm(r ~ moy))[1, ])
}

hdr("9. HETEROSKEDASTICITY STRUCTURE")
for (id in c("A_NORMAL","F_FULL","G1L_FULL","G4L_FULL","E_log")) {
  z <- REG[[id]]
  cat("\n--", id, "--\n")
  print(bptest(z$m))                       # BP against the regressors
  # White-style auxiliary regression of squared residuals on fitted and fitted^2
  u2 <- residuals(z$m)^2; yh <- fitted(z$m)
  aux <- lm(u2 ~ yh + I(yh^2))
  LM <- length(u2) * summary(aux)$r.squared
  cat(sprintf("White/BP on fitted values: LM = %.3f, df = 2, p = %.4g\n",
              LM, pchisq(LM, 2, lower.tail = FALSE)))
  # Does residual dispersion rise with the level of the fit?
  g <- cut(yh, quantile(yh, 0:3/3), include.lowest = TRUE,
           labels = c("low","mid","high"))
  cat("residual SD by tercile of fitted value:",
      paste(round(tapply(residuals(z$m), g, sd), 4), collapse = " / "), "\n")
}

hdr("10. STATIONARITY OF MODEL RESIDUALS (cointegration-style check)")
cat("
If price and the regressors are individually non-stationary but the residual is
stationary, the levels regression is a cointegrating relationship rather than a
spurious one. n=90 gives these tests low power; read as indicative.
")
for (id in c("A_NORMAL","F_FULL","F_NORMAL","G1L_FULL","G4L_FULL")) {
  r <- residuals(REG[[id]]$m)
  a <- suppressWarnings(adf.test(r))
  k <- suppressWarnings(kpss.test(r, null = "Level"))
  cat(sprintf("%-12s  ADF p=%.4g (H0 unit root)  KPSS p=%.4g (H0 stationary)  DW=%.3f\n",
              id, a$p.value, k$p.value, unname(dwtest(REG[[id]]$m)$statistic)))
}

sink()
cat("\nwrote output/05_diagnostics.txt\n")
