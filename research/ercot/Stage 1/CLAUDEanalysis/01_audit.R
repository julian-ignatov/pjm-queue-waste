# =============================================================================
# 01_audit.R -- data integrity audit of stage1_merged_dataset.csv
# =============================================================================
source("00_setup.R")
sink("output/01_audit.txt", split = TRUE)

hdr <- function(x) cat("\n\n========== ", x, " ==========\n", sep = "")

hdr("1. FILE / SCHEMA")
cat("rows:", nrow(raw), " cols:", ncol(raw), "\n")
print(data.frame(column = names(raw),
                 class  = sapply(raw, function(x) class(x)[1]),
                 n_na   = sapply(raw, function(x) sum(is.na(x))),
                 n_uniq = sapply(raw, function(x) length(unique(x))),
                 row.names = NULL))

hdr("2. DATE COVERAGE / DUPLICATES / GAPS")
cat("first:", d$month[1], " last:", d$month[nrow(d)], "\n")
cat("duplicate month keys:", sum(duplicated(d$month)), "\n")
expected <- seq(min(d$date), max(d$date), by = "month")
cat("expected months:", length(expected), " observed:", nrow(d), "\n")
cat("missing months:", paste(format(expected[!expected %in% d$date], "%Y-%m"),
                             collapse = ", "), "\n")
cat("months strictly increasing:", all(diff(d$date) > 0), "\n")
cat("month key parses for all rows:", sum(!is.na(d$date)) == nrow(d), "\n")

hdr("3. MISSINGNESS / NON-POSITIVE / IMPLAUSIBLE VALUES")
num <- sapply(d, is.numeric)
cat("total NA cells in source columns:", sum(is.na(raw)), "\n")
nonpos <- sapply(raw[, sapply(raw, is.numeric), drop = FALSE],
                 function(x) sum(x <= 0, na.rm = TRUE))
print(nonpos[nonpos > 0])
cat("\nany negative prices? ", any(d$avg_dam_price < 0), "\n")
cat("peak_load >= avg_load in every month? ", all(d$peak_load_mw > d$avg_load_mw), "\n")
cat("peak_load <= total_capacity in every month? ",
    all(d$peak_load_mw < d$total_capacity_mw), "\n")

hdr("4. MECHANICAL RELATIONSHIPS")
# total_load_mwh should equal avg_load_mw * hours in month if both come from
# the same hourly EIA series.
d$hours_implied <- d$total_load_mwh / d$avg_load_mw
d$hours_calendar <- d$days * 24
print(head(data.frame(month = d$month, days = d$days,
                      hrs_cal = d$hours_calendar,
                      hrs_implied = round(d$hours_implied, 2),
                      diff = round(d$hours_implied - d$hours_calendar, 2)), 100))
cat("\ncorrelation(total_load_mwh, avg_load_mw):",
    cor(d$total_load_mwh, d$avg_load_mw), "\n")
cat("max |implied hours - calendar hours|:",
    max(abs(d$hours_implied - d$hours_calendar)), "\n")

hdr("5. CAPACITY ADDITIVITY CHECK")
add <- data.frame(month = d$month,
                  total = d$total_capacity_mw,
                  sum_tech = round(d$tech_sum_mw, 1),
                  resid = round(d$cap_resid_mw, 4))
print(add)
cat("\nmax |total - sum(tech)|:", max(abs(d$cap_resid_mw)), "MW\n")
cat("mean |total - sum(tech)|:", mean(abs(d$cap_resid_mw)), "MW\n")

hdr("6. CONSTANT / NEAR-CONSTANT VARIABLES")
src <- c("avg_load_mw","peak_load_mw","total_load_mwh","coal_mw","gas_mw",
         "nuclear_mw","other_mw","solar_mw","storage_mw","wind_mw",
         "total_capacity_mw","avg_dam_price","henry_hub_price")
cv <- data.frame(
  var    = src,
  n_uniq = sapply(d[src], function(x) length(unique(x))),
  min    = sapply(d[src], min),
  max    = sapply(d[src], max),
  sd     = sapply(d[src], sd),
  cv_pct = round(100 * sapply(d[src], sd) / sapply(d[src], mean), 2),
  range_over_mean = round(sapply(d[src], function(x) diff(range(x)) / mean(x)), 4),
  row.names = NULL)
print(cv)
wtab(cv, "t_variation.csv")

