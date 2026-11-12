# =============================================================================
# 03_models.R -- the full specification ladder
#   Every model is fitted on three samples so that the role of the scarcity
#   months is transparent rather than assumed:
#     FULL      all 90 months
#     EX_URI    89 months, Feb-2021 removed (the one true outlier event)
#     NORMAL    85 months, avg_dam_price <= 200 (prior work's definition)
# =============================================================================
source("00_setup.R")
sink("output/03_models.txt", split = TRUE)
hdr <- function(x) cat("\n\n########## ", x, " ##########\n", sep = "")

d_full   <- d
d_exuri  <- d[d$month != "2021-02", ]
d_normal <- d[!d$extreme_200, ]
samples  <- list(FULL = d_full, EX_URI = d_exuri, NORMAL = d_normal)

REG <- list()   # master registry of every fitted model
add <- function(id, label, formula, data, sample_lab, note = "") {
  m <- lm(formula, data = data)
  REG[[id]] <<- list(id = id, label = label, m = m, sample = sample_lab,
                     data = data, note = note)
  m
}

p_of <- function(m, term) {
  s <- summary(m)$coefficients
  if (term %in% rownames(s)) s[term, 4] else NA_real_
}
b_of <- function(m, term) {
  cf <- coef(m); if (term %in% names(cf)) unname(cf[term]) else NA_real_
}

show <- function(m, ttl) { cat("\n---", ttl, "---\n"); print(summary(m)) }

# =============================================================================
hdr("A. BASELINE LEVELS MODEL: price ~ avg load + capacity + Henry Hub")
# =============================================================================
for (s in names(samples)) {
  m <- add(paste0("A_", s), "A baseline levels",
           avg_dam_price ~ avg_load_mw + total_capacity_mw + henry_hub_price,
           samples[[s]], s)
  show(m, paste("A", s))
}
cat("\n>> VIF, baseline model (NORMAL sample):\n"); print(vif(REG$A_NORMAL$m))

cat("\n>> A-with-trend: does the negative capacity coefficient survive an\n",
    "   explicit linear time trend? (capacity r2-on-trend = 0.967)\n")
for (s in c("EX_URI","NORMAL")) {
  m <- add(paste0("A_trend_", s), "A + linear trend",
           avg_dam_price ~ avg_load_mw + total_capacity_mw + henry_hub_price + t,
           samples[[s]], s, "collinearity test vs time")
  show(m, paste("A + trend", s)); print(vif(m))
}

cat("\n>> A-without-capacity: how much does dropping capacity cost?\n")
for (s in c("EX_URI","NORMAL")) {
  m <- add(paste0("A_nocap_", s), "A without capacity",
           avg_dam_price ~ avg_load_mw + henry_hub_price, samples[[s]], s)
  show(m, paste("A no-cap", s))
}

# =============================================================================
hdr("B. PEAK-DEMAND VERSION")
# =============================================================================
for (s in names(samples)) {
  m <- add(paste0("B_", s), "B peak load levels",
           avg_dam_price ~ peak_load_mw + total_capacity_mw + henry_hub_price,
           samples[[s]], s)
  show(m, paste("B", s))
}

# =============================================================================
hdr("C. AVERAGE + PEAK LOAD TOGETHER")
# =============================================================================
for (s in c("EX_URI","NORMAL")) {
  m <- add(paste0("C_", s), "C avg + peak load",
           avg_dam_price ~ avg_load_mw + peak_load_mw + total_capacity_mw +
             henry_hub_price, samples[[s]], s)
  show(m, paste("C", s)); print(vif(m))
}
cat("\ncor(avg_load, peak_load) =", cor(d$avg_load_mw, d$peak_load_mw), "\n")
cat("Load factor (avg/peak) as a separate 'peakiness' regressor instead:\n")
for (s in c("EX_URI","NORMAL")) {
  m <- add(paste0("C2_", s), "C2 avg load + load factor",
           avg_dam_price ~ avg_load_mw + load_factor + total_capacity_mw +
             henry_hub_price, samples[[s]], s)
  show(m, paste("C2", s)); print(vif(m))
}

# =============================================================================
hdr("D. TECHNOLOGY-SPECIFIC CAPACITY MODEL (levels)")
# =============================================================================
# nuclear_mw is constant -> dropped mechanically by lm(); we drop it explicitly.
for (s in c("EX_URI","NORMAL")) {
  m <- add(paste0("D_", s), "D technology levels",
           avg_dam_price ~ avg_load_mw + gas_mw + coal_mw + wind_mw + solar_mw +
             storage_mw + henry_hub_price, samples[[s]], s,
           "severe multicollinearity")
  show(m, paste("D", s)); cat("VIF:\n"); print(vif(m))
}
cat("\n>> Condition number of the technology design matrix (NORMAL):\n")
X <- model.matrix(REG$D_NORMAL$m)
sv <- svd(scale(X[, -1]))$d
cat("condition index =", max(sv) / min(sv), "\n")

