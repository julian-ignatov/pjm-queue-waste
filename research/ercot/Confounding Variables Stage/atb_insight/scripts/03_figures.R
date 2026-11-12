# 03_figures.R — figures for the ATB x ERCOT insight report
suppressMessages({library(data.table); library(ggplot2); library(patchwork); library(scales)})
ROOT <- here::here("research/ercot/Confounding Variables Stage/atb_insight")
D <- file.path(ROOT, "data"); FIG <- file.path(ROOT, "figures")
m  <- fread(file.path(D, "ATB_ERCOT_annual_merged.csv"))
ql <- fread(file.path(D, "ERCOT_queue_quarterly_long.csv"))
cp <- fread(file.path(D, "ATB_case_panel_2030_2035_2040.csv"))
r  <- fread(file.path(D, "ATB_rich_long.csv"))
r[atb_vintage == 2019 & scenario == "Mid", scenario := "Moderate"]

# ---- palette: fixed per entity (validated slots 1-3 + neutral benchmark gray) ----
PAL <- c(Battery = "#2a78d6", Solar = "#eb6834", Wind = "#1baf7a", Gas = "#52514e")
SHP <- c(Battery = 16, Solar = 17, Wind = 15, Gas = 18)
LTY <- c(Battery = "solid", Solar = "solid", Wind = "solid", Gas = "42")
TXT1 <- "#0b0b0b"; TXT2 <- "#52514e"; GRID <- "#e6e5e1"; SURF <- "#fcfcfb"
thm <- theme_minimal(base_size = 11) +
  theme(plot.background = element_rect(fill = SURF, colour = NA),
        panel.grid.minor = element_blank(), panel.grid.major = element_line(colour = GRID, linewidth = 0.4),
        axis.title = element_text(colour = TXT2, size = 9), axis.text = element_text(colour = TXT2),
        plot.title = element_text(colour = TXT1, face = "bold", size = 12),
        plot.subtitle = element_text(colour = TXT2, size = 9), plot.caption = element_text(colour = TXT2, size = 7.5, hjust = 0),
        legend.position = "top", legend.title = element_blank(), strip.text = element_text(colour = TXT1, face = "bold"))
theme_set(thm)
tech_scales <- list(scale_colour_manual(values = PAL), scale_fill_manual(values = PAL),
                    scale_shape_manual(values = SHP), scale_linetype_manual(values = LTY))
sv <- function(p, name, w = 9, h = 5) ggsave(file.path(FIG, name), p, width = w, height = h, dpi = 160, bg = SURF)

# ============ F1. Queue composition (annual) + quarterly event view ============
ann <- fread(file.path(D, "ERCOT_queue_annual.csv"))
p1 <- ggplot(ann, aes(year, share_mw_weighted, colour = technology, shape = technology, linetype = technology)) +
  geom_line(linewidth = 0.9) + geom_point(size = 2.6, stroke = 0) +
  geom_text(data = ann[year == 2025], aes(label = technology), hjust = -0.15, size = 3.2, colour = TXT1, show.legend = FALSE) +
  scale_y_continuous(labels = percent_format(accuracy = 1), limits = c(0, 0.75)) +
  scale_x_continuous(breaks = 2019:2025, limits = c(2019, 2025.7)) + tech_scales +
  labs(title = "ERCOT queue composition shifted twice: Solar -> Battery (2019-23), then -> Gas (2024-25)",
       subtitle = "Share of new interconnection-queue entries (MW) among the four major technologies, by calendar year",
       x = NULL, y = "Share of new queue MW", caption = "Source: LBNL queue data (ERCOT), quarterly new entries aggregated to years. 2025 = four quarters.")
sv(p1, "F01_queue_composition_annual.png")

ev <- data.table(x = c(2022 + 7.5/12, 2023 + 6.8/12, 2024 + 5.8/12, 2025 + 6.1/12),
                 lab = c("IRA signed\n(Aug 2022)", "ATB 2023\n(24 Jul 2023)", "ATB 2024\n(24 Jun 2024)", "OBBBA (4 Jul 2025)\n+ ATB 2025 (mid-2025)"))
