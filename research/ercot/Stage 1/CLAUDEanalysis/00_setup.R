# =============================================================================
# Stage 1 ERCOT Research Audit
# 00_setup.R  --  paths, packages, data load, shared derived variables
# =============================================================================
# Run order: 00_setup.R is sourced by every other script.
# All scripts assume the working directory is "Stage 1/analysis".
# =============================================================================

suppressPackageStartupMessages({
  library(car)          # vif
  library(lmtest)       # bptest, dwtest, bgtest, resettest, coeftest
  library(sandwich)     # vcovHC, NeweyWest
  library(tseries)      # adf.test, kpss.test, jarque.bera.test
  library(urca)         # ur.df, ur.kpss
  library(quantreg)     # rq
  library(MASS)         # rlm
  library(strucchange)  # Fstats, sctest, breakpoints
  library(nortest)      # ad.test
  library(zoo)          # rollapply
})

options(stringsAsFactors = FALSE, width = 150, scipen = 6)

PATH_CSV  <- "../CSV/stage1_merged_dataset.csv"
DIR_TAB   <- "output/tables"
DIR_FIG   <- "output/figures"
dir.create(DIR_TAB, recursive = TRUE, showWarnings = FALSE)
dir.create(DIR_FIG, recursive = TRUE, showWarnings = FALSE)

# ---- load ------------------------------------------------------------------
raw <- read.csv(PATH_CSV, check.names = FALSE)

# model1_residual is a derived artefact of a previous regression, not source
# data. It is retained for the audit but must never enter a model.
d <- raw

d$date        <- as.Date(paste0(d$month, "-01"))
d$year        <- as.integer(format(d$date, "%Y"))
d$moy         <- as.integer(format(d$date, "%m"))
d$moy_f       <- factor(d$moy)
d$t           <- seq_len(nrow(d))                      # deterministic trend
d$days        <- as.integer(format(as.Date(cut(d$date + 32, "month")) - 1, "%d"))

# ---- derived economic variables -------------------------------------------
d$tech_sum_mw      <- with(d, coal_mw + gas_mw + nuclear_mw + other_mw +
                             solar_mw + storage_mw + wind_mw)
d$cap_resid_mw     <- d$total_capacity_mw - d$tech_sum_mw

d$thermal_mw       <- with(d, coal_mw + gas_mw + nuclear_mw)
d$vre_mw           <- with(d, wind_mw + solar_mw)

# Tightness / adequacy measures
d$util_avg         <- d$avg_load_mw  / d$total_capacity_mw   # avg utilisation
d$util_peak        <- d$peak_load_mw / d$total_capacity_mw   # peak utilisation
d$slack_mw         <- d$total_capacity_mw - d$peak_load_mw   # nameplate headroom
d$slack_gw         <- d$slack_mw / 1000
# Firm-capacity headroom: VRE nameplate is not dependable at peak, so a
# thermal-only headroom measure is reported alongside the nameplate one.
d$firm_slack_mw    <- d$thermal_mw - d$peak_load_mw

# Penetration measures (capacity shares, NOT generation shares)
d$vre_share        <- d$vre_mw     / d$total_capacity_mw
d$storage_share    <- d$storage_mw / d$total_capacity_mw
d$gas_share        <- d$gas_mw     / d$total_capacity_mw
d$coal_share       <- d$coal_mw    / d$total_capacity_mw

# Load factor: how peaky the month was
d$load_factor      <- d$avg_load_mw / d$peak_load_mw

# Logs (all strictly positive in this sample -- verified in 01_audit.R)
d$ln_price         <- log(d$avg_dam_price)
d$ln_load          <- log(d$avg_load_mw)
d$ln_peak          <- log(d$peak_load_mw)
d$ln_cap           <- log(d$total_capacity_mw)
d$ln_hh            <- log(d$henry_hub_price)

# Lags
lag1 <- function(x) c(NA, head(x, -1))
d$price_l1         <- lag1(d$avg_dam_price)
d$ln_price_l1      <- lag1(d$ln_price)
d$hh_l1            <- lag1(d$henry_hub_price)
d$ln_hh_l1         <- lag1(d$ln_hh)
d$load_l1          <- lag1(d$avg_load_mw)