cat("\n>> Capacity-SHARE version (shares sum to 1 -> one must be dropped)\n")
for (s in c("NORMAL")) {
  m <- add(paste0("D_share_", s), "D technology shares",
           avg_dam_price ~ avg_load_mw + total_capacity_mw + gas_share +
             coal_share + vre_share + storage_share + henry_hub_price,
           samples[[s]], s, "shares are near-perfectly collinear")
  show(m, paste("D shares", s)); cat("VIF:\n"); print(vif(m))
}

# =============================================================================
hdr("F. LOG SPECIFICATIONS")
# =============================================================================
# log-log is the natural functional form: price is right-skewed and bounded
# below by ~0; elasticities are the economically meaningful objects.
for (s in names(samples)) {
  m <- add(paste0("F_", s), "F log-log baseline",
           ln_price ~ ln_load + ln_cap + ln_hh, samples[[s]], s)
  show(m, paste("F log-log", s))
}
for (s in c("FULL","EX_URI","NORMAL")) {
  m <- add(paste0("Fpk_", s), "F log-log peak",
           ln_price ~ ln_peak + ln_cap + ln_hh, samples[[s]], s)
  show(m, paste("F log-log peak", s))
}
cat("\n>> log-log + trend (again testing capacity vs time):\n")
m <- add("F_trend_FULL", "F log-log + trend",
         ln_price ~ ln_load + ln_cap + ln_hh + t, d_full, "FULL")
show(m, "F log-log + trend FULL"); print(vif(m))

cat("\n>> Box-Cox evidence on the price transform (EX_URI sample):\n")
bc <- MASS::boxcox(lm(avg_dam_price ~ avg_load_mw + total_capacity_mw +
                        henry_hub_price, d_exuri), plotit = FALSE,
                   lambda = seq(-1, 1.5, 0.02))
cat("Box-Cox lambda-hat =", round(bc$x[which.max(bc$y)], 3),
    " (0 = log, 1 = levels)\n")
bc2 <- MASS::boxcox(lm(avg_dam_price ~ avg_load_mw + total_capacity_mw +
                         henry_hub_price, d_normal), plotit = FALSE,
                    lambda = seq(-1, 1.5, 0.02))
cat("Box-Cox lambda-hat, NORMAL sample =",
    round(bc2$x[which.max(bc2$y)], 3), "\n")