ql[, t := as.integer(substr(quarter, 1, 4)) + (as.integer(substr(quarter, 7, 7)) - 1) / 4 + 0.125]
p1b <- ggplot(ql[t >= 2021], aes(t, queue_mw / 1000, colour = technology, shape = technology, linetype = technology)) +
  geom_vline(data = ev, aes(xintercept = x), colour = GRID, linewidth = 0.8) +
  geom_text(data = ev, aes(x = x, y = 13.4, label = lab), inherit.aes = FALSE, size = 2.6, colour = TXT2, vjust = 1, lineheight = 0.85) +
  geom_line(linewidth = 0.9) + geom_point(size = 2.2, stroke = 0) + tech_scales +
  scale_x_continuous(breaks = 2021:2026) + scale_y_continuous(limits = c(0, 13.5)) +
  labs(title = "Timing: the Wind surge (2023 H1) precedes ATB 2023; the Gas surge (2024 Q3, 2025 H2) follows no ATB cost gain",
       subtitle = "Quarterly new ERCOT queue entries (GW) by technology, with policy and ATB-release dates", x = NULL, y = "New queue entries (GW / quarter)",
       caption = "ATB 2023 and 2024 release dates verified; ATB 2021/2022/2025 released mid-year (not individually verified). IRA = Inflation Reduction Act; OBBBA = One Big Beautiful Bill Act.")
sv(p1b, "F02_queue_quarterly_events.png", w = 10, h = 5.2)

# ============ F3. CAPEX reset: nominal vs 2023$ (R&D, Moderate, 2030), indexed 2022 = 100 ============
cx <- m[!is.na(CAPEX) & atb_vintage >= 2020, .(technology, atb_vintage, `Nominal (as published)` = CAPEX, `Constant 2023 USD` = CAPEX_2023usd)]
cx <- melt(cx, id.vars = c("technology", "atb_vintage"), variable.name = "basis", value.name = "capex")
cx[, idx := capex / capex[atb_vintage == 2022] * 100, by = .(technology, basis)]
p3 <- ggplot(cx, aes(atb_vintage, idx, colour = technology, shape = technology, linetype = basis)) +
  geom_hline(yintercept = 100, colour = GRID, linewidth = 0.8) +
  geom_line(linewidth = 0.9) + geom_point(size = 2.4, stroke = 0) +
  facet_wrap(~technology, nrow = 1) + scale_colour_manual(values = PAL) + scale_shape_manual(values = SHP) +
  scale_linetype_manual(values = c(`Nominal (as published)` = "solid", `Constant 2023 USD` = "22")) +
  guides(colour = "none", shape = "none") + scale_x_continuous(breaks = 2020:2025) +
  labs(title = "The post-2022 CAPEX reset is real, but 30-50% of the nominal 2022->2025 rise is dollar-year rebasing",
       subtitle = "Projected 2030 CAPEX, R&D case, Moderate scenario, indexed to the 2022 vintage = 100.\nBattery has no 2023 CAPEX (OCC only): the 2022->2024 segment is a two-vintage gap.",
       x = "ATB vintage", y = "Index (2022 vintage = 100)",
       caption = "Dollar years per ATB documentation: 2020->2018$, 2021->2019$, 2022->2020$, 2023->2021$, 2024->2022$; 2025->2023$ assumed by pattern. Deflated with CPI-U annual averages.")
sv(p3, "F03_capex_reset_nominal_vs_real.png", w = 10, h = 4.4)

# ============ F4. LCOE revision decomposition (Solar, Wind) ============
dc <- m[technology %in% c("Solar", "Wind") & !is.na(dln_LCOE),
        .(technology, atb_vintage, CAPEX = dln_CAPEX_contrib, `Financing (FCR)` = dln_FCR_contrib,
          `Fixed O&M` = dln_FOM_contrib, `Capacity factor` = dln_CF_contrib, net = dln_LCOE)]
