# =============================================================================
# 07_scarcity_decomposition.R
#   The monthly MEAN DAM price is the sum of two economically distinct objects:
#     (1) the ordinary marginal-cost price that prevails in the median hour;
#     (2) scarcity rent earned in a handful of tight hours.
#   Both are recoverable from the raw ERCOT hourly data already in this repo.
#   This script asks which fundamentals explain which component.
#   NOTE: the components below are alternative AGGREGATIONS of the same DAM
#   price data used in Stage 1. No new data source is introduced.
# =============================================================================
source("00_setup.R")
sink("output/07_scarcity.txt", split = TRUE)
hdr <- function(x) cat("\n\n########## ", x, " ##########\n", sep = "")

h  <- read.csv("output/tables/t_hourly_price_stats.csv")
dh <- merge(d, h[, c("month","mean","median","sd","p95","max","hrs_neg",
                     "hrs_gt100","hrs_gt500","hrs_gt1000",
                     "share_top1pct_of_sum")], by = "month")
dh <- dh[order(dh$date), ]
stopifnot(max(abs(dh$mean - dh$avg_dam_price)) < 1e-8)

dh$med_price     <- dh$median
dh$ln_med        <- log(dh$med_price)
dh$scarcity_rent <- dh$avg_dam_price - dh$med_price     # $/MWh, mean minus median
dh$rent_ratio    <- dh$avg_dam_price / dh$med_price
dh$ln_rent_ratio <- log(dh$rent_ratio)
dh$vol_ratio     <- dh$sd / dh$med_price

hdr("1. DECOMPOSITION OF THE MONTHLY MEAN PRICE")
dec <- dh[, c("month","avg_dam_price","med_price","scarcity_rent","rent_ratio",
              "hrs_gt500","hrs_gt1000","share_top1pct_of_sum")]
dec$rent_share_of_mean <- dec$scarcity_rent / dec$avg_dam_price
print(head(dec[order(-dec$scarcity_rent), ], 15), row.names = FALSE, digits = 4)
wtab(dec, "t_price_decomposition.csv")
cat("\nAcross the 90 months the median hour accounts for a median of",
    round(100 * median(dec$med_price / dec$avg_dam_price), 1),
    "% of the monthly mean.\n")
cat("Scarcity rent (mean - median) is >50% of the mean in",
    sum(dec$rent_share_of_mean > 0.5), "months;\n")
cat("it is >90% of the mean in", sum(dec$rent_share_of_mean > 0.9), "months.\n")
cat("Sum of scarcity rent over the sample:", round(sum(dec$scarcity_rent), 0),
    "$/MWh-months, of which Feb-2021 alone is",
    round(100 * dec$scarcity_rent[dec$month == "2021-02"] /
          sum(dec$scarcity_rent), 1), "%\n")

hdr("2. WHAT EXPLAINS THE MEDIAN (ORDINARY) PRICE?")
m_med  <- lm(ln_med ~ util_peak + ln_hh, dh)
m_med2 <- lm(ln_med ~ ln_load + ln_cap + ln_hh, dh)
m_med3 <- lm(ln_med ~ I(firm_slack_mw/1000) + ln_hh, dh)
m_med4 <- lm(ln_med ~ util_peak + ln_hh + vre_share, dh)
for (nm in c("m_med","m_med2","m_med3","m_med4")) {
  cat("\n--", nm, "--\n"); print(summary(get(nm)))
}
cat("\nDiagnostics for the median-price models:\n")
print(rbind(diag_tab("median ~ util_peak + lnHH", m_med),
            diag_tab("median ~ lnload+lncap+lnHH", m_med2),
            diag_tab("median ~ firm headroom + lnHH", m_med3),
            diag_tab("median ~ util_peak+lnHH+VRE", m_med4)),
      digits = 3, row.names = FALSE)
cat("\nHC3 inference, preferred median-price model:\n")
print(robust_tab(m_med), digits = 4, row.names = FALSE)