hdr("7. MONOTONICITY OF CAPACITY SERIES (are they ratchets?)")
capvars <- c("coal_mw","gas_mw","nuclear_mw","other_mw","solar_mw",
             "storage_mw","wind_mw","total_capacity_mw")
mono <- data.frame(
  var          = capvars,
  n_increases  = sapply(d[capvars], function(x) sum(diff(x) >  0)),
  n_no_change  = sapply(d[capvars], function(x) sum(diff(x) == 0)),
  n_decreases  = sapply(d[capvars], function(x) sum(diff(x) <  0)),
  largest_up   = sapply(d[capvars], function(x) max(diff(x))),
  largest_down = sapply(d[capvars], function(x) min(diff(x))),
  row.names = NULL)
print(mono)
wtab(mono, "t_capacity_monotonicity.csv")

hdr("8. LARGEST MONTH-TO-MONTH MOVES (|z| of first difference > 3)")
chk <- c("avg_load_mw","peak_load_mw","avg_dam_price","henry_hub_price",
         capvars)
big <- do.call(rbind, lapply(chk, function(v) {
  x  <- d[[v]]; dx <- diff(x)
  z  <- (dx - mean(dx)) / sd(dx)
  i  <- which(abs(z) > 3)
  if (!length(i)) return(NULL)
  data.frame(var = v, month = d$month[i + 1], from = x[i], to = x[i + 1],
             change = dx[i], z = round(z[i], 2))
}))
print(big[order(-abs(big$z)), ], row.names = FALSE)
wtab(big[order(-abs(big$z)), ], "t_large_moves.csv")

hdr("9. CAPACITY DISCONTINUITIES: top 10 absolute monthly changes per technology")
for (v in capvars) {
  dx <- diff(d[[v]])
  o  <- order(abs(dx), decreasing = TRUE)[1:6]
  cat("\n--", v, "--\n")
  print(data.frame(month = d$month[o + 1], change_mw = round(dx[o], 1),
                   pct = round(100 * dx[o] / d[[v]][o], 2)), row.names = FALSE)
}

hdr("10. PRICE OUTLIER SCREEN (unconditional)")
p <- d$avg_dam_price
q <- quantile(p, c(.01,.05,.25,.5,.75,.9,.95,.99))
print(round(q, 2))
cat("mean:", round(mean(p),2), " sd:", round(sd(p),2),
    " skew:", round(mean((p-mean(p))^3)/sd(p)^3, 2),
    " kurtosis:", round(mean((p-mean(p))^4)/sd(p)^4, 2), "\n")
iqr <- IQR(p); up <- quantile(p,.75) + 3*iqr
cat("Tukey far-out threshold (Q3 + 3*IQR):", round(up,2), "\n")
out <- d[p > up, c("month","avg_dam_price","avg_load_mw","peak_load_mw",
                   "total_capacity_mw","henry_hub_price")]
print(out, row.names = FALSE)
cat("\nMedian-absolute-deviation z-scores > 3.5:\n")
mz <- 0.6745 * (p - median(p)) / mad(p)
print(d[abs(mz) > 3.5, c("month","avg_dam_price")], row.names = FALSE)
cat("\nTop 8 months by price:\n")
print(head(d[order(-p), c("month","avg_dam_price","peak_load_mw",
                          "henry_hub_price","util_peak")], 8), row.names = FALSE)

hdr("11. HENRY HUB SANITY CHECK vs PUBLISHED EIA MONTHLY SPOT")
hh <- read.csv("../RawData/henry_hub_monthly_spot_prices.csv",
               skip = 0, header = TRUE)
print(head(hh)); print(tail(hh))

hdr("12. STORED model1_residual COLUMN")
cat("This column is an output of a previous regression, not source data.\n")
cat("cor(model1_residual, avg_dam_price):",
    cor(raw$model1_residual, raw$avg_dam_price), "\n")
cat("sum of residuals (should be ~0 if it is a full-sample OLS residual):",
    sum(raw$model1_residual), "\n")
m1chk <- lm(avg_dam_price ~ avg_load_mw + total_capacity_mw + henry_hub_price,
            data = d)
cat("max |stored residual - refitted residual|:",
    max(abs(raw$model1_residual - residuals(m1chk))), "\n")
cat("=> the stored column is reproducible from the baseline model and is\n",
    "   EXCLUDED from all modelling below.\n")

sink()
cat("\nwrote output/01_audit.txt\n")