dcl <- melt(dc, id.vars = c("technology", "atb_vintage", "net"), variable.name = "component", value.name = "contrib")
dcl[, component := factor(component, levels = c("CAPEX", "Financing (FCR)", "Fixed O&M", "Capacity factor"))]
COMP <- c(CAPEX = "#2a78d6", `Financing (FCR)` = "#eb6834", `Fixed O&M` = "#1baf7a", `Capacity factor` = "#9a9891")
p4 <- ggplot(dcl, aes(factor(atb_vintage), contrib * 100, fill = component)) +
  geom_col(width = 0.62, colour = SURF, linewidth = 0.6) +
  geom_point(data = dc, aes(factor(atb_vintage), net * 100), inherit.aes = FALSE, shape = 23, size = 3, fill = TXT1, colour = SURF) +
  geom_hline(yintercept = 0, colour = TXT2, linewidth = 0.4) +
  facet_wrap(~technology) + scale_fill_manual(values = COMP) +
  labs(title = "Financing, not just hardware: WACC revisions drove ~40% of Solar's and >100% of Wind's 2023 LCOE increase",
       subtitle = "Exact log-decomposition of the vintage-to-vintage change in projected 2030 LCOE (R&D case, 30-yr CRP).\nDiamond = net LCOE change; bars = component contributions (log points x 100).",
       x = "ATB vintage (change from previous vintage)", y = "Contribution to LCOE change (log points x 100)",
       caption = "Identity: LCOE = (FCR x CAPEX + FOM) / (8760 x CF) x 1000; residual < 0.3 log points in every case. Nominal dollars; the dollar-year rebasing sits inside the CAPEX and FOM terms.")
sv(p4, "F04_lcoe_decomposition_solar_wind.png", w = 10, h = 5)

# ============ F5. Policy wedge: R&D vs policy LCOE at 2030, and the 2025-vintage cliff ============
pw <- m[technology %in% c("Solar", "Wind") & !is.na(LCOE), .(technology, atb_vintage, `R&D (no tax credits)` = LCOE, `Policy case (Market / R&D + TC)` = LCOE_policy)]
pwl <- melt(pw, id.vars = c("technology", "atb_vintage"), variable.name = "case", value.name = "lcoe")
p5a <- ggplot(pwl, aes(atb_vintage, lcoe, colour = technology, linetype = case, shape = case)) +
  geom_line(linewidth = 0.9) + geom_point(size = 2.6, stroke = 0) +
  scale_colour_manual(values = PAL) + scale_linetype_manual(values = c("solid", "22")) + scale_shape_manual(values = c(16, 1)) +
  scale_x_continuous(breaks = 2021:2025) + scale_y_continuous(limits = c(0, 40)) +
  labs(title = "A. Policy-adjusted 2030 LCOE fell in 2023 while R&D LCOE jumped; the wedge vanished in the 2025 vintage",
       subtitle = "Projected 2030 LCOE ($/MWh, Moderate, 30-yr CRP). Policy case = Market (2021-24) or R&D + TC (2025).", x = "ATB vintage", y = "2030 LCOE ($/MWh)") +
  theme(legend.box = "vertical")
# wedge by forecast year for each vintage
wf <- fread(file.path(D, "tc_wedge_by_forecast_year.csv"))[forecast_year >= 2024 & forecast_year <= 2040]
wf[, vint := as.character(atb_vintage)]
p5b <- ggplot(wf, aes(forecast_year, wedge_pct, colour = vint, group = vint)) +
  geom_hline(yintercept = 0, colour = TXT2, linewidth = 0.4) +
  geom_line(linewidth = 0.9) + geom_point(size = 1.8, stroke = 0) +
  facet_wrap(~technology) +
  scale_colour_manual(values = c("2021" = "#9ec5f4", "2022" = "#6da7ec", "2023" = "#3987e5", "2024" = "#1c5cab", "2025" = "#0d366b"), name = "ATB vintage") +
  scale_y_continuous(labels = percent_format(accuracy = 1)) + scale_x_continuous(breaks = seq(2024, 2040, 4)) +
  labs(title = "B. Tax-credit wedge by commercial-operation year: 2023-24 vintages carry it past 2040; 2025 ends it after 2029",
       subtitle = "(Policy-case LCOE - R&D LCOE) / R&D LCOE, Moderate scenario, 30-yr CRP", x = "Forecast (commercial operation) year", y = "Tax-credit wedge (% of R&D LCOE)") +
  theme(legend.title = element_text(colour = TXT2, size = 9))
