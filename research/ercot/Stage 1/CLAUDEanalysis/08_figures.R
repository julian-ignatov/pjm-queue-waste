# =============================================================================
# 08_figures.R -- publication figures
# =============================================================================
source("00_setup.R")
suppressPackageStartupMessages({library(ggplot2); library(scales)})
REG <- readRDS("output/registry.rds")
dh  <- readRDS("output/dh_full.rds")

library(grid)
INK <- "#1b1f24"; MUTED <- "#6b7480"; GRID <- "#e3e7ec"
PAL <- c("#2f6f9f", "#c8622d", "#4a8b5c", "#8a5fa8", "#b8933c", "#9c4f5b")
theme_r <- function(base = 11) {
  theme_minimal(base_size = base) +
    theme(text            = element_text(colour = INK),
          plot.title      = element_text(face = "bold", size = base + 2.5,
                                         margin = margin(b = 3)),
          plot.subtitle   = element_text(colour = MUTED, size = base - 0.5,
                                         margin = margin(b = 10)),
          plot.caption    = element_text(colour = MUTED, size = base - 2.5,
                                         hjust = 0, margin = margin(t = 10)),
          panel.grid.minor= element_blank(),
          panel.grid.major= element_line(colour = GRID, linewidth = .35),
          axis.title      = element_text(colour = MUTED, size = base - 1),
          legend.position = "top", legend.title = element_blank(),
          legend.key.height = unit(9, "pt"),
          plot.margin     = margin(12, 14, 10, 12))
}
theme_set(theme_r())   # every plot inherits the house style
sv <- function(p, file, w = 9, h = 5.2) {
  ggsave(file.path(DIR_FIG, file), p, width = w, height = h, dpi = 190,
         bg = "white")
  cat("wrote", file, "\n")
}

EVENTS <- data.frame(
  date  = as.Date(c("2019-08-01","2021-02-01","2022-07-01","2023-08-01")),
  label = c("Aug 2019\nEEA, 8.6% reserve margin",
            "Feb 2021\nWinter Storm Uri",
            "Jul 2022\nhigh gas + high load",
            "Aug 2023\nrecord peak 85.4 GW"))

# --- 1. DAM price over time, linear and log --------------------------------
p1 <- ggplot(d, aes(date, avg_dam_price)) +
  geom_line(colour = PAL[1], linewidth = .7) +
  geom_point(data = d[d$avg_dam_price > 100, ], colour = PAL[2], size = 2) +
  geom_text(data = merge(EVENTS, d, by = "date"),
            aes(label = label), vjust = -0.4, hjust = c(0,0.9,0,0.5),
            size = 2.7, colour = MUTED, lineheight = .95) +
  scale_y_continuous(labels = dollar_format(suffix = "/MWh")) +
  scale_x_date(date_breaks = "1 year", date_labels = "%Y", expand = c(.02,0)) +
  coord_cartesian(clip = "off") +
  labs(title = "ERCOT North Hub monthly average Day-Ahead price, 2019-2026",
       subtitle = "One month, February 2021, is 5.6x the next-highest month and 27x the sample median",
       x = NULL, y = NULL,
       caption = "Source: ERCOT DAM Settlement Point Prices, HB_NORTH, hourly, averaged by month.")
sv(p1, "fig01_price_levels.png")

p2 <- ggplot(d, aes(date, avg_dam_price)) +
  geom_line(colour = PAL[1], linewidth = .7) +
  geom_point(data = d[d$avg_dam_price > 100, ], colour = PAL[2], size = 2) +
  scale_y_log10(labels = dollar_format(suffix = "/MWh"),
                breaks = c(15, 25, 50, 100, 250, 500, 1500)) +
  scale_x_date(date_breaks = "1 year", date_labels = "%Y", expand = c(.02,0)) +
  labs(title = "The same series on a logarithmic axis",
       subtitle = "On the log scale the extreme months are large but not off-scale; this is the transformation the models below use",
       x = NULL, y = NULL,
       caption = "Same data as the previous figure. Box-Cox lambda-hat for the levels model is -0.5 to -0.9 depending on sample: levels (lambda=1) is decisively rejected.")
sv(p2, "fig02_price_log.png")

# --- 3. Load over time ------------------------------------------------------
ld <- rbind(data.frame(date = d$date, mw = d$peak_load_mw, s = "Monthly peak load"),
            data.frame(date = d$date, mw = d$avg_load_mw,  s = "Monthly average load"))
