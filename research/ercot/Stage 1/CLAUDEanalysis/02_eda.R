# =============================================================================
# 02_eda.R -- exploratory data analysis
# =============================================================================
source("00_setup.R")
sink("output/02_eda.txt", split = TRUE)
hdr <- function(x) cat("\n\n========== ", x, " ==========\n", sep = "")

src <- c("avg_dam_price","avg_load_mw","peak_load_mw","total_load_mwh",
         "total_capacity_mw","henry_hub_price","coal_mw","gas_mw","nuclear_mw",
         "other_mw","solar_mw","storage_mw","wind_mw")
der <- c("util_avg","util_peak","slack_mw","firm_slack_mw","vre_share",
         "storage_share","load_factor")

hdr("1. DESCRIPTIVE STATISTICS")
desc <- function(vars) {
  do.call(rbind, lapply(vars, function(v) {
    x <- d[[v]]
    data.frame(variable = v, n = length(x), mean = mean(x), sd = sd(x),
               min = min(x), p25 = quantile(x, .25), median = median(x),
               p75 = quantile(x, .75), max = max(x),
               skew = mean((x - mean(x))^3) / sd(x)^3,
               kurt = mean((x - mean(x))^4) / sd(x)^4,
               row.names = NULL)
  }))
}
D1 <- desc(src); D2 <- desc(der)
print(D1, digits = 5); cat("\n"); print(D2, digits = 5)
wtab(D1, "t_desc_source.csv"); wtab(D2, "t_desc_derived.csv")

cat("\n-- same statistics EXCLUDING Feb 2021 --\n")
dd <- d; d <- d[d$month != "2021-02", ]
print(desc(c("avg_dam_price")), digits = 5)
d <- dd

hdr("2. CORRELATION MATRIX (Pearson, full sample)")
cvars <- c("avg_dam_price","avg_load_mw","peak_load_mw","total_capacity_mw",
           "henry_hub_price","gas_mw","coal_mw","wind_mw","solar_mw",
           "storage_mw","util_peak","vre_share","t")
C <- cor(d[cvars]); print(round(C, 3)); wtab(round(C, 3), "t_corr_pearson.csv")

cat("\n-- Spearman (rank) correlation, robust to Feb-2021 --\n")
S <- cor(d[cvars], method = "spearman"); print(round(S, 3))
wtab(round(S, 3), "t_corr_spearman.csv")

cat("\n-- Pearson EXCLUDING Feb 2021 --\n")
print(round(cor(d[d$month != "2021-02", cvars]), 3))

hdr("3. THE TREND PROBLEM: how much of each series is just time?")
tr <- do.call(rbind, lapply(setdiff(cvars, "t"), function(v) {
  m <- lm(d[[v]] ~ d$t)
  data.frame(variable = v, cor_with_t = cor(d[[v]], d$t),
             r2_on_trend = summary(m)$r.squared,
             slope_per_year = 12 * coef(m)[2], row.names = NULL)
}))
print(tr, digits = 4); wtab(tr, "t_trend_content.csv")
cat("\nNOTE: total_capacity_mw is ~collinear with calendar time. Any coefficient\n",
    "on capacity in a LEVELS regression is not separable from a linear time\n",
    "trend without an explicit trend control. Tested in 03/06.\n")

hdr("4. SEASONALITY: month-of-year profile")
seas <- aggregate(cbind(avg_dam_price, avg_load_mw, peak_load_mw,
                        henry_hub_price, util_peak) ~ moy, d, mean)
seas_med <- aggregate(avg_dam_price ~ moy, d, median)
names(seas_med)[2] <- "median_price"
seas <- merge(seas, seas_med, by = "moy")
seas$mean_price_exFeb21 <- aggregate(avg_dam_price ~ moy,
                                     d[d$month != "2021-02", ], mean)[, 2]