sv(p5a / p5b + plot_layout(heights = c(1, 1.1)), "F05_policy_wedge.png", w = 10, h = 9)

# ============ F6. Wind share of the Wind+Solar pair vs LCOE ratio ============
sw <- fread(file.path(D, "solar_wind_pair.csv"))
p6a <- ggplot(sw[!is.na(lcoe_ratio_rd)], aes(atb_vintage)) +
  geom_hline(yintercept = 1, colour = GRID, linewidth = 0.8) +
  geom_line(aes(y = lcoe_ratio_rd, linetype = "R&D LCOE ratio"), colour = TXT1, linewidth = 0.9) +
  geom_line(aes(y = lcoe_ratio_policy, linetype = "Policy-case LCOE ratio"), colour = TXT1, linewidth = 0.9) +
  geom_line(aes(y = capex_ratio, linetype = "CAPEX ratio"), colour = TXT2, linewidth = 0.9) +
  geom_point(aes(y = lcoe_ratio_rd), colour = TXT1, size = 2.4) + geom_point(aes(y = lcoe_ratio_policy), colour = TXT1, size = 2.4, shape = 1) +
  geom_point(aes(y = capex_ratio), colour = TXT2, size = 2.4, shape = 15) +
  scale_linetype_manual(values = c(`R&D LCOE ratio` = "solid", `Policy-case LCOE ratio` = "22", `CAPEX ratio` = "11")) +
  scale_x_continuous(breaks = 2019:2025, limits = c(2019, 2025)) +
  labs(title = "A. ATB Solar / Wind cost ratio at 2030 (>1 = Solar dearer per MWh)", x = NULL, y = "Solar / Wind ratio")
p6b <- ggplot(sw, aes(atb_vintage, wind_share_pair_t)) +
  geom_col(width = 0.6, fill = PAL["Wind"]) +
  geom_text(aes(label = percent(wind_share_pair_t, accuracy = 1)), vjust = -0.4, size = 3, colour = TXT1) +
  scale_y_continuous(labels = percent_format(accuracy = 1), limits = c(0, 0.5)) + scale_x_continuous(breaks = 2019:2025) +
  labs(title = "B. Wind's share of new Wind + Solar queue MW in ERCOT, same calendar year", x = "Year / ATB vintage", y = "Wind share of pair")
sv((p6a / p6b) + plot_annotation(
  title = "Relative competitiveness within the renewable pair: the queue tracks the LCOE ratio, not the CAPEX ratio",
  subtitle = "Contemporaneous Pearson r = 0.82 (R&D LCOE ratio), 0.71 (policy ratio), 0.06 (CAPEX ratio); n = 5 vintages (2021-2025). Association, not causation.",
  theme = thm), "F06_wind_solar_pair.png", w = 9, h = 8)

# ============ F7. Financing: WACC by technology, R&D vs policy case, + differential exposure ============
wc <- m[technology != "Battery" & !is.na(WACC_real), .(technology, atb_vintage, `R&D case` = WACC_real, `Policy case` = WACC_real_policy)]
wcl <- melt(wc, id.vars = c("technology", "atb_vintage"), variable.name = "case", value.name = "wacc")
p7a <- ggplot(wcl, aes(atb_vintage, wacc, colour = technology, shape = technology, linetype = case)) +
  geom_line(linewidth = 0.9) + geom_point(size = 2.4, stroke = 0) +
  scale_colour_manual(values = PAL) + scale_shape_manual(values = SHP) + scale_linetype_manual(values = c("solid", "22")) +
  scale_y_continuous(labels = percent_format(accuracy = 0.1)) + scale_x_continuous(breaks = 2019:2025) +
  labs(title = "A. Real WACC assumed for 2030 projects: the 2023 vintage raised it 160-180 bp for every technology",
       subtitle = "Technology-level ATB financing assumptions, Moderate scenario, 30-yr CRP. Policy case = Market (2019-24) / R&D + TC (2025).", x = "ATB vintage", y = "Real WACC") +
  theme(legend.box = "vertical")