p3 <- ggplot(ld, aes(date, mw / 1000, colour = s)) +
  geom_line(linewidth = .7) +
  scale_colour_manual(values = PAL[c(2,1)]) +
  scale_y_continuous(labels = label_number(suffix = " GW")) +
  scale_x_date(date_breaks = "1 year", date_labels = "%Y", expand = c(.02,0)) +
  labs(title = "ERCOT demand, 2019-2026",
       subtitle = "Peak load grew ~2.3 GW/yr and average load ~2.1 GW/yr; the summer peak sets the scarcity risk",
       x = NULL, y = NULL,
       caption = "Source: EIA API v2, hourly ERCO demand (type D), aggregated to monthly mean and monthly maximum.")
sv(p3, "fig03_load.png")

# --- 4. Capacity by technology ---------------------------------------------
tech <- c("gas_mw","coal_mw","nuclear_mw","wind_mw","solar_mw","storage_mw","other_mw")
lbl  <- c("Gas","Coal","Nuclear","Wind","Solar","Storage","Other")
cap <- do.call(rbind, lapply(seq_along(tech), function(i)
  data.frame(date = d$date, gw = d[[tech[i]]] / 1000, tech = lbl[i])))
cap$tech <- factor(cap$tech, levels = rev(lbl))
p4 <- ggplot(cap, aes(date, gw, fill = tech)) +
  geom_area(colour = "white", linewidth = .12) +
  scale_fill_manual(values = rev(c(PAL[1], "#5a5f66", "#7d6f9c", PAL[3],
                                   PAL[5], PAL[2], "#a9b0b8"))) +
  scale_y_continuous(labels = label_number(suffix = " GW")) +
  scale_x_date(date_breaks = "1 year", date_labels = "%Y", expand = c(0,0)) +
  guides(fill = guide_legend(nrow = 1, reverse = TRUE)) +
  labs(title = "ERCOT installed capacity by technology",
       subtitle = "Total nameplate rose 61% (110 to 177 GW); dispatchable capacity rose 2.7% (83.8 to 86.1 GW)",
       x = NULL, y = NULL,
       caption = "Installed nameplate capacity. Nameplate is not dependable capacity: 1 MW of solar is not 1 MW of gas at the evening peak.")
sv(p4, "fig04_capacity_mix.png")

# --- 5. Nameplate vs firm capacity against peak load ------------------------
ff <- rbind(
  data.frame(date = d$date, gw = d$total_capacity_mw/1000, s = "Total nameplate capacity"),
  data.frame(date = d$date, gw = d$thermal_mw/1000,        s = "Dispatchable capacity (coal+gas+nuclear)"),
  data.frame(date = d$date, gw = d$peak_load_mw/1000,      s = "Monthly peak load"))
p5 <- ggplot(ff, aes(date, gw, colour = s)) +
  geom_line(linewidth = .75) +
  scale_colour_manual(values = c(PAL[3], PAL[2], PAL[1])) +
  scale_y_continuous(labels = label_number(suffix = " GW")) +
  scale_x_date(date_breaks = "1 year", date_labels = "%Y", expand = c(.02,0)) +
  guides(colour = guide_legend(nrow = 1)) +
  labs(title = "The capacity that matters at the peak has barely moved",
       subtitle = "Almost all of ERCOT's capacity growth is variable; the dispatchable fleet is flat and the peak keeps rising toward it",
       x = NULL, y = NULL,
       caption = "This gap -- dispatchable capacity minus peak load -- is the 'firm headroom' variable used in the preferred model.")
sv(p5, "fig05_firm_headroom.png")

p5b <- ggplot(d, aes(date, firm_slack_mw / 1000)) +
  geom_col(fill = PAL[1], width = 22) +
  geom_hline(yintercept = 0, colour = INK, linewidth = .3) +
  scale_y_continuous(labels = label_number(suffix = " GW")) +
  scale_x_date(date_breaks = "1 year", date_labels = "%Y", expand = c(.02,0)) +
  annotate("text", x = as.Date("2023-08-01"), y = 2.5,
           label = "Aug 2023: 0.25 GW", size = 2.9, colour = PAL[2], hjust = .5) +
  labs(title = "Firm headroom: dispatchable capacity minus monthly peak load",
       subtitle = "The tightest months of the sample are Aug 2023 (0.25 GW), Aug 2024 (0.84 GW) and Sep 2023 (1.50 GW)",
       x = NULL, y = NULL,
       caption = "Not a reserve margin: it ignores forced outages, ambient derates and the real contribution of wind, solar and storage at the peak hour.")