print(seas, digits = 5); wtab(seas, "t_seasonality.csv")
cat("\nKruskal-Wallis test of month-of-year differences in price:\n")
print(kruskal.test(avg_dam_price ~ moy_f, data = d))
cat("F-test, price ~ factor(month), full sample:\n")
print(anova(lm(avg_dam_price ~ moy_f, d))[1, ])
cat("F-test, log(price) ~ factor(month), full sample:\n")
print(anova(lm(ln_price ~ moy_f, d))[1, ])

hdr("5. YEARLY SUMMARY")
yr <- aggregate(cbind(avg_dam_price, avg_load_mw, peak_load_mw,
                      total_capacity_mw, henry_hub_price, vre_share,
                      util_peak) ~ year, d, mean)
yr$median_price <- aggregate(avg_dam_price ~ year, d, median)[, 2]
print(yr, digits = 5); wtab(yr, "t_yearly.csv")

hdr("6. PRICE BEHAVIOUR IN CONDITIONAL BINS")
bin_report <- function(var, label, k = 4) {
  g <- cut(d[[var]], breaks = quantile(d[[var]], seq(0, 1, length.out = k + 1)),
           include.lowest = TRUE, labels = paste0("Q", 1:k))
  out <- data.frame(
    driver = label, bin = levels(g),
    n = as.vector(table(g)),
    mean_price   = tapply(d$avg_dam_price, g, mean),
    median_price = tapply(d$avg_dam_price, g, median),
    max_price    = tapply(d$avg_dam_price, g, max),
    mean_exFeb21 = tapply(d$avg_dam_price[d$month != "2021-02"],
                          g[d$month != "2021-02"], mean),
    row.names = NULL)
  out
}
B <- rbind(
  bin_report("avg_load_mw",     "avg load"),
  bin_report("peak_load_mw",    "peak load"),
  bin_report("henry_hub_price", "Henry Hub"),
  bin_report("util_peak",       "peak/capacity ratio"),
  bin_report("vre_share",       "VRE capacity share"),
  bin_report("storage_share",   "storage capacity share"),
  bin_report("total_capacity_mw","total capacity"))
print(B, digits = 5); wtab(B, "t_conditional_bins.csv")

cat("\n-- 2x2: high/low load x high/low gas (medians split), mean price --\n")
hl <- d$avg_load_mw > median(d$avg_load_mw)
hg <- d$henry_hub_price > median(d$henry_hub_price)
tb <- tapply(d$avg_dam_price, list(load = ifelse(hl,"high load","low load"),
                                   gas = ifelse(hg,"high gas","low gas")), mean)
print(round(tb, 1))
cat("\nsame, excluding Feb-2021:\n")
k <- d$month != "2021-02"
print(round(tapply(d$avg_dam_price[k],
                   list(load = ifelse(hl[k],"high load","low load"),
                        gas  = ifelse(hg[k],"high gas","low gas")), mean), 1))
cat("\nsame, MEDIAN price:\n")
print(round(tapply(d$avg_dam_price, list(load = ifelse(hl,"high load","low load"),
                                         gas = ifelse(hg,"high gas","low gas")),
                   median), 1))

hdr("7. RENEWABLE PENETRATION AND PRICE (conditioning on gas and load)")
cat("VRE share rose from", round(100*min(d$vre_share),1), "% to",
    round(100*max(d$vre_share),1), "% of nameplate capacity.\n")
cat("Storage share rose from", round(100*min(d$storage_share),2), "% to",
    round(100*max(d$storage_share),2), "%.\n\n")
cat("Raw cor(vre_share, price):", round(cor(d$vre_share, d$avg_dam_price),3),
    " | ex-Feb21:", round(cor(d$vre_share[k], d$avg_dam_price[k]),3), "\n")
cat("Partial: residualise ln(price) and vre_share on ln(load) and ln(HH):\n")
r1 <- residuals(lm(ln_price ~ ln_load + ln_hh, d))
r2 <- residuals(lm(vre_share ~ ln_load + ln_hh, d))
cat("  partial cor (full sample):", round(cor(r1, r2), 3), "\n")
r1k <- residuals(lm(ln_price ~ ln_load + ln_hh, d[k, ]))
r2k <- residuals(lm(vre_share ~ ln_load + ln_hh, d[k, ]))
cat("  partial cor (ex-Feb21)  :", round(cor(r1k, r2k), 3), "\n")

