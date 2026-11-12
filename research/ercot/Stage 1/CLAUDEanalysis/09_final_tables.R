# =============================================================================
# 09_final_tables.R -- master model inventory and economic-magnitude translation
# =============================================================================
source("00_setup.R")
REG <- readRDS("output/registry.rds")
dh  <- readRDS("output/dh_full.rds")
# Scarcity flag: months with 20+ hours above $500/MWh (built in 07 from the raw
# hourly file). It is derived from the price outcome, so it is descriptive.
dh$scarcity <- dh$hrs_gt500 >= 20
sink("output/09_final.txt", split = TRUE)
hdr <- function(x) cat("\n\n########## ", x, " ##########\n", sep = "")

# Add the models built outside 03_models.R so the inventory is complete.
extra <- list(
  MED1 = list(label = "Median hourly price ~ tightness + ln HH",
              m = lm(ln_med ~ util_peak + ln_hh, dh), sample = "FULL",
              data = dh, note = "preferred normal-price model"),
  MED2 = list(label = "Median hourly price ~ firm headroom + ln HH",
              m = lm(ln_med ~ I(firm_slack_mw/1000) + ln_hh, dh),
              sample = "FULL", data = dh, note = ""),
  RENT1= list(label = "Scarcity premium ln(mean/median) ~ tightness + ln HH",
              m = lm(ln_rent_ratio ~ util_peak + ln_hh, dh), sample = "FULL",
              data = dh, note = "scarcity component"),
  RENT2= list(label = "Scarcity premium ~ firm headroom + ln HH",
              m = lm(ln_rent_ratio ~ I(firm_slack_mw/1000) + ln_hh, dh),
              sample = "FULL", data = dh, note = "scarcity component"),
  SCAR1= list(label = "ln mean price ~ tightness + ln HH + scarcity dummy",
              m = lm(ln_price ~ util_peak + ln_hh + scarcity, dh),
              sample = "FULL", data = dh,
              note = "dummy is outcome-derived; descriptive only"),
  SCAR2= list(label = "ln mean price ~ tightness x scarcity + ln HH",
              m = lm(ln_price ~ util_peak * scarcity + ln_hh, dh),
              sample = "FULL", data = dh,
              note = "dummy is outcome-derived; descriptive only"))
ALL <- c(REG, extra)

hdr("1. MASTER MODEL INVENTORY")
key_terms <- function(m, k = 4) {
  s <- summary(m)$coefficients
  s <- s[rownames(s) != "(Intercept)", , drop = FALSE]
  o <- order(-abs(s[, 3]))[seq_len(min(k, nrow(s)))]
  paste(sprintf("%s=%.4g(p=%.3g)", rownames(s)[o], s[o, 1], s[o, 4]),
        collapse = "; ")
}
concern <- function(m) {
  w <- character(0)
  v <- tryCatch({vv <- vif(m); if (is.matrix(vv)) max(vv[,3]^2) else max(vv)},
                error = function(e) NA)
  if (!is.na(v) && v > 10) w <- c(w, sprintf("VIF %.0f", v))
  if (max(cooks.distance(m), na.rm = TRUE) > 0.5)
    w <- c(w, sprintf("Cook %.2f", max(cooks.distance(m))))
  bp <- tryCatch(bptest(m)$p.value, error = function(e) NA)
  if (!is.na(bp) && bp < 0.05) w <- c(w, "heterosk.")
  bg <- tryCatch(bgtest(m, order = 2)$p.value, error = function(e) NA)
  if (!is.na(bg) && bg < 0.05) w <- c(w, "serial corr.")
  rs <- tryCatch(resettest(m, power = 2:3, type = "fitted")$p.value,
                 error = function(e) NA)
  if (!is.na(rs) && rs < 0.05) w <- c(w, "RESET fails")
  if (!length(w)) "none material" else paste(w, collapse = "; ")
}
INV <- do.call(rbind, lapply(names(ALL), function(id) {
  z <- ALL[[id]]; s <- summary(z$m)
  data.frame(id = id, specification = z$label, sample = z$sample,
             n = length(residuals(z$m)), r2 = round(s$r.squared, 4),
             adj_r2 = round(s$adj.r.squared, 4),
             key_coefficients = key_terms(z$m),
             diagnostic_concerns = concern(z$m),
             note = z$note, row.names = NULL)
}))
print(INV, row.names = FALSE)
wtab(INV, "t_master_model_inventory.csv")

hdr("2. ECONOMIC MAGNITUDES AT SAMPLE MEANS")
bar <- list(price = mean(d$avg_dam_price), med = mean(dh$med_price),
            load = mean(d$avg_load_mw), peak = mean(d$peak_load_mw),
            cap = mean(d$total_capacity_mw), hh = mean(d$henry_hub_price),
            util = mean(d$util_peak), firm = mean(d$firm_slack_mw))