sv(p5b, "fig06_firm_headroom_bars.png")

# --- 7. Henry Hub vs DAM price ---------------------------------------------
p7 <- ggplot(d, aes(henry_hub_price, avg_dam_price)) +
  geom_point(aes(colour = avg_dam_price > 100), size = 2.2) +
  geom_smooth(method = "lm", formula = y ~ x, se = FALSE,
              colour = MUTED, linewidth = .5, linetype = "22") +
  scale_colour_manual(values = c(PAL[1], PAL[2]), guide = "none") +
  scale_x_log10(labels = dollar_format(suffix = "/MMBtu")) +
  scale_y_log10(labels = dollar_format(suffix = "/MWh"),
                breaks = c(15, 25, 50, 100, 250, 500, 1500)) +
  geom_abline(slope = 1, intercept = log10(10), colour = PAL[3],
              linewidth = .5, linetype = "42") +
  annotate("text", x = 6.5, y = 78, label = "10 MMBtu/MWh heat rate",
           colour = PAL[3], size = 2.9, angle = 26) +
  labs(title = "Gas price and power price, log-log",
       subtitle = "Most months sit close to a constant heat rate; the months above the line are the scarcity months",
       x = "Henry Hub monthly spot", y = "ERCOT North Hub monthly average DAM price",
       caption = "Dashed grey: OLS fit in logs (elasticity 0.86). Green: the locus price = 10 x gas price, the cost of a mid-efficiency gas unit.")
sv(p7, "fig07_gas_vs_price.png")

# --- 8. Price vs load and vs tightness --------------------------------------
p8 <- ggplot(d, aes(avg_load_mw / 1000, avg_dam_price)) +
  geom_point(aes(colour = henry_hub_price), size = 2.4) +
  scale_colour_gradient(low = "#bcd4e6", high = "#0b3d5c",
                        name = "Henry Hub $/MMBtu") +
  scale_y_log10(labels = dollar_format(suffix = "/MWh"),
                breaks = c(15, 25, 50, 100, 250, 500, 1500)) +
  scale_x_continuous(labels = label_number(suffix = " GW")) +
  theme_r() + theme(legend.position = "right") +
  labs(title = "Price against average load, coloured by gas price",
       subtitle = "The upward slope is real but the colour gradient shows how much of it is gas cost rather than demand",
       x = "Monthly average load", y = NULL,
       caption = "Log price axis.")
sv(p8, "fig08_price_vs_load.png")

p9 <- ggplot(d, aes(util_peak, avg_dam_price)) +
  geom_point(aes(colour = henry_hub_price), size = 2.4) +
  geom_smooth(method = "lm", formula = y ~ x, se = FALSE, colour = MUTED,
              linewidth = .5, linetype = "22") +
  scale_colour_gradient(low = "#bcd4e6", high = "#0b3d5c",
                        name = "Henry Hub $/MMBtu") +
  scale_y_log10(labels = dollar_format(suffix = "/MWh"),
                breaks = c(15, 25, 50, 100, 250, 500, 1500)) +
  scale_x_continuous(labels = percent_format(accuracy = 1)) +
  theme_r() + theme(legend.position = "right") +
  labs(title = "Price against capacity tightness",
       subtitle = "Peak load as a share of total nameplate capacity; the relationship steepens sharply at the top",
       x = "Peak load / total nameplate capacity", y = NULL,
       caption = "Log price axis. This is the scatter behind the preferred tightness specification.")
sv(p9, "fig09_price_vs_tightness.png")

p10 <- ggplot(d, aes(firm_slack_mw / 1000, avg_dam_price)) +
  geom_point(aes(colour = henry_hub_price), size = 2.4) +
  geom_smooth(method = "lm", formula = y ~ x, se = FALSE, colour = MUTED,
              linewidth = .5, linetype = "22") +
  scale_colour_gradient(low = "#bcd4e6", high = "#0b3d5c",
                        name = "Henry Hub $/MMBtu") +
  scale_y_log10(labels = dollar_format(suffix = "/MWh"),
                breaks = c(15, 25, 50, 100, 250, 500, 1500)) +
  scale_x_continuous(labels = label_number(suffix = " GW")) +
  theme_r() + theme(legend.position = "right") +
  labs(title = "Price against firm (dispatchable) headroom",
       subtitle = "Every month with a monthly mean above $100/MWh sits at low firm headroom, high gas price, or both",
       x = "Dispatchable capacity minus peak load", y = NULL,
       caption = "Log price axis.")