# First differences (contiguous months -- verified complete in 01_audit.R)
dif <- function(x) c(NA, diff(x))
d$d_price     <- dif(d$avg_dam_price)
d$d_ln_price  <- dif(d$ln_price)
d$d_load      <- dif(d$avg_load_mw)
d$d_ln_load   <- dif(d$ln_load)
d$d_peak      <- dif(d$peak_load_mw)
d$d_cap       <- dif(d$total_capacity_mw)
d$d_hh        <- dif(d$henry_hub_price)
d$d_ln_hh     <- dif(d$ln_hh)
d$d_gas_mw    <- dif(d$gas_mw)
d$d_wind_mw   <- dif(d$wind_mw)
d$d_solar_mw  <- dif(d$solar_mw)
d$d_storage_mw<- dif(d$storage_mw)
d$d_coal_mw   <- dif(d$coal_mw)
d$d_util_peak <- dif(d$util_peak)
d$d_vre_share <- dif(d$vre_share)

# ---- regime flags ----------------------------------------------------------
# "Extreme" is defined below at $200/MWh only to reproduce the prior work.
# 01_audit.R / 03 test the sensitivity of every conclusion to this threshold.
d$extreme_200      <- d$avg_dam_price > 200
d$prev_extreme_200 <- c(FALSE, head(d$extreme_200, -1))
d$post_uri         <- d$date >= as.Date("2021-03-01")

# ---- helpers ---------------------------------------------------------------
fmt <- function(x, k = 3) formatC(x, format = "f", digits = k, big.mark = ",")

# Compact one-line model summary used by the master comparison table.
mod_row <- function(name, m, sample, note = "") {
  s <- summary(m)
  data.frame(
    model    = name,
    sample   = sample,
    n        = length(residuals(m)),
    k        = length(coef(m)) - 1,
    r2       = unname(s$r.squared),
    adj_r2   = unname(s$adj.r.squared),
    sigma    = unname(s$sigma),
    aic      = AIC(m),
    bic      = BIC(m),
    note     = note
  )
}

# Robust-inference table: OLS, HC3 and Newey-West (lag = 3) side by side.
robust_tab <- function(m, nw_lag = 3) {
  b   <- coef(m)
  o   <- coeftest(m)
  h   <- coeftest(m, vcov. = vcovHC(m, type = "HC3"))
  nw  <- coeftest(m, vcov. = NeweyWest(m, lag = nw_lag, prewhite = FALSE))
  data.frame(
    term     = names(b),
    coef     = unname(b),
    se_ols   = o[, 2], p_ols = o[, 4],
    se_hc3   = h[, 2], p_hc3 = h[, 4],
    se_nw    = nw[, 2], p_nw  = nw[, 4],
    row.names = NULL
  )
}

# Standard diagnostic battery for a fitted OLS model.
diag_tab <- function(name, m, nw_lag = 3) {
  r  <- residuals(m)
  bp <- tryCatch(bptest(m),           error = function(e) list(p.value = NA))
  bg <- tryCatch(bgtest(m, order = 2), error = function(e) list(p.value = NA))
  dw <- tryCatch(dwtest(m),           error = function(e) list(statistic = NA, p.value = NA))
  rs <- tryCatch(resettest(m, power = 2:3, type = "fitted"),
                 error = function(e) list(p.value = NA))
  jb <- tryCatch(jarque.bera.test(r), error = function(e) list(p.value = NA))
  sw <- tryCatch(shapiro.test(r),     error = function(e) list(p.value = NA))
  lb <- tryCatch(Box.test(r, lag = 12, type = "Ljung-Box"),
                 error = function(e) list(p.value = NA))
  vf <- tryCatch({ v <- vif(m); if (is.matrix(v)) max(v[, 3]^2) else max(v) },
                 error = function(e) NA_real_)
  data.frame(
    model      = name,
    max_vif    = vf,
    bp_p       = unname(bp$p.value),
    bg2_p      = unname(bg$p.value),
    dw_stat    = unname(dw$statistic),
    dw_p       = unname(dw$p.value),
    ljung12_p  = unname(lb$p.value),
    reset_p    = unname(rs$p.value),
    jb_p       = unname(jb$p.value),
    shapiro_p  = unname(sw$p.value),
    max_cook   = max(cooks.distance(m), na.rm = TRUE)
  )
}

wtab <- function(x, file, ...) {
  write.csv(x, file.path(DIR_TAB, file), row.names = FALSE, ...)
  invisible(x)
}

cat("setup complete:", nrow(d), "monthly observations,",
    format(min(d$date)), "to", format(max(d$date)), "\n")