hdr("3. WHAT EXPLAINS THE SCARCITY COMPONENT?")
cat("
Modelled as log(mean/median): the multiplicative scarcity premium. This is a
pure tail object -- it is 1.0 in a month with no scarcity hours.
")
m_r1 <- lm(ln_rent_ratio ~ util_peak + ln_hh, dh)
m_r2 <- lm(ln_rent_ratio ~ I(firm_slack_mw/1000) + ln_hh, dh)
m_r3 <- lm(ln_rent_ratio ~ util_peak + ln_hh + vre_share + storage_share, dh)
m_r4 <- lm(ln_rent_ratio ~ util_peak + I(firm_slack_mw/1000) + ln_hh, dh)
for (nm in c("m_r1","m_r2","m_r3","m_r4")) {
  cat("\n--", nm, "--\n"); print(summary(get(nm)))
}
cat("\nHC3 inference on the preferred scarcity model:\n")
print(robust_tab(m_r2), digits = 4, row.names = FALSE)

hdr("4. COUNT MODEL FOR SCARCITY HOURS")
cat("
Number of hours above $500/MWh per month, negative binomial. This is the
variable a queue-attrition study ultimately cares about: how often does the
market run out of headroom?
")
nb <- MASS::glm.nb(hrs_gt500 ~ I(firm_slack_mw/1000) + ln_hh + util_peak,
                   data = dh, control = glm.control(maxit = 200))
print(summary(nb))
cat("\nIncidence-rate ratios (exp(coef)):\n")
print(round(exp(coef(nb)), 4))
cat("\nInterpretation: exp(coef on firm headroom) is the multiplicative change\n",
    "in expected scarcity hours per +1 GW of dispatchable headroom.\n")
nb2 <- MASS::glm.nb(hrs_gt100 ~ I(firm_slack_mw/1000) + ln_hh + util_peak,
                    data = dh, control = glm.control(maxit = 200))
cat("\nSame for hours above $100/MWh:\n"); print(summary(nb2))
print(round(exp(coef(nb2)), 4))

hdr("5. SIDE-BY-SIDE: WHICH COMPONENT DRIVES WHICH RESULT?")
cmp <- data.frame(
  dependent = c("log(mean price)","log(median price)","log(mean/median)"),
  n = 90,
  util_peak = c(coef(lm(ln_price ~ util_peak + ln_hh, dh))["util_peak"],
                coef(m_med)["util_peak"], coef(m_r1)["util_peak"]),
  p_util = c(summary(lm(ln_price ~ util_peak + ln_hh, dh))$coefficients["util_peak",4],
             summary(m_med)$coefficients["util_peak",4],
             summary(m_r1)$coefficients["util_peak",4]),
  ln_hh = c(coef(lm(ln_price ~ util_peak + ln_hh, dh))["ln_hh"],
            coef(m_med)["ln_hh"], coef(m_r1)["ln_hh"]),
  p_hh = c(summary(lm(ln_price ~ util_peak + ln_hh, dh))$coefficients["ln_hh",4],
           summary(m_med)$coefficients["ln_hh",4],
           summary(m_r1)$coefficients["ln_hh",4]),
  r2 = c(summary(lm(ln_price ~ util_peak + ln_hh, dh))$r.squared,
         summary(m_med)$r.squared, summary(m_r1)$r.squared),
  row.names = NULL)
print(cmp, digits = 4, row.names = FALSE)
wtab(cmp, "t_decomposition_models.csv")

cat("
Same for the firm-headroom specification:
")
cmp2 <- data.frame(
  dependent = c("log(mean price)","log(median price)","log(mean/median)"),
  firm_slack_per_GW = c(coef(lm(ln_price ~ I(firm_slack_mw/1000) + ln_hh, dh))[2],
                        coef(m_med3)[2], coef(m_r2)[2]),
  p = c(summary(lm(ln_price ~ I(firm_slack_mw/1000) + ln_hh, dh))$coefficients[2,4],
        summary(m_med3)$coefficients[2,4], summary(m_r2)$coefficients[2,4]),
  ln_hh = c(coef(lm(ln_price ~ I(firm_slack_mw/1000) + ln_hh, dh))["ln_hh"],
            coef(m_med3)["ln_hh"], coef(m_r2)["ln_hh"]),
  r2 = c(summary(lm(ln_price ~ I(firm_slack_mw/1000) + ln_hh, dh))$r.squared,
         summary(m_med3)$r.squared, summary(m_r2)$r.squared),
  row.names = NULL)
print(cmp2, digits = 4, row.names = FALSE)
wtab(cmp2, "t_decomposition_models_firm.csv")

hdr("6. PRICE VOLATILITY AND NEGATIVE HOURS OVER TIME")
yr <- aggregate(cbind(hrs_neg, hrs_gt100, hrs_gt500, hrs_gt1000) ~ year, dh, sum)
yr$months <- as.vector(table(dh$year))
yr$mean_median_price <- aggregate(med_price ~ year, dh, mean)[, 2]
yr$mean_mean_price   <- aggregate(avg_dam_price ~ year, dh, mean)[, 2]
yr$vre_share         <- aggregate(vre_share ~ year, dh, mean)[, 2]
yr$storage_share     <- aggregate(storage_share ~ year, dh, mean)[, 2]
print(yr, digits = 4, row.names = FALSE)
wtab(yr, "t_yearly_hours.csv")

saveRDS(dh, "output/dh_full.rds")
sink()
cat("\nwrote output/07_scarcity.txt\n")