sv(p10, "fig10_price_vs_firmslack.png")

# --- 11. Renewable penetration ---------------------------------------------
pen <- rbind(
  data.frame(date = d$date, share = d$vre_share,     s = "Wind + solar share of nameplate"),
  data.frame(date = d$date, share = d$storage_share, s = "Storage share of nameplate"),
  data.frame(date = d$date, share = d$gas_share,     s = "Gas share of nameplate"))
p11 <- ggplot(pen, aes(date, share, colour = s)) +
  geom_line(linewidth = .75) +
  scale_colour_manual(values = c(PAL[1], PAL[2], PAL[3])) +
  scale_y_continuous(labels = percent_format(accuracy = 1)) +
  scale_x_date(date_breaks = "1 year", date_labels = "%Y", expand = c(.02,0)) +
  guides(colour = guide_legend(nrow = 1)) +
  labs(title = "Composition of ERCOT nameplate capacity",
       subtitle = "Wind + solar went from 22% to 41% of nameplate; storage from 0.1% to 9.6%; gas fell from 58% to 38%",
       x = NULL, y = NULL,
       caption = "Capacity shares, not generation shares. Each of these series has an R-squared above 0.90 against a linear time trend.")
sv(p11, "fig11_penetration.png")

# --- 12. Decomposition: mean vs median hourly price -------------------------
dec <- rbind(
  data.frame(date = dh$date, v = dh$med_price,     s = "Median hour in the month"),
  data.frame(date = dh$date, v = dh$avg_dam_price, s = "Mean of all hours (the Stage 1 dependent variable)"))
p12 <- ggplot(dec, aes(date, v, colour = s)) +
  geom_line(linewidth = .7) +
  scale_colour_manual(values = c(PAL[2], PAL[1])) +
  scale_y_log10(labels = dollar_format(suffix = "/MWh"),
                breaks = c(15, 25, 50, 100, 250, 500, 1500)) +
  scale_x_date(date_breaks = "1 year", date_labels = "%Y", expand = c(.02,0)) +
  guides(colour = guide_legend(nrow = 1)) +
  labs(title = "The monthly mean is two different prices added together",
       subtitle = "In Feb 2021 the median hour cleared at $25.19/MWh while the monthly mean was $1,485.49/MWh",
       x = NULL, y = NULL,
       caption = "Recomputed from the same raw ERCOT hourly HB_NORTH DAM file that produced avg_dam_price. Log axis.")
sv(p12, "fig12_mean_vs_median.png")

p13 <- ggplot(dh, aes(date, hrs_gt500)) +
  geom_col(fill = PAL[2], width = 22) +
  scale_x_date(date_breaks = "1 year", date_labels = "%Y", expand = c(.02,0)) +
  labs(title = "Hours per month with a Day-Ahead price above $500/MWh",
       subtitle = "Scarcity is concentrated: 4 of 90 months contain 63% of all such hours in the sample",
       x = NULL, y = "hours",
       caption = "Counted from the raw hourly ERCOT HB_NORTH DAM file.")
sv(p13, "fig13_scarcity_hours.png")

# --- 14. Residual and fit diagnostics ---------------------------------------
rd <- rbind(
  data.frame(fit = fitted(REG$A_FULL$m), r = rstudent(REG$A_FULL$m),
             s = "Levels: price ~ load + capacity + Henry Hub"),
  data.frame(fit = fitted(REG$F_FULL$m), r = rstudent(REG$F_FULL$m),
             s = "Logs: ln price ~ ln load + ln capacity + ln Henry Hub"))
p14 <- ggplot(rd, aes(fit, r)) +
  geom_hline(yintercept = c(-3, 3), colour = MUTED,
             linetype = "22", linewidth = .35) +
  geom_hline(yintercept = 0, colour = INK, linewidth = .3) +
  geom_point(colour = PAL[1], size = 1.9) +
  facet_wrap(~ s, scales = "free_x") +
  theme_r() + theme(strip.text = element_text(face = "bold", size = 9.5)) +
  labs(title = "Studentised residuals: the same data under two functional forms",
       subtitle = "February 2021 has a studentised residual of 56 in levels and 11 in logs",
       x = "fitted value", y = "studentised residual",
       caption = "Full 90-month sample, nothing excluded. Dashed lines at +/-3.")