# =============================================================================
hdr("G. CAPACITY ADEQUACY / TIGHTNESS SPECIFICATIONS")
# =============================================================================
cat("
Economic interpretation of the tightness variables
--------------------------------------------------
util_peak   = peak_load_mw / total_capacity_mw
              Share of NAMEPLATE fleet needed at the monthly system peak.
              Higher = less headroom = steeper part of the supply stack.
              Weakness: nameplate treats 1 MW of solar as 1 MW of gas.
slack_mw    = total_capacity_mw - peak_load_mw
              Nameplate headroom in MW. Same weakness, in absolute units.
firm_slack  = (coal+gas+nuclear) - peak_load_mw
              Headroom measured against DISPATCHABLE capacity only. This is the
              closest object in this dataset to a physical reserve margin, and
              it is the only tightness measure that is not a time trend.
")
cat("\nfirm_slack_mw summary:\n"); print(summary(d$firm_slack_mw))
cat("tightest 6 months by firm_slack_mw:\n")
print(head(d[order(d$firm_slack_mw), c("month","peak_load_mw","thermal_mw",
                                       "firm_slack_mw","avg_dam_price")], 6),
      row.names = FALSE)
cat("cor(firm_slack_mw, t) =", cor(d$firm_slack_mw, d$t), "\n")
cat("cor(util_peak, t)     =", cor(d$util_peak, d$t), "\n\n")

for (s in names(samples)) {
  m <- add(paste0("G1_", s), "G1 peak/capacity ratio",
           avg_dam_price ~ util_peak + henry_hub_price, samples[[s]], s)
  show(m, paste("G1 util_peak", s))
}
for (s in c("EX_URI","NORMAL")) {
  m <- add(paste0("G2_", s), "G2 avg/capacity ratio",
           avg_dam_price ~ util_avg + henry_hub_price, samples[[s]], s)
  show(m, paste("G2 util_avg", s))
  m <- add(paste0("G3_", s), "G3 nameplate slack (GW)",
           avg_dam_price ~ slack_gw + henry_hub_price, samples[[s]], s)
  show(m, paste("G3 slack", s))
  m <- add(paste0("G4_", s), "G4 firm (thermal) headroom",
           avg_dam_price ~ I(firm_slack_mw/1000) + henry_hub_price,
           samples[[s]], s)
  show(m, paste("G4 firm slack", s))
}
cat("\n>> log-log tightness model (preferred functional form):\n")
for (s in names(samples)) {
  m <- add(paste0("G1L_", s), "G1L log price ~ util_peak + ln HH",
           ln_price ~ util_peak + ln_hh, samples[[s]], s)
  show(m, paste("G1L", s))
}
for (s in names(samples)) {
  m <- add(paste0("G4L_", s), "G4L log price ~ firm headroom + ln HH",
           ln_price ~ I(firm_slack_mw/1000) + ln_hh, samples[[s]], s)
  show(m, paste("G4L", s))
}

# =============================================================================
hdr("H. RENEWABLE / STORAGE PENETRATION")
# =============================================================================
for (s in c("EX_URI","NORMAL")) {
  m <- add(paste0("H1_", s), "H1 + VRE share",
           ln_price ~ ln_load + ln_hh + vre_share, samples[[s]], s)
  show(m, paste("H1", s)); print(vif(m))
  m <- add(paste0("H2_", s), "H2 + VRE and storage shares",
           ln_price ~ ln_load + ln_hh + vre_share + storage_share,
           samples[[s]], s)
  show(m, paste("H2", s)); print(vif(m))
  m <- add(paste0("H3_", s), "H3 VRE share + trend (identification test)",
           ln_price ~ ln_load + ln_hh + vre_share + t, samples[[s]], s,
           "vre_share vs trend")
  show(m, paste("H3", s)); print(vif(m))
}
cat("\ncor(vre_share, t) =", cor(d$vre_share, d$t),
    " | cor(storage_share, t) =", cor(d$storage_share, d$t), "\n")

# =============================================================================
hdr("I. ECONOMICALLY MOTIVATED INTERACTIONS")
# =============================================================================
cat("
Rationale for the three interactions tested (and only these three):
 1. util_peak x ln(HH): when the stack is tight the marginal unit is a
    low-efficiency peaker, so a given gas price passes through at a HIGHER
    implied heat rate. Predicts a positive interaction.
 2. ln(load) x ln(HH): the same idea in load space.
 3. util_peak x vre_share: whether a larger VRE fleet blunts the price
    response to a tight month (capacity value of renewables).
")
dc <- within(d, {
  util_peak_c <- util_peak - mean(util_peak)
  ln_hh_c     <- ln_hh - mean(ln_hh)
  ln_load_c   <- ln_load - mean(ln_load)
  vre_share_c <- vre_share - mean(vre_share)
})
dc_ex <- dc[dc$month != "2021-02", ]
dc_no <- dc[!dc$extreme_200, ]
for (nm in c("EX_URI","NORMAL")) {
  dat <- if (nm == "EX_URI") dc_ex else dc_no
  m <- add(paste0("I1_", nm), "I1 tightness x gas",
           ln_price ~ util_peak_c * ln_hh_c, dat, nm); show(m, paste("I1", nm))
  m <- add(paste0("I2_", nm), "I2 load x gas",
           ln_price ~ ln_load_c * ln_hh_c, dat, nm); show(m, paste("I2", nm))
  m <- add(paste0("I3_", nm), "I3 tightness x VRE share",
           ln_price ~ util_peak_c * vre_share_c + ln_hh_c, dat, nm)
  show(m, paste("I3", nm))
}

# =============================================================================
hdr("J. TIME-SERIES CONTROLS: month dummies, trend, lags")
# =============================================================================
base_f <- ln_price ~ ln_load + ln_hh
for (s in c("FULL","EX_URI")) {
  dat <- samples[[s]]
  show(add(paste0("J0_", s), "J0 log baseline", base_f, dat, s),
       paste("J0", s))
  show(add(paste0("J1_", s), "J1 + month dummies",
           ln_price ~ ln_load + ln_hh + moy_f, dat, s), paste("J1", s))
  show(add(paste0("J2_", s), "J2 + trend",
           ln_price ~ ln_load + ln_hh + t, dat, s), paste("J2", s))
  show(add(paste0("J3_", s), "J3 + lagged price",
           ln_price ~ ln_load + ln_hh + ln_price_l1, dat[-1, ], s),
       paste("J3", s))
  show(add(paste0("J4_", s), "J4 + lagged gas",
           ln_price ~ ln_load + ln_hh + ln_hh_l1, dat[-1, ], s),
       paste("J4", s))
  show(add(paste0("J5_", s), "J5 dynamic: lags of price and gas + tightness",
           ln_price ~ util_peak + ln_hh + ln_hh_l1 + ln_price_l1,
           dat[-1, ], s), paste("J5", s))
}
cat("\n>> Nested F-tests on the EX_URI sample:\n")
cat("month dummies:\n"); print(anova(REG$J0_EX_URI$m, REG$J1_EX_URI$m))
cat("trend:\n");         print(anova(REG$J0_EX_URI$m, REG$J2_EX_URI$m))

# =============================================================================
hdr("E. FIRST-DIFFERENCE MODELS")
# =============================================================================
# Re-create the prior work's corrected sample exactly, then extend it.
dd <- d
dd$prev_extreme <- c(FALSE, head(dd$extreme_200, -1))
diff_prior <- dd[!dd$extreme_200 & !dd$prev_extreme & !is.na(dd$d_price), ]
cat("prior-work first-difference sample: n =", nrow(diff_prior), "\n")
cat("months dropped:",
    paste(setdiff(dd$month[-1], diff_prior$month), collapse = ", "), "\n")

m <- add("E_prior", "E prior-work first difference",
         d_price ~ d_load + d_gas_mw + d_wind_mw + d_solar_mw + d_storage_mw +
           d_coal_mw + d_hh, diff_prior, "DIFF-NORMAL",
         "reproduction of prior specification")
show(m, "E prior-work reproduction"); cat("VIF:\n"); print(vif(m))

cat("\n>> IMPORTANT: this sample is NOT a contiguous difference series.\n",
    "   Dropping months breaks the differencing chain. Check which rows are\n",
    "   differences across a gap (i.e. d_price spans more than one month):\n")
gapchk <- diff_prior[c(FALSE, diff(as.numeric(format(diff_prior$date, "%Y")) * 12 +
                                    as.numeric(format(diff_prior$date, "%m"))) > 1), ]
print(diff_prior[, c("month")][1:5])
cat("all differences in this sample are 1-month differences by construction\n",
    "of d_price (built before subsetting), so the sample is a valid but\n",
    "unbalanced set of consecutive-month changes.\n")

cat("\n>> Parsimonious first difference: drop the technology terms that the\n",
    "   prior model could not identify, keep load, coal, gas, gas price.\n")
show(add("E_parsim", "E parsimonious first difference",
         d_price ~ d_load + d_gas_mw + d_coal_mw + d_hh, diff_prior,
         "DIFF-NORMAL"), "E parsimonious")
cat("nested F-test (renewable terms jointly zero):\n")
print(anova(REG$E_parsim$m, REG$E_prior$m))

cat("\n>> First difference in LOGS (elasticity form), same sample:\n")
show(add("E_log", "E log first difference",
         d_ln_price ~ d_ln_load + d_ln_hh + d_gas_mw + d_wind_mw + d_solar_mw +
           d_storage_mw + d_coal_mw, diff_prior, "DIFF-NORMAL"), "E log-diff")

cat("\n>> First difference on the FULL contiguous sample (no exclusions):\n")
show(add("E_full", "E first difference, all months",
         d_price ~ d_load + d_gas_mw + d_wind_mw + d_solar_mw + d_storage_mw +
           d_coal_mw + d_hh, d[-1, ], "DIFF-FULL"), "E full sample")

cat("\n>> Log first difference on the full contiguous sample:\n")
show(add("E_log_full", "E log first difference, all months",
         d_ln_price ~ d_ln_load + d_ln_hh, d[-1, ], "DIFF-FULL"),
     "E log-diff full")

cat("\n>> Log first difference, all months, + tightness change:\n")
show(add("E_log_full2", "E log first difference + d(util_peak)",
         d_ln_price ~ d_ln_load + d_ln_hh + d_util_peak, d[-1, ], "DIFF-FULL"),
     "E log-diff full + tightness")

# =============================================================================
hdr("MASTER MODEL COMPARISON TABLE")
# =============================================================================
tab <- do.call(rbind, lapply(REG, function(z)
  cbind(mod_row(z$label, z$m, z$sample, z$note), id = z$id)))
tab <- tab[, c("id","model","sample","n","k","r2","adj_r2","sigma","aic","bic","note")]
rownames(tab) <- NULL
print(tab, digits = 4)
wtab(tab, "t_model_comparison.csv")

saveRDS(REG, "output/registry.rds")
sink()
cat("\nwrote output/03_models.txt\n")
