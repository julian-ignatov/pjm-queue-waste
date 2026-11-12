# =============================================================================
# 06_regimes.R -- structural breaks, regime splits, rolling coefficients
# =============================================================================
source("00_setup.R")
REG <- readRDS("output/registry.rds")
sink("output/06_regimes.txt", split = TRUE)
hdr <- function(x) cat("\n\n########## ", x, " ##########\n", sep = "")

# Reference specification for break testing: the parsimonious, well-behaved
# tightness model in logs. Levels are not used here because their residuals are
# dominated by one month, which any break test would simply find again.
f_ref  <- ln_price ~ util_peak + ln_hh
f_ref2 <- ln_price ~ ln_load + ln_cap + ln_hh
f_ref3 <- ln_price ~ I(firm_slack_mw/1000) + ln_hh

hdr("1. CHOW TESTS AT ECONOMICALLY MOTIVATED DATES")
chow <- function(f, dat, cut_month, label) {
  dat$g <- dat$date >= as.Date(paste0(cut_month, "-01"))
  m_pool <- lm(f, dat)
  m_int  <- lm(update(f, . ~ . * g), dat)
  a <- anova(m_pool, m_int)
  data.frame(spec = label, break_at = cut_month,
             n1 = sum(!dat$g), n2 = sum(dat$g),
             F = a$F[2], df1 = a$Df[2], df2 = a$Res.Df[2], p = a$`Pr(>F)`[2],
             row.names = NULL)
}
cuts <- c("2021-03",   # month after Winter Storm Uri and the reform package
          "2022-01",   # post-Uri market-design changes bedded in
          "2023-01",   # start of the large solar+storage build-out
          "2024-01")   # ERCOT "large load" / data-centre demand era
CH <- rbind(
  do.call(rbind, lapply(cuts, function(x) chow(f_ref,  d, x, "G1L util_peak"))),
  do.call(rbind, lapply(cuts, function(x) chow(f_ref2, d, x, "F log-log"))),
  do.call(rbind, lapply(cuts, function(x) chow(f_ref3, d, x, "G4L firm headroom"))))
print(CH, digits = 4, row.names = FALSE)
wtab(CH, "t_chow.csv")
cat("\nSame tests EXCLUDING Feb-2021 (so the break test is not just finding Uri):\n")
de <- d[d$month != "2021-02", ]
CH2 <- rbind(
  do.call(rbind, lapply(cuts, function(x) chow(f_ref,  de, x, "G1L util_peak"))),
  do.call(rbind, lapply(cuts, function(x) chow(f_ref2, de, x, "F log-log"))),
  do.call(rbind, lapply(cuts, function(x) chow(f_ref3, de, x, "G4L firm headroom"))))
print(CH2, digits = 4, row.names = FALSE)
wtab(CH2, "t_chow_exuri.csv")

hdr("2. UNKNOWN-BREAKPOINT TESTS (supF / Andrews, 15% trimming)")
for (nm in c("G1L util_peak","F log-log","G4L firm headroom")) {
  f <- switch(nm, "G1L util_peak" = f_ref, "F log-log" = f_ref2,
              "G4L firm headroom" = f_ref3)
  cat("\n--", nm, "-- full sample\n")
  fs <- Fstats(f, data = d, from = 0.15)
  print(sctest(fs, type = "supF"))
  cat("estimated break date:", format(d$date[fs$breakpoint]), "\n")
  cat("\n--", nm, "-- excluding Feb-2021\n")
  fs2 <- Fstats(f, data = de, from = 0.15)
  print(sctest(fs2, type = "supF"))
  cat("estimated break date:", format(de$date[fs2$breakpoint]), "\n")
}

hdr("3. CUSUM / OLS-based structural stability")
for (nm in c("G1L util_peak","G4L firm headroom")) {
  f <- if (nm == "G1L util_peak") f_ref else f_ref3
  cat("\n--", nm, "(ex Feb-2021) --\n")
  print(sctest(f, data = de, type = "OLS-CUSUM"))
  print(sctest(f, data = de, type = "Rec-CUSUM"))
}

hdr("4. REGIME-SPECIFIC REGRESSIONS")
regimes <- list(
  "2019-2020 (pre-Uri)"        = d[d$date <  as.Date("2021-01-01"), ],
  "2021-2022 (post-Uri, high gas)" = d[d$date >= as.Date("2021-01-01") &
                                       d$date <  as.Date("2023-01-01"), ],
  "2023-2026 (build-out era)"  = d[d$date >= as.Date("2023-01-01"), ],
  "pre-Uri (<2021-03)"         = d[d$date <  as.Date("2021-03-01"), ],
  "post-Uri (>=2021-03)"       = d[d$date >= as.Date("2021-03-01"), ])