sv(p14, "fig14_residuals.png", w = 9.6, h = 4.6)

fa <- data.frame(month = d$date, actual = d$avg_dam_price,
                 fitted = exp(fitted(REG$G1L_FULL$m)))
p15 <- ggplot(fa, aes(month)) +
  geom_line(aes(y = actual, colour = "Actual"), linewidth = .7) +
  geom_line(aes(y = fitted, colour = "Fitted (tightness + gas, in logs)"),
            linewidth = .7) +
  scale_colour_manual(values = c(PAL[1], PAL[2])) +
  scale_y_log10(labels = dollar_format(suffix = "/MWh"),
                breaks = c(15, 25, 50, 100, 250, 500, 1500)) +
  scale_x_date(date_breaks = "1 year", date_labels = "%Y", expand = c(.02,0)) +
  guides(colour = guide_legend(nrow = 1)) +
  labs(title = "Fitted versus actual, preferred mean-price specification",
       subtitle = "The model tracks the level and the direction of the scarcity months but not their magnitude",
       x = NULL, y = NULL,
       caption = "ln(price) ~ peak/capacity ratio + ln(Henry Hub), full 90-month sample. Fitted values retransformed without a smearing correction.")
sv(p15, "fig15_fitted_actual.png")

fa2 <- data.frame(month = dh$date, actual = dh$med_price,
                  fitted = exp(fitted(lm(ln_med ~ util_peak + ln_hh, dh))))
p16 <- ggplot(fa2, aes(month)) +
  geom_line(aes(y = actual, colour = "Actual median hourly price"), linewidth = .7) +
  geom_line(aes(y = fitted, colour = "Fitted"), linewidth = .7) +
  scale_colour_manual(values = c(PAL[1], PAL[2])) +
  scale_y_continuous(labels = dollar_format(suffix = "/MWh")) +
  scale_x_date(date_breaks = "1 year", date_labels = "%Y", expand = c(.02,0)) +
  guides(colour = guide_legend(nrow = 1)) +
  labs(title = "The same two regressors explain 86% of the ordinary price",
       subtitle = "ln(median hourly price) ~ peak/capacity ratio + ln(Henry Hub), full sample, nothing excluded",
       x = NULL, y = NULL,
       caption = "Compare with the previous figure: the fundamentals in this dataset price the normal market well and the tail poorly.")
sv(p16, "fig16_median_fit.png")

# --- 17. Rolling coefficients ----------------------------------------------
RC <- read.csv("output/tables/t_rolling_coefs.csv")
RC$end <- as.Date(paste0(RC$end_month, "-01"))
rc <- RC[RC$spec == "G1L" & RC$term != "(Intercept)", ]
rc$term <- ifelse(rc$term == "util_peak", "Tightness (peak / capacity)",
                  "Gas-price elasticity")
p17 <- ggplot(rc, aes(end, coef, colour = term, fill = term)) +
  geom_ribbon(aes(ymin = coef - 1.96*se, ymax = coef + 1.96*se),
              alpha = .14, colour = NA) +
  geom_line(linewidth = .75) +
  facet_wrap(~ term, scales = "free_y") +
  scale_colour_manual(values = PAL[1:2]) + scale_fill_manual(values = PAL[1:2]) +
  scale_x_date(date_breaks = "1 year", date_labels = "%Y") +
  theme_r() + theme(legend.position = "none",
                    strip.text = element_text(face = "bold", size = 9.5)) +
  labs(title = "Rolling 36-month coefficients, tightness specification",
       subtitle = "The tightness coefficient is stable; the gas-price elasticity drifts down from ~1.3 to ~0.5 after 2023",
       x = "window end date", y = NULL,
       caption = "Shaded band: +/-1.96 conventional standard errors. Windows containing Feb 2021 are not excluded.")
sv(p17, "fig17_rolling.png", w = 9.6, h = 4.6)

# --- 18. Quantile regression coefficients -----------------------------------
Q <- read.csv("output/tables/t_quantile.csv")
q <- Q[Q$spec == "G1L" & Q$term != "(Intercept)", ]
q$term <- ifelse(q$term == "util_peak", "Tightness (peak / capacity)",
                 "Gas-price elasticity")