fx <- fread(file.path(D, "financing_exposure.csv"))
p7b <- ggplot(fx, aes(reorder(technology, -lcoe_effect_pct), lcoe_effect_pct, fill = technology)) +
  geom_col(width = 0.55) + geom_text(aes(label = percent(lcoe_effect_pct, accuracy = 0.1)), vjust = -0.4, size = 3.2, colour = TXT1) +
  scale_fill_manual(values = PAL, guide = "none") + scale_y_continuous(labels = percent_format(accuracy = 1), limits = c(0, 0.25)) +
  labs(title = "B. Same WACC shock, unequal impact: LCOE effect of the 2022->2023 financing revision, costs held at 2022",
       subtitle = "Solar and Wind exact (ATB identity). Gas: constructed benchmark at 55% CF, $3.50/MMBtu, ATB 2023 heat rate;\nGas FCR approximated as CRF(WACC, 30 yr) x the 2020 project-finance factor.",
       x = NULL, y = "Increase in LCOE from financing alone")
sv(p7a / p7b, "F07_financing.png", w = 10, h = 8.5)

# ============ F8. Battery: no fake continuity ============
bt <- m[technology == "Battery" & atb_vintage >= 2020]
btl <- rbind(bt[!is.na(CAPEX) & atb_vintage <= 2022, .(atb_vintage, metric = "CAPEX (2020-22 schema)", value = CAPEX)],
             bt[!is.na(CAPEX) & atb_vintage >= 2024, .(atb_vintage, metric = "CAPEX (2024-25: OCC + CFC + GCC)", value = CAPEX)],
             bt[!is.na(OCC), .(atb_vintage, metric = "OCC (2023-25)", value = OCC)])
p8a <- ggplot(btl, aes(atb_vintage, value, colour = metric, shape = metric, group = metric)) +
  geom_line(linewidth = 0.9) + geom_point(size = 2.8, stroke = 0) +
  scale_colour_manual(values = c("#2a78d6", "#0d366b", "#eb6834")) + scale_shape_manual(values = c(16, 16, 17)) +
  scale_x_continuous(breaks = 2020:2025) + scale_y_continuous(limits = c(0, 1600), labels = comma) +
  labs(title = "A. 4-hour Battery: three non-identical cost series (never joined across the 2023 schema break)",
       subtitle = "Projected 2030 values, R&D case, Moderate, $/kW nominal.\nIn 2024-25 CAPEX = OCC + CFC + GCC exactly; GCC ($100-104/kW) is first reported in 2024.", x = "ATB vintage", y = "$/kW")
p8b <- ggplot(bt, aes(atb_vintage, share_t)) + geom_col(width = 0.6, fill = PAL["Battery"]) +
  geom_text(aes(label = percent(share_t, accuracy = 1)), vjust = -0.4, size = 3, colour = TXT1) +
  scale_y_continuous(labels = percent_format(accuracy = 1), limits = c(0, 0.6)) + scale_x_continuous(breaks = 2020:2025) +
  labs(title = "B. Battery share of new ERCOT queue MW, same calendar year", x = "Year / ATB vintage", y = "Queue share")
sv(p8a / p8b + plot_layout(heights = c(1.2, 1)), "F08_battery.png", w = 9, h = 8)

# ============ F9. Term structure: CAPEX forecast curves by vintage ============
tsr <- r[comparability == "Primary" & scenario == "Moderate" & financial_case == "R&D" & metric == "CAPEX" &
         crpyears %in% c("30", "*") & forecast_year %in% 2025:2050, .(CAPEX = mean(value)), by = .(technology, atb_vintage, forecast_year)]