cat("Sample means: mean price $", round(bar$price,2),
    "/MWh, median-hour price $", round(bar$med,2),
    "/MWh, avg load ", round(bar$load), " MW, peak load ", round(bar$peak),
    " MW,\n  nameplate ", round(bar$cap), " MW, Henry Hub $",
    round(bar$hh,2), "/MMBtu, peak/cap ", round(bar$util,3),
    ", firm headroom ", round(bar$firm), " MW\n", sep = "")
cat("Because the mean price is inflated by Feb-2021, magnitudes below are also\n",
    "reported at the sample MEDIAN price of $", round(median(d$avg_dam_price),2),
    "/MWh.\n", sep = "")
pmed <- median(d$avg_dam_price)

E <- function(desc, model_id, expr_pct, at_price = pmed) {
  data.frame(effect = desc, model = model_id,
             pct_change = expr_pct,
             dollars_at_median_price = round(at_price * expr_pct / 100, 2),
             row.names = NULL)
}
b_F  <- coef(REG$F_FULL$m); b_G1 <- coef(REG$G1L_FULL$m)
b_G4 <- coef(REG$G4L_FULL$m); b_M <- coef(extra$MED1$m)
b_M4 <- coef(extra$MED2$m);  b_R4 <- coef(extra$RENT2$m)

MAG <- rbind(
  E("+1,000 MW average load (log-log elasticity 2.01)", "F_FULL",
    round(100 * (exp(b_F["ln_load"] * log((bar$load+1000)/bar$load)) - 1), 2)),
  E("+1,000 MW nameplate capacity (log-log elasticity -1.69)", "F_FULL",
    round(100 * (exp(b_F["ln_cap"] * log((bar$cap+1000)/bar$cap)) - 1), 2)),
  E("+$1/MMBtu Henry Hub, from the mean of $3.35", "F_FULL",
    round(100 * (exp(b_F["ln_hh"] * log((bar$hh+1)/bar$hh)) - 1), 2)),
  E("+1,000 MW peak load, holding capacity fixed", "G1L_FULL",
    round(100 * (exp(b_G1["util_peak"] * (1000/bar$cap)) - 1), 2)),
  E("+1,000 MW nameplate capacity, holding peak load fixed", "G1L_FULL",
    round(100 * (exp(b_G1["util_peak"] *
      (bar$peak/(bar$cap+1000) - bar$util)) - 1), 2)),
  E("+1,000 MW dispatchable (firm) capacity", "G4L_FULL",
    round(100 * (exp(b_G4[2] * 1) - 1), 2)),
  E("+1,000 MW peak load (firm headroom falls 1 GW)", "G4L_FULL",
    round(100 * (exp(-b_G4[2] * 1) - 1), 2)),
  E("+$1/MMBtu Henry Hub, from the mean of $3.35", "G4L_FULL",
    round(100 * (exp(b_G4["ln_hh"] * log((bar$hh+1)/bar$hh)) - 1), 2)),
  E("+1,000 MW dispatchable capacity -- MEDIAN-hour price", "MED2",
    round(100 * (exp(b_M4[2] * 1) - 1), 2), mean(dh$med_price)),
  E("+$1/MMBtu Henry Hub -- MEDIAN-hour price", "MED2",
    round(100 * (exp(b_M4["ln_hh"] * log((bar$hh+1)/bar$hh)) - 1), 2),
    mean(dh$med_price)),
  E("+1,000 MW dispatchable capacity -- SCARCITY PREMIUM", "RENT2",
    round(100 * (exp(b_R4[2] * 1) - 1), 2), NA))
print(MAG, row.names = FALSE)
wtab(MAG, "t_economic_magnitudes.csv")

cat("\n-- renewable capacity share --\n")
h1 <- coef(REG$H1_NORMAL$m)["vre_share"]
cat("H1 (ln price ~ ln load + ln HH + VRE share), price<=200 sample:\n")
cat("  +1 percentage point of VRE capacity share =>",
    round(100 * (exp(h1 * 0.01) - 1), 2), "% lower monthly mean price\n")
h2 <- coef(REG$H2_NORMAL$m)
cat("H2 adds storage share: VRE coefficient becomes", round(h2["vre_share"],3),
    "(p =", round(summary(REG$H2_NORMAL$m)$coefficients["vre_share",4],3), ")",
    "and storage share", round(h2["storage_share"],3),
    "(p =", round(summary(REG$H2_NORMAL$m)$coefficients["storage_share",4],4), ")\n")
cat("  +1pp storage share =>", round(100*(exp(h2["storage_share"]*0.01)-1),2),
    "% lower price -- BUT storage share is 0.90 correlated with a time trend\n")
i3 <- coef(REG$I3_NORMAL$m)["vre_share_c"]
cat("I3 (conditioning on tightness instead of load+capacity): VRE coefficient",
    "flips to", round(i3, 3), "\n")
cat("=> the sign of the renewable-share coefficient is NOT identified in this",
    "dataset.\n")

