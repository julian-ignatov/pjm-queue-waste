# =============================================================================
# 04_influence.R -- influence / outlier diagnostics for the scarcity months
#   Central question: are Feb-2021, Aug-2019, Aug-2023 and the 2022 summer
#   BAD DATA, or legitimate observations that a mis-specified functional form
#   cannot accommodate?
# =============================================================================
source("00_setup.R")
REG <- readRDS("output/registry.rds")
sink("output/04_influence.txt", split = TRUE)
hdr <- function(x) cat("\n\n########## ", x, " ##########\n", sep = "")

infl_tab <- function(m, dat, label) {
  n <- length(residuals(m)); p <- length(coef(m))
  im <- influence.measures(m)
  df <- data.frame(
    model      = label,
    month      = dat$month,
    price      = dat$avg_dam_price,
    fitted     = fitted(m),
    resid      = residuals(m),
    std_resid  = rstandard(m),
    stud_resid = rstudent(m),
    leverage   = hatvalues(m),
    cooksD     = cooks.distance(m),
    dffits     = dffits(m),
    row.names  = NULL)
  df$lev_cut  <- 2 * p / n
  df$cook_cut <- 4 / n
  df$dffits_cut <- 2 * sqrt(p / n)
  # Bonferroni outlier test on the largest studentised residual
  df$bonf_p <- 2 * n * pt(-abs(df$stud_resid), n - p - 1)
  df
}

report <- function(id, label, topn = 8) {
  z <- REG[[id]]
  T <- infl_tab(z$m, z$data, label)
  cat("\n---", label, " (n =", nrow(T), ", cutoffs: leverage >",
      round(T$lev_cut[1], 3), ", Cook's D >", round(T$cook_cut[1], 3),
      ", |DFFITS| >", round(T$dffits_cut[1], 3), ") ---\n")
  o <- order(-T$cooksD)[1:topn]
  print(T[o, c("month","price","fitted","std_resid","stud_resid","leverage",
               "cooksD","dffits","bonf_p")], row.names = FALSE, digits = 4)
  cat("months exceeding Cook's cutoff:",
      paste(T$month[T$cooksD > T$cook_cut], collapse = ", "), "\n")
  cat("months exceeding leverage cutoff:",
      paste(T$month[T$leverage > T$lev_cut], collapse = ", "), "\n")
  cat("Bonferroni-significant outliers (p < 0.05):",
      paste(T$month[T$bonf_p < 0.05], collapse = ", "), "\n")
  invisible(T)
}

hdr("1. INFLUENCE UNDER THE LEVELS SPECIFICATION")
T_A_full <- report("A_FULL",   "A levels, FULL sample")
T_A_ex   <- report("A_EX_URI", "A levels, ex-Feb-2021")
T_A_no   <- report("A_NORMAL", "A levels, price <= 200")

hdr("2. INFLUENCE UNDER THE LOG-LOG SPECIFICATION (same data)")
T_F_full <- report("F_FULL",   "F log-log, FULL sample")
T_F_ex   <- report("F_EX_URI", "F log-log, ex-Feb-2021")

hdr("3. INFLUENCE UNDER THE PREFERRED TIGHTNESS SPECIFICATION")
T_G_full <- report("G1L_FULL", "G1L log price ~ util_peak + ln HH, FULL")
T_G4_full<- report("G4L_FULL", "G4L log price ~ firm headroom + ln HH, FULL")

hdr("4. SIDE-BY-SIDE: HOW BADLY IS EACH SCARCITY MONTH AN OUTLIER?")
key <- c("2019-08","2019-09","2021-02","2022-05","2022-07","2022-08",
         "2023-06","2023-08","2023-09","2026-01")
cmp <- Reduce(function(a, b) merge(a, b, by = "month", all = TRUE),
  list(
    setNames(T_A_full[, c("month","stud_resid","cooksD")],
             c("month","stud_A","cook_A")),
    setNames(T_F_full[, c("month","stud_resid","cooksD")],
             c("month","stud_logF","cook_logF")),
    setNames(T_G_full[, c("month","stud_resid","cooksD")],
             c("month","stud_G1L","cook_G1L")),
    setNames(T_G4_full[, c("month","stud_resid","cooksD")],
             c("month","stud_G4L","cook_G4L"))))
print(cmp[cmp$month %in% key, ], row.names = FALSE, digits = 3)
wtab(cmp, "t_influence_by_spec.csv")
cat("\nMax |studentised residual| by specification (full sample):\n")
cat("  levels A  :", round(max(abs(T_A_full$stud_resid)), 2), "\n")
cat("  log-log F :", round(max(abs(T_F_full$stud_resid)), 2), "\n")
cat("  G1L       :", round(max(abs(T_G_full$stud_resid)), 2), "\n")
cat("  G4L       :", round(max(abs(T_G4_full$stud_resid)), 2), "\n")
cat("\nMax Cook's D by specification (full sample):\n")
cat("  levels A  :", round(max(T_A_full$cooksD), 3), "\n")
cat("  log-log F :", round(max(T_F_full$cooksD), 3), "\n")
cat("  G1L       :", round(max(T_G_full$cooksD), 3), "\n")
cat("  G4L       :", round(max(T_G4_full$cooksD), 3), "\n")

hdr("5. DFBETAS FOR THE SCARCITY MONTHS")
for (id in c("A_FULL","F_FULL","G1L_FULL")) {
  cat("\n--", id, "-- DFBETAS (cutoff 2/sqrt(n) =",
      round(2/sqrt(nrow(REG[[id]]$data)), 3), ")\n")
  db <- as.data.frame(dfbetas(REG[[id]]$m))
  db$month <- REG[[id]]$data$month
  worst <- unique(unlist(lapply(setdiff(names(db), "month"),
                                function(v) order(-abs(db[[v]]))[1:4])))
  print(db[sort(worst), c("month", setdiff(names(db), "month"))],
        row.names = FALSE, digits = 3)
}