RG <- do.call(rbind, lapply(names(regimes), function(nm) {
  dat <- regimes[[nm]]
  m1 <- lm(f_ref,  dat); m3 <- lm(f_ref3, dat)
  data.frame(regime = nm, n = nrow(dat),
             util_peak = coef(m1)["util_peak"],
             se_util   = summary(m1)$coefficients["util_peak", 2],
             lnhh_G1L  = coef(m1)["ln_hh"],
             se_lnhh   = summary(m1)$coefficients["ln_hh", 2],
             r2_G1L    = summary(m1)$r.squared,
             firm_slack_per_GW = coef(m3)[2],
             se_firm   = summary(m3)$coefficients[2, 2],
             lnhh_G4L  = coef(m3)["ln_hh"],
             r2_G4L    = summary(m3)$r.squared, row.names = NULL)
}))
print(RG, digits = 3, row.names = FALSE)
wtab(RG, "t_regimes.csv")
cat("\nSame, excluding Feb-2021 from the 2021-2022 and post-Uri regimes:\n")
regimes_e <- lapply(regimes, function(x) x[x$month != "2021-02", ])
RG2 <- do.call(rbind, lapply(names(regimes_e), function(nm) {
  dat <- regimes_e[[nm]]
  m1 <- lm(f_ref, dat); m3 <- lm(f_ref3, dat)
  data.frame(regime = nm, n = nrow(dat),
             util_peak = coef(m1)["util_peak"],
             se_util = summary(m1)$coefficients["util_peak", 2],
             lnhh_G1L = coef(m1)["ln_hh"], r2_G1L = summary(m1)$r.squared,
             firm_slack_per_GW = coef(m3)[2],
             se_firm = summary(m3)$coefficients[2, 2],
             lnhh_G4L = coef(m3)["ln_hh"], r2_G4L = summary(m3)$r.squared,
             row.names = NULL)
}))
print(RG2, digits = 3, row.names = FALSE)
wtab(RG2, "t_regimes_exuri.csv")

hdr("5. ROLLING REGRESSIONS (36-month windows)")
W <- 36
roll_coef <- function(f, dat, label) {
  out <- do.call(rbind, lapply(1:(nrow(dat) - W + 1), function(i) {
    s <- dat[i:(i + W - 1), ]
    m <- lm(f, s)
    cf <- coef(m); se <- summary(m)$coefficients[, 2]
    data.frame(spec = label, end_month = s$month[W],
               term = names(cf), coef = unname(cf), se = unname(se),
               r2 = summary(m)$r.squared, row.names = NULL)
  }))
  out
}
RC <- rbind(roll_coef(f_ref, d, "G1L"), roll_coef(f_ref3, d, "G4L"),
            roll_coef(f_ref2, d, "F log-log"))
wtab(RC, "t_rolling_coefs.csv")
for (sp in unique(RC$spec)) {
  cat("\n--", sp, "-- rolling 36m coefficients (every 6th window)\n")
  x <- RC[RC$spec == sp & RC$term != "(Intercept)", ]
  w <- unique(x$end_month); w <- w[seq(1, length(w), by = 6)]
  print(reshape(x[x$end_month %in% w, c("end_month","term","coef")],
                idvar = "end_month", timevar = "term", direction = "wide"),
        row.names = FALSE, digits = 4)
}
cat("\nRange of the gas elasticity across all 36m windows:\n")
g <- RC[RC$term == "ln_hh", ]
print(aggregate(coef ~ spec, g, function(x) c(min = min(x), max = max(x))),
      digits = 3)
cat("\nRange of the tightness coefficient across all 36m windows:\n")
tt <- RC[RC$term %in% c("util_peak","I(firm_slack_mw/1000)","ln_load"), ]
print(aggregate(coef ~ spec + term, tt, function(x) c(min = min(x), max = max(x))),
      digits = 3)

hdr("6. DOES A POST-URI DUMMY / INTERACTION EARN ITS PLACE?")
m_pool <- lm(ln_price ~ util_peak + ln_hh, de)
m_dum  <- lm(ln_price ~ util_peak + ln_hh + post_uri, de)
m_int  <- lm(ln_price ~ (util_peak + ln_hh) * post_uri, de)
print(summary(m_dum)); print(summary(m_int))
print(anova(m_pool, m_dum, m_int))

hdr("7. SCARCITY-EVENT TREATMENT: EXPLICIT REGIME MODEL")
cat("
Rather than deleting extreme months, model them. Two versions:
 (i)  a scarcity dummy for months where hours above $500/MWh exceeded 20,
      constructed from the raw hourly ERCOT data (NOT from the price outcome
      being explained, but it is still an outcome-derived indicator -- it is
      used descriptively, not as a clean exogenous control);
 (ii) an interaction allowing tightness to price differently in those months.
")
h <- read.csv("output/tables/t_hourly_price_stats.csv")
dh <- merge(d, h[, c("month","median","hrs_gt100","hrs_gt500","hrs_gt1000")],
            by = "month")
dh <- dh[order(dh$date), ]
dh$scarcity <- dh$hrs_gt500 >= 20
cat("months flagged as scarcity months:",
    paste(dh$month[dh$scarcity], collapse = ", "), "\n\n")
m0 <- lm(ln_price ~ util_peak + ln_hh, dh)
m1 <- lm(ln_price ~ util_peak + ln_hh + scarcity, dh)
m2 <- lm(ln_price ~ util_peak * scarcity + ln_hh, dh)
print(summary(m1)); print(summary(m2)); print(anova(m0, m1, m2))
saveRDS(dh, "output/dh.rds")

sink()
cat("\nwrote output/06_regimes.txt\n")