cat("\n-- first-difference magnitudes, for comparison --\n")
be <- coef(REG$E_prior$m)
cat("E_prior d_gas_mw =", round(be["d_gas_mw"], 5),
    "$/MWh per MW => $", round(-be["d_gas_mw"]*1000, 1),
    "/MWh per +1 GW of gas capacity added IN A SINGLE MONTH.\n", sep = "")
cat("Monthly gas-capacity changes actually observed: sd =",
    round(sd(d$d_gas_mw, na.rm = TRUE), 1), " MW, max =",
    round(max(abs(d$d_gas_mw), na.rm = TRUE), 1), " MW.\n")
cat("So the fitted contribution of d_gas_mw to d_price has sd = $",
    round(abs(be["d_gas_mw"]) * sd(d$d_gas_mw, na.rm = TRUE), 2),
    "/MWh, against a d_price sd of $",
    round(sd(d$d_price[abs(d$d_price) < 200], na.rm = TRUE), 1), "/MWh.\n", sep = "")
cat("d_coal_mw is non-zero in only",
    sum(d$d_coal_mw != 0, na.rm = TRUE), "of", sum(!is.na(d$d_coal_mw)),
    "months:", paste(d$month[which(d$d_coal_mw != 0)], collapse = ", "), "\n")
cat("=> its 'coefficient' is estimated from 3 events and is not an economic\n",
    "   elasticity. Same caution applies, less severely, to d_gas_mw.\n")

hdr("3. CANDIDATE PREFERRED MODELS, HEAD TO HEAD")
cand <- c("A_NORMAL","F_FULL","G1L_FULL","G4L_FULL","J5_FULL","MED1","MED2",
          "SCAR1","E_prior","E_log")
HH <- do.call(rbind, lapply(cand, function(id) {
  z <- ALL[[id]]; m <- z$m; s <- summary(m)
  data.frame(id = id, spec = z$label, sample = z$sample,
             n = length(residuals(m)), adj_r2 = round(s$adj.r.squared, 3),
             uses_all_90 = length(residuals(m)) == 90,
             max_cook = round(max(cooks.distance(m)), 2),
             bp_p = round(tryCatch(bptest(m)$p.value, error=function(e) NA), 3),
             bg2_p = round(tryCatch(bgtest(m, order=2)$p.value, error=function(e) NA), 3),
             reset_p = round(tryCatch(resettest(m, power=2:3, type="fitted")$p.value,
                                      error=function(e) NA), 3),
             max_vif = round(tryCatch({v<-vif(m); if(is.matrix(v)) max(v[,3]^2) else max(v)},
                                      error=function(e) NA), 1),
             row.names = NULL)
}))
print(HH, row.names = FALSE)
wtab(HH, "t_head_to_head.csv")

hdr("4. OUT-OF-SAMPLE / PSEUDO-FORECAST CHECK")
cat("Expanding-window one-step-ahead forecasts from month 37 onward.\n",
    "Errors are reported on the DOLLAR scale for all models (log models are\n",
    "retransformed with a Duan smearing factor), so they are comparable.\n")
oos <- function(f, dat, logdep = FALSE, label) {
  e <- c(); a <- c()
  for (i in 37:nrow(dat)) {
    tr <- dat[1:(i-1), ]; te <- dat[i, , drop = FALSE]
    m <- lm(f, tr)
    if (logdep) {
      sm <- mean(exp(residuals(m)))
      p <- exp(predict(m, te)) * sm
    } else p <- predict(m, te)
    e <- c(e, dat$avg_dam_price[i] - p); a <- c(a, dat$avg_dam_price[i])
  }
  data.frame(model = label, n_fc = length(e),
             MAE = mean(abs(e)), RMSE = sqrt(mean(e^2)),
             MAE_exUri = mean(abs(e[abs(e) < 500])),
             median_AE = median(abs(e)),
             MAPE = 100 * mean(abs(e / a)), row.names = NULL)
}
O <- rbind(
  oos(avg_dam_price ~ avg_load_mw + total_capacity_mw + henry_hub_price, d,
      FALSE, "A levels"),
  oos(ln_price ~ ln_load + ln_cap + ln_hh, d, TRUE, "F log-log"),
  oos(ln_price ~ util_peak + ln_hh, d, TRUE, "G1L tightness"),
  oos(ln_price ~ I(firm_slack_mw/1000) + ln_hh, d, TRUE, "G4L firm headroom"),
  oos(avg_dam_price ~ henry_hub_price, d, FALSE, "gas price only"),
  oos(ln_price ~ ln_hh, d, TRUE, "log gas price only"))
print(O, digits = 4, row.names = FALSE)
wtab(O, "t_oos.csv")
cat("\nNote: the first forecast month is", d$month[37],
    "-- Feb-2021 sits in the TRAINING\n  window, never the forecast window.",
    "MAE_exUri would drop any forecast error\n  above $500/MWh; it equals MAE",
    "here, i.e. no model missed any forecast month by\n  more than $500/MWh.\n")

sink()
cat("\nwrote output/09_final.txt\n")