hdr("8. ROLLING STATISTICS (12-month windows)")
roll <- data.frame(
  month = d$month,
  roll_mean_price   = rollapply(d$avg_dam_price, 12, mean, fill = NA, align = "right"),
  roll_med_price    = rollapply(d$avg_dam_price, 12, median, fill = NA, align = "right"),
  roll_sd_price     = rollapply(d$avg_dam_price, 12, sd, fill = NA, align = "right"),
  roll_cor_p_hh     = rollapply(seq_len(nrow(d)), 12,
                                function(i) cor(d$avg_dam_price[i], d$henry_hub_price[i]),
                                fill = NA, align = "right"),
  roll_cor_p_load   = rollapply(seq_len(nrow(d)), 12,
                                function(i) cor(d$avg_dam_price[i], d$avg_load_mw[i]),
                                fill = NA, align = "right"),
  roll_implied_hr   = rollapply(seq_len(nrow(d)), 12,
                                function(i) median(d$avg_dam_price[i] / d$henry_hub_price[i]),
                                fill = NA, align = "right"))
print(roll[!is.na(roll$roll_mean_price), ], digits = 4, row.names = FALSE)
wtab(roll, "t_rolling.csv")
cat("\nThe last column is a median monthly implied heat rate (MMBtu/MWh).\n",
    "A gas-marginal market should sit near 7-11 MMBtu/MWh.\n")

hdr("9. IMPLIED HEAT RATE BY MONTH (price / Henry Hub)")
d$ihr <- d$avg_dam_price / d$henry_hub_price
print(summary(d$ihr))
cat("\nmonths with implied heat rate > 20 (scarcity rent present):\n")
print(d[d$ihr > 20, c("month","avg_dam_price","henry_hub_price","ihr",
                      "peak_load_mw","util_peak")], row.names = FALSE, digits = 4)
cat("\nmonths with implied heat rate < 7 (below plausible gas cost):\n")
print(d[d$ihr < 7, c("month","avg_dam_price","henry_hub_price","ihr")],
      row.names = FALSE, digits = 4)

hdr("10. STATIONARITY / UNIT ROOTS")
ur <- function(v, label) {
  x <- d[[v]]
  a <- suppressWarnings(adf.test(x))
  k <- suppressWarnings(kpss.test(x, null = "Level"))
  kt<- suppressWarnings(kpss.test(x, null = "Trend"))
  ad<- suppressWarnings(adf.test(diff(x)))
  data.frame(variable = label,
             adf_p = a$p.value, kpss_level_p = k$p.value,
             kpss_trend_p = kt$p.value, adf_p_diff = ad$p.value,
             row.names = NULL)
}
U <- do.call(rbind, list(
  ur("avg_dam_price","price"), ur("ln_price","ln price"),
  ur("avg_load_mw","avg load"), ur("peak_load_mw","peak load"),
  ur("total_capacity_mw","capacity"), ur("henry_hub_price","Henry Hub"),
  ur("util_peak","peak/cap ratio"), ur("vre_share","VRE share")))
print(U, digits = 4); wtab(U, "t_unitroot.csv")
cat("\nNOTE: adf.test/kpss.test p-values are clipped at the table bounds.\n",
    "n=90 gives these tests low power; treat as indicative.\n")

hdr("11. SERIAL CORRELATION IN THE RAW SERIES")
for (v in c("avg_dam_price","ln_price","avg_load_mw","henry_hub_price")) {
  cat("\n--", v, "-- first 12 autocorrelations:\n")
  print(round(acf(d[[v]], lag.max = 12, plot = FALSE)$acf[-1], 3))
}

sink()
cat("\nwrote output/02_eda.txt\n")