VINT <- c(`2020` = "#cde2fb", `2021` = "#9ec5f4", `2022` = "#6da7ec", `2023` = "#3987e5", `2024` = "#1c5cab", `2025` = "#0d366b")
p9 <- ggplot(tsr, aes(forecast_year, CAPEX, colour = factor(atb_vintage), group = atb_vintage)) +
  geom_line(linewidth = 0.9) + facet_wrap(~technology, scales = "free_y") +
  scale_colour_manual(values = VINT, name = "ATB vintage") + scale_y_continuous(labels = comma) +
  labs(title = "Term structure: later vintages raised the whole curve but steepened the expected decline (a partly transitory shock)",
       subtitle = "Projected CAPEX ($/kW, nominal) by commercial-operation year, R&D case, Moderate scenario. Battery 2023 not shown (OCC only).",
       x = "Forecast (commercial operation) year", y = "Projected CAPEX ($/kW)") +
  theme(legend.title = element_text(colour = TXT2, size = 9))
sv(p9, "F09_term_structure.png", w = 10, h = 6)

# ============ F10. Association summary: what predicts share change ============
as <- fread(file.path(D, "association_summary.csv"))
as[, label := sprintf("%s (n=%d)", predictor_label, n)]
SIGN <- c(`Sign consistent with cost hypothesis` = "#1baf7a", `Sign inconsistent` = "#e34948", `Ambiguous (|rho| < 0.2)` = "#9a9891")
lolli <- function(d, ttl) ggplot(d, aes(spearman, reorder(label, spearman), colour = expected_sign_ok)) +
  geom_vline(xintercept = 0, colour = TXT2, linewidth = 0.4) +
  geom_segment(aes(x = 0, xend = spearman, yend = reorder(label, spearman)), colour = GRID, linewidth = 1.2) +
  geom_point(size = 3) + scale_colour_manual(values = SIGN, name = NULL, drop = FALSE) +
  scale_x_continuous(limits = c(-1, 1), breaks = seq(-1, 1, 0.5)) + labs(title = ttl, x = "Spearman rho", y = NULL) +
  theme(axis.text.y = element_text(size = 8))
p10 <- (lolli(as[outcome == "d_share_t1"], "A. Outcome: share change, calendar year t+1 vs t") |
        lolli(as[outcome == "d_share_rel_window"], "B. Outcome: share change, release window vs prior")) +
  plot_layout(guides = "collect") +
  plot_annotation(title = "Pooled across technologies, no ATB cost measure predicts the next queue-share change with a consistent sign",
                  subtitle = "Spearman rank correlations on annual technology x vintage observations (n shown). Cost hypothesis: lower / improving cost -> share gain, i.e. expected sign negative.",
                  theme = thm) & theme(legend.position = "bottom")
sv(p10, "F10_association_summary.png", w = 13, h = 7)

# ============ F11. Scenario dispersion ============
sd <- fread(file.path(D, "scenario_dispersion.csv"))
p11 <- ggplot(sd[metric == "CAPEX"], aes(atb_vintage, spread, colour = technology, shape = technology, linetype = factor(forecast_year))) +
  geom_line(linewidth = 0.9) + geom_point(size = 2.4, stroke = 0) +
  scale_colour_manual(values = PAL) + scale_shape_manual(values = SHP) + scale_linetype_manual(values = c("solid", "22"), name = "Horizon") +
  scale_y_continuous(labels = percent_format(accuracy = 1)) + scale_x_continuous(breaks = 2020:2025) +
  labs(title = "Forecast uncertainty: the Conservative-Advanced CAPEX band narrowed in 2023-24 and re-widened in 2025 (Solar, Gas)",
       subtitle = "(Conservative - Advanced) / Moderate projected CAPEX, R&D case. Gas scenarios were identical before 2023.", x = "ATB vintage", y = "Scenario spread (% of Moderate)") +
  theme(legend.title = element_text(colour = TXT2, size = 9))
sv(p11, "F11_scenario_dispersion.png", w = 9, h = 5)
cat("figures written to", FIG, "\n")