ols <- data.frame(term = c("Tightness (peak / capacity)","Gas-price elasticity"),
                  v = c(coef(REG$G1L_FULL$m)["util_peak"],
                        coef(REG$G1L_FULL$m)["ln_hh"]))
p18 <- ggplot(q, aes(tau, coef)) +
  geom_ribbon(aes(ymin = coef - 1.96*se, ymax = coef + 1.96*se),
              alpha = .15, fill = PAL[1]) +
  geom_line(colour = PAL[1], linewidth = .8) +
  geom_point(colour = PAL[1], size = 2) +
  geom_hline(data = ols, aes(yintercept = v), colour = PAL[2],
             linetype = "22", linewidth = .5) +
  facet_wrap(~ term, scales = "free_y") +
  scale_x_continuous(labels = percent_format(accuracy = 1)) +
  theme_r() + theme(strip.text = element_text(face = "bold", size = 9.5)) +
  labs(title = "The gas effect is flat across the price distribution; the tightness effect is not",
       subtitle = "Quantile regression of ln(price) on tightness and ln(Henry Hub), full 90-month sample",
       x = "quantile of the monthly price distribution", y = "coefficient",
       caption = "Bootstrap standard errors, 2,000 replications. Dashed orange: the OLS estimate.")
sv(p18, "fig18_quantile.png", w = 9.6, h = 4.6)

# --- 19. Seasonality --------------------------------------------------------
ss <- aggregate(cbind(avg_dam_price, med = dh$med_price) ~ moy, d, mean)
ss2 <- data.frame(moy = rep(ss$moy, 2),
                  v = c(ss$avg_dam_price, ss$med),
                  s = rep(c("Mean of the monthly mean price",
                            "Mean of the monthly median price"), each = 12))
p19 <- ggplot(ss2, aes(factor(moy), v, fill = s)) +
  geom_col(position = "dodge", width = .74) +
  scale_fill_manual(values = c(PAL[1], PAL[2])) +
  scale_y_continuous(labels = dollar_format(suffix = "/MWh")) +
  scale_x_discrete(labels = month.abb) +
  guides(fill = guide_legend(nrow = 1)) +
  labs(title = "Seasonality of ERCOT prices",
       subtitle = "August is the scarcity month; February's mean is an artefact of a single year",
       x = NULL, y = NULL,
       caption = "Averages across 2019-2026 by calendar month. February's mean is $206.6 including 2021 and $23.9 excluding it.")
sv(p19, "fig19_seasonality.png")

# --- 20. Correlation heat map ----------------------------------------------
cv <- c("avg_dam_price","avg_load_mw","peak_load_mw","total_capacity_mw",
        "gas_mw","coal_mw","wind_mw","solar_mw","storage_mw",
        "henry_hub_price","util_peak","firm_slack_mw","vre_share")
nm <- c("DAM price","avg load","peak load","total capacity","gas MW","coal MW",
        "wind MW","solar MW","storage MW","Henry Hub","peak/cap","firm headroom",
        "VRE share")
C <- cor(d[cv], method = "spearman"); dimnames(C) <- list(nm, nm)
Cl <- as.data.frame(as.table(C)); names(Cl) <- c("a","b","r")
Cl$a <- factor(Cl$a, levels = nm); Cl$b <- factor(Cl$b, levels = rev(nm))
p20 <- ggplot(Cl, aes(a, b, fill = r)) +
  geom_tile(colour = "white", linewidth = .6) +
  geom_text(aes(label = sprintf("%.2f", r)), size = 2.4,
            colour = ifelse(abs(Cl$r) > .6, "white", INK)) +
  scale_fill_gradient2(low = PAL[2], mid = "white", high = PAL[1],
                       midpoint = 0, limits = c(-1, 1)) +
  theme_r() + theme(axis.text.x = element_text(angle = 45, hjust = 1),
                    panel.grid = element_blank(), legend.position = "right") +
  labs(title = "Spearman rank correlations",
       subtitle = "The capacity block (total, gas, wind, solar, storage, VRE share) is one variable wearing six hats",
       x = NULL, y = NULL,
       caption = "Rank correlation is used so that February 2021 does not dominate the matrix.")
sv(p20, "fig20_correlation.png", w = 8.4, h = 6.6)

cat("\nall figures written to", DIR_FIG, "\n")