hdr("6. LEAVE-ONE-OUT COEFFICIENT SENSITIVITY")
loo <- function(id) {
  z <- REG[[id]]; f <- formula(z$m); dat <- z$data
  base <- coef(z$m)
  out <- do.call(rbind, lapply(seq_len(nrow(dat)), function(i) {
    b <- coef(lm(f, dat[-i, ]))
    data.frame(month = dat$month[i], t(round(100 * (b - base) / abs(base), 1)))
  }))
  names(out)[-1] <- paste0("pct_chg_", names(base))
  out$max_abs <- apply(abs(out[, -1, drop = FALSE]), 1, max)
  out[order(-out$max_abs)[1:6], ]
}
for (id in c("A_FULL","A_NORMAL","F_FULL","G1L_FULL","G4L_FULL")) {
  cat("\n--", id, ": months whose removal moves a coefficient most (%)\n")
  print(loo(id), row.names = FALSE)
}

hdr("7. INFLUENCE ON R-SQUARED")
r2loo <- function(id) {
  z <- REG[[id]]; f <- formula(z$m); dat <- z$data
  base <- summary(z$m)$r.squared
  v <- sapply(seq_len(nrow(dat)), function(i) summary(lm(f, dat[-i, ]))$r.squared)
  data.frame(model = id, r2_full = base,
             month_max_gain = dat$month[which.max(v)], r2_if_dropped = max(v),
             month_max_loss = dat$month[which.min(v)], r2_if_dropped2 = min(v))
}
R <- do.call(rbind, lapply(c("A_FULL","A_NORMAL","F_FULL","G1L_FULL","G4L_FULL"),
                           r2loo))
print(R, row.names = FALSE, digits = 4)
wtab(R, "t_r2_influence.csv")

hdr("8. ARE THE EXTREME MONTHS 'BAD DATA'? EVIDENCE AGAINST")
cat("
Each candidate extreme month is checked against three questions:
  (a) is the input data internally consistent?
  (b) is there an identifiable physical/market event?
  (c) does the month sit on the same price-formation relationship as the rest
      of the sample once functional form is corrected?
")
ev <- d[d$month %in% key, c("month","avg_dam_price","peak_load_mw",
                            "avg_load_mw","total_capacity_mw","thermal_mw",
                            "firm_slack_mw","util_peak","henry_hub_price")]
ev$implied_heat_rate <- round(ev$avg_dam_price / ev$henry_hub_price, 1)
print(ev, row.names = FALSE, digits = 6)

cat("\nHourly-level context recomputed from the raw ERCOT workbooks:\n")
h <- read.csv("output/tables/t_hourly_price_stats.csv")
print(h[h$month %in% key, c("month","mean","median","max","hrs_gt100",
                            "hrs_gt500","hrs_gt1000")], row.names = FALSE)
cat("
Reading: in every one of these months the MEDIAN hour is ordinary. The monthly
mean is a scarcity-rent counter driven by a small number of hours. That is a
statement about the AGGREGATION, not about data quality.
")

hdr("9. WINSORISATION AS AN ALTERNATIVE TO DELETION")
wz <- d
cap99 <- quantile(d$avg_dam_price, 0.99)
cap95 <- quantile(d$avg_dam_price, 0.95)
wz$p99 <- pmin(wz$avg_dam_price, cap99)
wz$p95 <- pmin(wz$avg_dam_price, cap95)
cat("99th pct cap =", round(cap99, 1), " | 95th pct cap =", round(cap95, 1), "\n")
for (v in c("avg_dam_price","p99","p95")) {
  m <- lm(as.formula(paste(v, "~ avg_load_mw + total_capacity_mw + henry_hub_price")), wz)
  cat("\n-- levels model, dependent =", v, "--\n")
  print(round(summary(m)$coefficients, 6))
  cat("R2 =", round(summary(m)$r.squared, 4), "\n")
}
cat("\nSame, in logs (no winsorisation needed):\n")
print(round(summary(REG$F_FULL$m)$coefficients, 4))

hdr("10. SENSITIVITY OF THE $200 THRESHOLD")
th <- c(60, 80, 100, 150, 200, 300, 500, 1e6)
S <- do.call(rbind, lapply(th, function(x) {
  s <- d[d$avg_dam_price <= x, ]
  m1 <- lm(avg_dam_price ~ avg_load_mw + total_capacity_mw + henry_hub_price, s)
  m2 <- lm(ln_price ~ ln_load + ln_cap + ln_hh, s)
  data.frame(threshold = x, n = nrow(s),
             lev_b_load = coef(m1)[2], lev_b_cap = coef(m1)[3],
             lev_b_hh = coef(m1)[4], lev_r2 = summary(m1)$r.squared,
             log_e_load = coef(m2)[2], log_e_cap = coef(m2)[3],
             log_e_hh = coef(m2)[4], log_r2 = summary(m2)$r.squared)
}))
print(S, row.names = FALSE, digits = 4)
wtab(S, "t_threshold_sensitivity.csv")
cat("
Reading: the LEVELS coefficients move by an order of magnitude as the
threshold changes; the LOG elasticities are stable from $60 to no-cap-at-all.
An arbitrary threshold is therefore doing a great deal of work in the levels
model and almost none in the log model.
")

sink()
cat("\nwrote output/04_influence.txt\n")
