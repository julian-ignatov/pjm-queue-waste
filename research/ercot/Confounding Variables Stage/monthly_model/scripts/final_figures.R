# final_figures.R
# Final chart package for the ERCOT interconnection-queue composition report.
# Reads the canonical monthly panel plus the Model 1-5 result CSVs; writes PNGs
# to monthly_model/report/figures/. No estimation happens here.

suppressMessages({
  library(data.table); library(ggplot2); library(patchwork); library(scales); library(ragg)
})

root    <- normalizePath(file.path(dirname(sub("--file=", "", grep("--file=", commandArgs(), value = TRUE)[1])), ".."), mustWork = FALSE)
if (!dir.exists(file.path(root, "data"))) root <- getwd()
res     <- file.path(root, "results")
fig_dir <- file.path(root, "report", "figures")
dir.create(fig_dir, recursive = TRUE, showWarnings = FALSE)

# ---------------------------------------------------------------- design system
TECH      <- c("Solar", "Wind", "Battery", "Gas")
TECH_COL  <- c(Solar = "#eb6834", Wind = "#2a78d6", Battery = "#1baf7a", Gas = "#4a3aa7")
SURFACE   <- "#fcfcfb"; INK <- "#0b0b0b"; INK2 <- "#52514e"; MUTED <- "#898781"
GRID      <- "#e1e0d9"; AXIS <- "#c3c2b7"; GRAY_DE <- "#c3c2b7"; SEQ <- c("#86b6ef", "#3987e5", "#1c5cab", "#0d366b")
FONT      <- "Segoe UI"

EVENTS <- data.table(
  date  = as.Date(c("2022-08-16", "2024-04-24", "2025-07-04")),
  label = c("IRA\nAug 2022", "2024 LTLF\nApr 2024", "OBBBA\nJul 2025")
)

theme_report <- function(base = 11) {
  theme_minimal(base_size = base, base_family = FONT) +
    theme(
      plot.background   = element_rect(fill = SURFACE, colour = NA),
      panel.background  = element_rect(fill = SURFACE, colour = NA),
      panel.grid.minor  = element_blank(),
      panel.grid.major.x = element_blank(),
      panel.grid.major.y = element_line(colour = GRID, linewidth = 0.3),
      axis.line.x       = element_line(colour = AXIS, linewidth = 0.3),
      axis.ticks        = element_blank(),
      axis.text         = element_text(colour = MUTED, size = base - 2),
      axis.title        = element_text(colour = INK2, size = base - 1),
      plot.title        = element_text(colour = INK, face = "bold", size = base + 3, margin = margin(b = 2)),
      plot.subtitle     = element_text(colour = INK2, size = base, margin = margin(b = 10)),
      plot.caption      = element_text(colour = MUTED, size = base - 3, hjust = 0, margin = margin(t = 8)),
      plot.title.position = "plot", plot.caption.position = "plot",
      legend.position   = "top", legend.justification = "left", legend.title = element_blank(),
      legend.text       = element_text(colour = INK2, size = base - 1),
      legend.key.size   = unit(10, "pt"), legend.margin = margin(0, 0, 0, 0),
      strip.text        = element_text(colour = INK, face = "bold", size = base, hjust = 0),
      plot.margin       = margin(12, 16, 10, 12), legend.box.spacing = unit(4, "pt")
    )
}
theme_set(theme_report())
wrap_cap <- function(s, width = 165) paste(strwrap(s, width), collapse = "\n")

save_fig <- function(p, name, w = 10, h = 5.6, dpi = 200) {
  agg_png(file.path(fig_dir, paste0(name, ".png")), width = w, height = h, units = "in", res = dpi, background = SURFACE)
  print(p); invisible(dev.off())
  message("wrote ", name)
}

event_layer <- function(y_lab, size = 2.9, which = 1:3) {
  ev <- copy(EVENTS[which])
  ev[, `:=`(hj = 0, nudge = 20)]
  list(
    geom_vline(data = ev, aes(xintercept = date), colour = MUTED, linewidth = 0.35, linetype = "22", inherit.aes = FALSE),
    geom_text(data = ev, aes(x = date + nudge, y = y_lab, label = label, hjust = hj), colour = INK2, size = size, inherit.aes = FALSE,
              family = FONT, vjust = 1, lineheight = 0.9)
  )
}
x_years <- scale_x_date(breaks = as.Date(paste0(2019:2025, "-01-01")), date_labels = "%Y",
                        limits = as.Date(c("2018-12-15", "2026-01-15")), expand = expansion(0))
scale_tech_fill  <- scale_fill_manual(values = TECH_COL, breaks = TECH)
scale_tech_col   <- scale_colour_manual(values = TECH_COL, breaks = TECH)

# ---------------------------------------------------------------- data
panel <- fread(file.path(root, "data", "ercot_technology_month_panel.csv"))
panel[, date := as.Date(month_start)]
panel[, technology := factor(technology, levels = TECH)]
setorder(panel, technology, date)

# ================================================================ FIG 1: monthly MW, stacked
p1d <- copy(panel)[, mw_3m := frollmean(new_mw, 3, align = "center", fill = NA), by = technology]
p1d[is.na(mw_3m), mw_3m := new_mw]
p1d[, technology := factor(technology, levels = rev(TECH))]  # Solar bottom, Gas top
fig1 <- ggplot(p1d, aes(date, mw_3m / 1000, fill = technology)) +
  geom_area(alpha = 0.85, colour = SURFACE, linewidth = 0.35, position = position_stack()) +
  event_layer(y_lab = 10) +
  scale_tech_fill +
  scale_y_continuous(labels = label_number(accuracy = 1), expand = expansion(0), limits = c(0, 10.2), breaks = seq(0, 10, 2)) +
  x_years +
  labs(title = "Monthly new interconnection requests in ERCOT, by technology (GW)",
       subtitle = "New-entry MW per month, 3-month centered average. Stacked; standalone projects only.",
       x = NULL, y = "GW per month",
       caption = wrap_cap("Source: LBNL interconnection-queue project data, ERCOT, requests dated 2019-01 to 2025-12. Solar+Battery and Wind+Battery hybrids excluded (516 Solar+Battery projects, ~111 GW solar-side MW).")) +
  guides(fill = guide_legend(reverse = TRUE))
save_fig(fig1, "fig01_monthly_mw_stacked")

# ================================================================ FIG 2: monthly counts, small multiples
p2d <- copy(panel)[, cnt_6m := frollmean(new_project_count, 6, align = "center", fill = NA), by = technology]
ymax <- p2d[, .(y = max(new_project_count) * 1.12), by = technology]
ev2  <- CJ(technology = factor(TECH, levels = TECH), i = 1:3)[, `:=`(date = EVENTS$date[i], label = c("IRA", "LTLF 2024", "OBBBA")[i], hj = c(0, 0, 1)[i], nudge = c(25, 25, -25)[i])]
ev2  <- merge(ev2, ymax, by = "technology")
fig2 <- ggplot(p2d, aes(date, new_project_count)) +
  geom_col(aes(fill = technology), width = 26, alpha = 0.55) +
  geom_line(aes(y = cnt_6m), colour = INK, linewidth = 0.8, lineend = "round", na.rm = TRUE) +
  geom_vline(data = ev2, aes(xintercept = date), colour = MUTED, linewidth = 0.3, linetype = "22", inherit.aes = FALSE) +
  geom_text(data = ev2, aes(x = date + nudge, y = y, label = label, hjust = hj), colour = MUTED, size = 2.6, family = FONT, vjust = 1, inherit.aes = FALSE) +
  facet_wrap(~technology, ncol = 2, scales = "free_y") +
  scale_tech_fill + x_years +
  scale_y_continuous(expand = expansion(mult = c(0, 0.08)), breaks = breaks_pretty(n = 5), labels = label_number(accuracy = 1)) +
  labs(title = "Four technologies, four different regimes",
       subtitle = "New interconnection requests per month (bars) and 6-month centered average (line). Independent y-axes.",
       x = NULL, y = "Projects per month",
       caption = wrap_cap("Wind steps up after the IRA and stays up. Battery rises through 2023 and collapses after July 2025. Gas surges from mid-2024. Standalone Solar drifts slowly down.")) +
  theme(legend.position = "none", panel.spacing = unit(14, "pt"))
save_fig(fig2, "fig02_monthly_counts_facets", h = 6.2)

# ================================================================ FIG 3: annual composition + hybrid caveat
ann <- panel[, .(projects = sum(new_project_count), mw = sum(new_mw)), by = .(technology, year)]
ann[, `:=`(share_p = projects / sum(projects), share_mw = mw / sum(mw)), by = year]
ann_l <- melt(ann, id.vars = c("technology", "year"), measure.vars = c("share_p", "share_mw"), variable.name = "metric")
ann_l[, metric := factor(metric, levels = c("share_p", "share_mw"), labels = c("Share of projects", "Share of MW"))]
ann_l[, technology := factor(technology, levels = rev(TECH))]
ann_l[, lab := ifelse(value >= 0.07, percent(value, accuracy = 1), "")]
fig3a <- ggplot(ann_l, aes(factor(year), value, fill = technology)) +
  geom_col(width = 0.72, colour = SURFACE, linewidth = 0.6) +
  geom_text(aes(label = lab), position = position_stack(vjust = 0.5), colour = "white", size = 2.9, family = FONT) +
  facet_wrap(~metric) +
  scale_tech_fill + scale_y_continuous(labels = label_percent(), expand = expansion(0)) +
  labs(title = "Annual composition of new requests, standalone projects", x = NULL, y = NULL) +
  guides(fill = guide_legend(reverse = TRUE)) +
  theme(panel.grid.major.y = element_blank(), axis.line.x = element_blank())

hyb <- panel[technology == "Solar", .(`Standalone Solar` = sum(new_mw), `Solar+Battery hybrids (excluded)` = sum(memo_hybrid_mw1_excluded, na.rm = TRUE)), by = year]
hyb_l <- melt(hyb, id.vars = "year")
fig3b <- ggplot(hyb_l, aes(factor(year), value / 1000, fill = variable)) +
  geom_col(position = position_dodge(width = 0.75), width = 0.68) +
  scale_fill_manual(values = c("Standalone Solar" = TECH_COL[["Solar"]], "Solar+Battery hybrids (excluded)" = "#f5b89c")) +
  scale_y_continuous(expand = expansion(mult = c(0, 0.08))) +
  labs(title = "The Solar caveat: excluded hybrids exceed standalone Solar since 2023",
       x = NULL, y = "GW of new requests (solar side)",
       caption = wrap_cap("Hybrid exclusion keeps the panel consistent with earlier project work. 516 Solar+Battery projects / ~111 GW solar-side MW sit outside every model in this report.")) +
  theme(legend.position = "top")
fig3 <- fig3a / fig3b + plot_layout(heights = c(1.15, 1)) & theme(plot.background = element_rect(fill = SURFACE, colour = NA))
save_fig(fig3, "fig03_annual_composition", h = 8.4)

# ================================================================ FIG 4: CAPEX null
mc  <- fread(file.path(res, "model1_capex", "model_comparison.csv"))
m5c <- fread(file.path(res, "model5_integrated", "coefficient_table.csv"))
lov <- fread(file.path(res, "model1_capex", "leave_one_vintage_out.csv"))
het <- fread(file.path(res, "model1_capex", "heterogeneity_exploratory.csv"))
spec <- rbind(
  mc[model == "A1 base (tech FE + tech trends)", .(spec = "Scheme A: technology FE + trends", coef, lo = ci_lo_dk, hi = ci_hi_dk)],
  mc[model == "A2 base + quarter", .(spec = "Scheme A + quarter effects", coef, lo = ci_lo_dk, hi = ci_hi_dk)],
  mc[model == "B1 base (+ year FE)", .(spec = "Scheme B: + year fixed effects", coef, lo = ci_lo_dk, hi = ci_hi_dk)],
  mc[model == "B2 base + year FE + quarter", .(spec = "Scheme B + quarter effects", coef, lo = ci_lo_dk, hi = ci_hi_dk)],
  mc[model == "Lead placebo A (lead only)", .(spec = "Placebo: next vintage's CAPEX (lead)", coef, lo = ci_lo_dk, hi = ci_hi_dk)],
  m5c[model == "M5-5 with CAPEX" & term == "lcap", .(spec = "Model 5 integrated, CAPEX as control", coef, lo = ci_lo_dk, hi = ci_hi_dk)]
)
lov_l <- melt(lov, id.vars = c("dropped_vintage", "n"), variable.name = "scheme", value.name = "coef")
lov_l[, spec := ifelse(scheme == "coef_A1", "Scheme A, drop one ATB vintage (7 fits)", "Scheme B, drop one ATB vintage (7 fits)")]
row_order <- c(as.character(spec$spec), "Scheme A, drop one ATB vintage (7 fits)", "Scheme B, drop one ATB vintage (7 fits)")
spec[, spec := factor(spec, levels = rev(row_order))]
lov_l[, spec := factor(spec, levels = rev(row_order))]
fig4a <- ggplot() +
  geom_vline(xintercept = 0, colour = AXIS, linewidth = 0.5) +
  geom_errorbarh(data = spec, aes(y = spec, xmin = lo, xmax = hi), height = 0, colour = MUTED, linewidth = 0.8) +
  geom_point(data = spec, aes(y = spec, x = coef), colour = SEQ[3], size = 3.2) +
  geom_point(data = lov_l, aes(y = spec, x = coef), colour = SEQ[3], size = 2.4, alpha = 0.55, position = position_jitter(height = 0.12, seed = 1)) +
  scale_x_continuous(breaks = seq(-3, 3, 1)) +
  scale_y_discrete(drop = FALSE) +
  labs(title = "Real ATB CAPEX does not explain monthly queue entry",
       subtitle = "Pooled CAPEX elasticity of new-project counts across specifications (points; bars are 95% Driscoll-Kraay intervals).",
       x = "Elasticity of monthly entries to real 2030 CAPEX", y = NULL) +
  theme(panel.grid.major.y = element_line(colour = GRID, linewidth = 0.3), panel.grid.major.x = element_blank())
hetA <- het[model == "Heterogeneous A"]; hetA[, technology := factor(technology, levels = rev(TECH))]
fig4b <- ggplot(hetA, aes(y = technology, x = coef, colour = technology)) +
  geom_vline(xintercept = 0, colour = AXIS, linewidth = 0.5) +
  geom_errorbarh(aes(xmin = ci_lo_dk, xmax = ci_hi_dk), height = 0, linewidth = 0.8, colour = MUTED) +
  geom_point(size = 3.2) +
  annotate("text", x = 5.0, y = 4.45, label = "Gas entries rose while Gas CAPEX rose", colour = INK2, size = 3, family = FONT, hjust = 0.5) +
  scale_tech_col +
  labs(title = "Technology-specific CAPEX slopes", subtitle = "Scheme A, one slope per technology. Gas is wrong-signed; none is precise.",
       x = "Elasticity", y = NULL,
       caption = wrap_cap("Adding CAPEX to the trend model changes AIC by +0.4 (Scheme A) and +1.6 (integrated Model 5); the sign flips under year effects and across dropped ATB vintages.")) +
  theme(legend.position = "none", panel.grid.major.y = element_line(colour = GRID, linewidth = 0.3), panel.grid.major.x = element_blank())
fig4 <- fig4a / fig4b + plot_layout(heights = c(1.5, 1)) & theme(plot.background = element_rect(fill = SURFACE, colour = NA))
save_fig(fig4, "fig04_capex_null", h = 7.6)

# ================================================================ FIG 5: Wind IRA event study
es <- fread(file.path(res, "model2_policy", "event_study_coefficients.csv"))[technology == "Wind" & model == "M2 IRA event study"]
bin_lv <- c("m11_m7", "m6_m4", "m3_m1", "p0_p3", "p4_p6", "p7_p12", "p13_p18", "p19plus")
bin_lb <- c("-11 to -7", "-6 to -4", "-3 to -1", "0 to 3", "4 to 6", "7 to 12", "13 to 18", "19+")
es[, bin := factor(bin, levels = bin_lv, labels = bin_lb)]
es[, degenerate := coef < -10]
es_ok <- es[degenerate == FALSE]
es_ok[, post := grepl("^[0-9]", as.character(bin))]
fig5a <- ggplot(es_ok, aes(bin, irr)) +
  annotate("rect", xmin = 3.5, xmax = 8.6, ymin = 0.08, ymax = 90, fill = TECH_COL[["Wind"]], alpha = 0.06) +
  geom_hline(yintercept = 1, colour = AXIS, linewidth = 0.5) +
  geom_errorbar(aes(ymin = irr_lo_dk, ymax = irr_hi_dk), width = 0, colour = MUTED, linewidth = 0.8) +
  geom_point(aes(colour = post), size = 3.4) +
  geom_point(data = data.table(bin = factor("-6 to -4", levels = bin_lb), irr = 0.12), shape = 1, size = 3.4, colour = MUTED, stroke = 0.9) +
  annotate("text", x = 2, y = 0.16, label = "no Wind entries\nin this bin", colour = MUTED, size = 2.7, family = FONT, lineheight = 0.9, vjust = 0) +
  annotate("text", x = 3.6, y = 60, label = "IRA enacted (Aug 2022)", colour = INK2, size = 3, family = FONT, hjust = 0) +
  geom_vline(xintercept = 3.5, colour = MUTED, linewidth = 0.35, linetype = "22") +
  scale_colour_manual(values = c(`TRUE` = TECH_COL[["Wind"]], `FALSE` = GRAY_DE), guide = "none") +
  scale_y_log10(breaks = c(0.25, 0.5, 1, 2, 4, 8, 16, 32), labels = function(x) paste0("×", x), limits = c(0.08, 90)) +
  scale_x_discrete(drop = FALSE) +
  labs(title = "Wind entry after the IRA: a level shift with no positive pre-trend",
       subtitle = "Wind entries relative to the pre-IRA reference (July 2022 = ×1), by months since enactment. Negative-binomial event study, 95% DK intervals.",
       x = "Months relative to August 2022", y = "Entry rate relative to reference (log scale)")
pl <- fread(file.path(res, "model2_policy", "placebo_ira_anchor.csv"))[technology == "Wind"]
pl[, dAIC := AIC - AIC[placebo == "actual IRA"]]
pl[, lab := c("actual IRA (Aug 2022)", "-6 months (Feb 2022)", "+6 months (Feb 2023)", "-12 months (Aug 2021)", "storage-ITC date (Jan 2023)")[match(placebo, c("actual IRA", "IRA -6 months", "IRA +6 months", "pseudo-break -12 months", "storage ITC effective"))]]
pl[, lab := factor(lab, levels = rev(lab[order(dAIC)]))]
fig5b <- ggplot(pl, aes(dAIC, lab, fill = placebo == "actual IRA")) +
  geom_col(width = 0.6) +
  geom_text(aes(label = ifelse(dAIC == 0, "best fit", paste0("+", round(dAIC, 1)))), hjust = -0.15, colour = INK2, size = 3, family = FONT) +
  scale_fill_manual(values = c(`TRUE` = TECH_COL[["Wind"]], `FALSE` = GRAY_DE), guide = "none") +
  scale_x_continuous(expand = expansion(mult = c(0, 0.25))) +
  labs(title = "The true date fits best", subtitle = "AIC penalty of re-dating the Wind policy step (vs actual)", x = "ΔAIC vs actual IRA date", y = NULL,
       caption = wrap_cap("Level effect ×5.5 (IRR, jointly estimated in Model 5), post-IRA slope +4.7%/month. Explains ~47% (policy model) to ~71% (event study) of the 2023-H1 Wind excess over trend.")) +
  theme(panel.grid.major.y = element_blank(), panel.grid.major.x = element_line(colour = GRID, linewidth = 0.3), axis.line.x = element_blank())
fig5 <- fig5a / fig5b + plot_layout(heights = c(1.7, 1)) & theme(plot.background = element_rect(fill = SURFACE, colour = NA))
save_fig(fig5, "fig05_wind_ira_event_study", h = 8.2)

# ================================================================ FIG 6: Gas vs expected load growth
gm  <- fread(file.path(res, "model3_reliability", "gas_monthly_analysis_data.csv"))
gf  <- fread(file.path(res, "model3_reliability", "gas_fitted_monthly.csv"))
lt  <- fread(file.path(res, "model3_reliability", "ltlf_vintage_table.csv"))
gm[, date := as.Date(paste0(year_month, "-01"))]; gf[, date := as.Date(paste0(year_month, "-01"))]
lt_lab <- lt[, .(date = pmax(as.Date(developer_information_date), as.Date("2019-01-01")), g = ltlf_growth5, vintage)]
fig6a <- ggplot(gm, aes(date, ltlf_growth5)) +
  geom_step(colour = TECH_COL[["Gas"]], linewidth = 1.1, direction = "hv") +
  geom_point(data = lt_lab, aes(date, g), colour = TECH_COL[["Gas"]], size = 2.6) +
  geom_text(data = lt_lab[vintage <= 2023], aes(date, g, label = paste0("'", substr(vintage, 3, 4))), colour = MUTED, size = 2.6, family = FONT, vjust = -1.1) +
  annotate("text", x = as.Date("2024-03-01"), y = 0.42, label = "2024 vintage: expected 5-yr peak\ngrowth jumps from ~8% to ~64%", colour = INK2, size = 3, family = FONT, hjust = 1, lineheight = 0.9) +
  annotate("segment", x = as.Date("2024-03-08"), xend = as.Date("2024-04-18"), y = 0.42, yend = 0.42, colour = INK2, linewidth = 0.3) +
  event_layer(y_lab = 0.80, which = 1:3, size = 2.7) +
  x_years + scale_y_continuous(labels = label_percent(accuracy = 1), limits = c(0, 0.8), breaks = seq(0, 0.8, 0.2), expand = expansion(0)) +
  labs(title = "Gas entry and ERCOT's expected load growth", subtitle = "A. Expected 5-year peak-load growth in the current ERCOT Long-Term Load Forecast (by vintage, dated to developer availability)",
       x = NULL, y = "Expected 5-yr peak growth")
fits <- melt(gf[, .(date, `Trend only` = fit_G0, `Trend + expected load growth` = fit_G2)], id.vars = "date")
spk  <- gf[year_month %in% c("2024-07", "2025-07"), .(date, new_project_count)]
fig6b <- ggplot() +
  geom_col(data = gf, aes(date, new_project_count), fill = TECH_COL[["Gas"]], alpha = 0.35, width = 26) +
  geom_line(data = fits, aes(date, value, colour = variable, linetype = variable), linewidth = 1, lineend = "round") +
  geom_text(data = spk, aes(date, new_project_count, label = paste0(format(date, "%b %Y"), ": ", new_project_count, " projects\n(unexplained)")), colour = INK2, size = 2.7, family = FONT, vjust = -0.3, lineheight = 0.9) +
  scale_colour_manual(values = c(`Trend only` = MUTED, `Trend + expected load growth` = TECH_COL[["Gas"]])) +
  scale_linetype_manual(values = c(`Trend only` = "22", `Trend + expected load growth` = "solid")) +
  x_years + scale_y_continuous(limits = c(0, 11.5), breaks = seq(0, 10, 2), expand = expansion(0)) +
  labs(subtitle = "B. Monthly Gas requests (bars) with negative-binomial fitted rates", x = NULL, y = "Gas projects per month",
       caption = wrap_cap("+0.139 per +10 pp expected growth (IRR 1.149). The observed +56 pp step implies ~2.2× expected monthly Gas entries. Caveat: Gas was already rising six months before the vintage was published, earlier pseudo-break dates fit as well, and the regime coincides with Texas dispatchable-generation policy.")) +
  theme(legend.position = "top")
fig6 <- fig6a / fig6b + plot_layout(heights = c(1, 1.25)) & theme(plot.background = element_rect(fill = SURFACE, colour = NA))
save_fig(fig6, "fig06_gas_load_growth", h = 8.2)

# ================================================================ FIG 7: Gas size story
gs <- fread(file.path(res, "model3_reliability", "gas_size_decomposition_halfyear.csv"))
gs[, regime := ifelse(half >= "2024H1", "2024-25 regime", "2019-23")]
gs[, half_lab := sub("H", "-H", half)]
gs[, half_lab := factor(half_lab, levels = half_lab)]
col7 <- c(`2024-25 regime` = TECH_COL[["Gas"]], `2019-23` = GRAY_DE)
fig7a <- ggplot(gs, aes(half_lab, projects, fill = regime)) + geom_col(width = 0.7) +
  geom_text(aes(label = projects), vjust = -0.4, colour = INK2, size = 3, family = FONT) +
  scale_fill_manual(values = col7) + scale_y_continuous(expand = expansion(mult = c(0, 0.15))) +
  labs(title = "The Gas surge is more projects and bigger projects", subtitle = "A. Gas requests per half-year", x = NULL, y = "Projects") +
  theme(legend.position = "top", axis.text.x = element_text(angle = 45, hjust = 1))
fig7b <- ggplot(gs, aes(half_lab, mw_per_project, fill = regime)) + geom_col(width = 0.7) +
  geom_text(aes(label = round(mw_per_project)), vjust = -0.4, colour = INK2, size = 3, family = FONT) +
  scale_fill_manual(values = col7, guide = "none") + scale_y_continuous(expand = expansion(mult = c(0, 0.15))) +
  labs(subtitle = "B. Average MW per Gas request", x = NULL, y = "MW per project") +
  theme(axis.text.x = element_text(angle = 45, hjust = 1))
fig7c <- ggplot(gs, aes(half_lab, mw / 1000, fill = regime)) + geom_col(width = 0.7) +
  geom_text(aes(label = sprintf("%.1f", mw / 1000)), vjust = -0.4, colour = INK2, size = 3, family = FONT) +
  scale_fill_manual(values = col7, guide = "none") + scale_y_continuous(expand = expansion(mult = c(0, 0.15))) +
  labs(subtitle = "C. Total Gas MW requested (GW)", x = NULL, y = "GW",
       caption = wrap_cap("2025-H2: 25 projects, 16.5 GW, ~660 MW each. In 2023 the typical Gas request was ~250-290 MW; from 2024 it is ~650 MW in the largest half-years. PPML on MW confirms the load-growth association carries over to capacity.")) +
  theme(axis.text.x = element_text(angle = 45, hjust = 1))
fig7 <- fig7a / fig7b / fig7c & theme(plot.background = element_rect(fill = SURFACE, colour = NA))
save_fig(fig7, "fig07_gas_projects_and_size", h = 9)

# ================================================================ FIG 8: Battery saturation
bm <- fread(file.path(res, "model4_battery_market", "battery_monthly_analysis_data.csv"))
bm[, date := as.Date(paste0(year_month, "-01"))]
nest <- fread(file.path(res, "model5_integrated", "fitted_monthly_nested.csv"))[technology == "Battery"]
nest[, date := as.Date(paste0(year_month, "-01"))]
fig8a <- ggplot(bm, aes(date, storage_gw)) +
  geom_area(fill = TECH_COL[["Battery"]], alpha = 0.12) +
  geom_line(colour = TECH_COL[["Battery"]], linewidth = 1.1, lineend = "round") +
  geom_text(data = bm[year_month %in% c("2023-01", "2024-01", "2025-01", "2025-12")], aes(label = paste0(round(storage_gw, 1), " GW")), colour = INK2, size = 2.8, family = FONT, vjust = -0.7, hjust = 1.05) +
  event_layer(y_lab = 17.3, size = 2.7) +
  x_years + scale_y_continuous(limits = c(0, 17.5), breaks = seq(0, 15, 5), expand = expansion(0)) +
  labs(title = "Battery: the market filled up, revenues collapsed, then entry collapsed",
       subtitle = "A. Installed ERCOT battery storage (GW, operating)", x = NULL, y = "GW installed")
fig8b <- ggplot(bm, aes(date, best_any_as_price)) +
  geom_line(colour = TECH_COL[["Battery"]], linewidth = 1.1, lineend = "round") +
  annotate("text", x = as.Date("2021-03-01"), y = 900, label = "Winter Storm Uri", colour = MUTED, size = 2.7, family = FONT, hjust = 0) +
  annotate("text", x = as.Date("2023-09-01"), y = 130, label = "2023-H2 avg: $55.8", colour = INK2, size = 2.8, family = FONT, hjust = 0.5) +
  annotate("text", x = as.Date("2024-10-01"), y = 1.7, label = "2024-H2 avg: $4.9", colour = INK2, size = 2.8, family = FONT, hjust = 0.5) +
  x_years + scale_y_log10(breaks = c(1, 3, 10, 30, 100, 300, 1000), labels = label_dollar(accuracy = 1)) +
  labs(subtitle = "B. Best ancillary-service clearing price available to storage ($/MW-h, monthly average, log scale)", x = NULL, y = "$/MW-h")
nf <- melt(nest[, .(date, `Trend baseline` = fit_M0, `+ installed storage (saturation)` = fit_M3, `+ July-2025 step (final)` = fit_M4)], id.vars = "date")
fig8c <- ggplot() +
  geom_col(data = nest, aes(date, new_project_count), fill = TECH_COL[["Battery"]], alpha = 0.35, width = 26) +
  geom_line(data = nf, aes(date, value, colour = variable, linetype = variable), linewidth = 1, lineend = "round") +
  annotate("label", x = as.Date("2019-02-01"), y = 37, hjust = 0, vjust = 1, family = FONT, size = 2.9, colour = INK2, fill = SURFACE, label.size = 0.2, label.r = unit(3, "pt"),
           label = "2025-H2 Battery requests\nobserved  23\ntrend baseline  144\n+ saturation  42\n+ July-2025 step  23") +
  scale_colour_manual(values = c(`Trend baseline` = MUTED, `+ installed storage (saturation)` = SEQ[2], `+ July-2025 step (final)` = TECH_COL[["Battery"]])) +
  scale_linetype_manual(values = c(`Trend baseline` = "22", `+ installed storage (saturation)` = "solid", `+ July-2025 step (final)` = "solid")) +
  x_years + scale_y_continuous(limits = c(0, 38), breaks = seq(0, 30, 10), expand = expansion(0)) +
  labs(subtitle = "C. Monthly Battery requests (bars) and nested Model 5 fitted rates", x = NULL, y = "Battery projects per month",
       caption = wrap_cap("Installed storage: -0.24 per GW jointly (IRR 0.79; ~21% fewer expected entries per added GW), ΔAIC -61 in the integrated model, best out-of-sample predictor in the project. Saturation explains ~84% of the 2025-H2 shortfall; the July-2025 step closes the remainder and dates it. Ancillary prices are absorbed once storage is included; arbitrage explains nothing.")) +
  theme(legend.position = "top")
fig8 <- fig8a / fig8b / fig8c + plot_layout(heights = c(0.85, 0.85, 1.4)) & theme(plot.background = element_rect(fill = SURFACE, colour = NA))
save_fig(fig8, "fig08_battery_saturation", h = 10.5)

# ================================================================ FIG 9: mechanism x technology matrix
mx <- rbindlist(list(
  data.table(mech = "CAPEX (real ATB)",              Solar = "null",        Wind = "weak",   Battery = "weak",     Gas = "contradicted"),
  data.table(mech = "Relative / policy-adjusted LCOE", Solar = "null",      Wind = "moderate", Battery = "na",     Gas = "na"),
  data.table(mech = "Federal policy (IRA 2022, OBBBA 2025)", Solar = "null", Wind = "strong", Battery = "moderate", Gas = "null"),
  data.table(mech = "ERCOT expected load growth (LTLF)", Solar = "null",    Wind = "null",   Battery = "contradicted", Gas = "moderate"),
  data.table(mech = "Reliability / reserve margin (CDR)", Solar = "null",   Wind = "null",   Battery = "contradicted", Gas = "null"),
  data.table(mech = "Installed battery saturation",   Solar = "null",        Wind = "null",   Battery = "strong",   Gas = "weak"),
  data.table(mech = "Ancillary-service prices",       Solar = "null",        Wind = "null",   Battery = "weak",     Gas = "null"),
  data.table(mech = "Energy arbitrage",               Solar = "na",          Wind = "na",     Battery = "null",     Gas = "na")
))
notes <- rbindlist(list(
  data.table(mech = "CAPEX (real ATB)",              Solar = "slope ≈ 0",   Wind = "sign unstable", Battery = "sign flips w/ year FE", Gas = "entries rose as\nCAPEX rose"),
  data.table(mech = "Relative / policy-adjusted LCOE", Solar = "no slope",  Wind = "r = 0.82 with\nWind share (n=5)", Battery = "no storage LCOE", Gas = "no Gas LCOE"),
  data.table(mech = "Federal policy (IRA 2022, OBBBA 2025)", Solar = "bins within ±0.3", Wind = "×5.5 from Sep 2022\nbeats placebos", Battery = "IRA ≈ 0;\nJul-2025 step ×0.34", Gas = "TEF terms p = 0.57"),
  data.table(mech = "ERCOT expected load growth (LTLF)", Solar = "−0.03",  Wind = "+0.07",  Battery = "regime coincides\nwith collapse", Gas = "+0.139 per 10 pp\n×2.2 for +56 pp"),
  data.table(mech = "Reliability / reserve margin (CDR)", Solar = "—",     Wind = "—",      Battery = "+0.03/pp coincidence", Gas = "ΔAIC ≥ 0 for\nall PRM series"),
  data.table(mech = "Installed battery saturation",   Solar = "+0.01/GW",    Wind = "+0.06/GW", Battery = "−0.24/GW, ΔAIC −61\nbest OOS predictor", Gas = "+0.09/GW = Gas\nregime, not cause"),
  data.table(mech = "Ancillary-service prices",       Solar = "−0.05",       Wind = "−0.08",  Battery = "lags 4–12 m only;\nabsorbed by storage", Gas = "−0.02"),
  data.table(mech = "Energy arbitrage",               Solar = "not tested",  Wind = "not tested", Battery = "ΔAIC ≤ 4", Gas = "not tested")
))
mx_l <- melt(mx, id.vars = "mech", variable.name = "technology", value.name = "strength")
nt_l <- melt(notes, id.vars = "mech", variable.name = "technology", value.name = "note")
mx_l <- merge(mx_l, nt_l, by = c("mech", "technology"))
mx_l[, mech := factor(mech, levels = rev(mx$mech))]
mx_l[, technology := factor(technology, levels = TECH)]
mx_l[, strength := factor(strength, levels = c("contradicted", "null", "weak", "moderate", "strong", "na"),
                          labels = c("Contradicted", "No evidence", "Weak / mixed", "Moderate", "Strong", "Not applicable"))]
str_col <- c(Contradicted = "#f2b3b2", `No evidence` = "#f0efec", `Weak / mixed` = "#b7d3f6", Moderate = "#6da7ec", Strong = "#1c5cab", `Not applicable` = SURFACE)
mx_l[, txt := ifelse(strength == "Strong", "white", INK2)]
fig9 <- ggplot(mx_l, aes(technology, mech, fill = strength)) +
  geom_tile(colour = SURFACE, linewidth = 2, width = 0.97, height = 0.92) +
  geom_tile(data = mx_l[strength == "Not applicable"], fill = NA, colour = GRID, linewidth = 0.4, width = 0.97, height = 0.92) +
  geom_text(aes(label = note, colour = txt), size = 2.7, family = FONT, lineheight = 0.92) +
  scale_colour_identity() +
  scale_fill_manual(values = str_col, breaks = names(str_col), drop = FALSE) +
  scale_x_discrete(position = "top", expand = expansion(0)) + scale_y_discrete(expand = expansion(0)) +
  labs(title = "What explains what: evidence by mechanism and technology",
       subtitle = "Each mechanism loads on one technology. Cell text: headline estimate from Models 1-5 (negative-binomial monthly entry models).",
       x = NULL, y = NULL,
       caption = wrap_cap("Wind = policy step (IRA). Gas = expectations regime (LTLF). Battery = saturation + policy date (OBBBA). Solar = slow trend, no mechanism (hybrid exclusion caveat). Common-slope pooled tests are rejected (LR p < 0.001): no single economic variable drives the composition.")) +
  guides(fill = guide_legend(nrow = 1, override.aes = list(colour = GRID, linewidth = 0.3))) +
  theme(panel.grid.major.y = element_blank(), axis.line.x = element_blank(),
        axis.text.x = element_text(colour = INK, face = "bold", size = 11), axis.text.y = element_text(colour = INK, size = 10, hjust = 1))
save_fig(fig9, "fig09_mechanism_matrix", h = 7.4)

# ================================================================ FIG A1: out-of-sample honesty
oos <- fread(file.path(res, "model5_integrated", "oos_expanding_window.csv"))[technology == "all" & model %in% c("trend", "single Battery storage", "final integrated")]
oos[, model := factor(model, levels = c("trend", "single Battery storage", "final integrated"), labels = c("Trend baseline", "Battery storage only", "Final integrated"))]
figA1 <- ggplot(oos, aes(factor(test_year), MAE, fill = model)) +
  geom_col(position = position_dodge(width = 0.72), width = 0.66) +
  geom_text(aes(label = round(MAE, 1)), position = position_dodge(width = 0.72), vjust = -0.4, colour = INK2, size = 3, family = FONT) +
  scale_fill_manual(values = c(`Trend baseline` = GRAY_DE, `Battery storage only` = TECH_COL[["Battery"]], `Final integrated` = SEQ[3])) +
  scale_y_continuous(expand = expansion(mult = c(0, 0.12))) +
  labs(title = "Out-of-sample: only installed storage forecasts",
       subtitle = "Mean absolute error of monthly counts, all four technologies, expanding-window forecast of each held-out year",
       x = "Held-out year", y = "MAE (projects per month)",
       caption = wrap_cap("The integrated model fails in 2024 because the Gas load-growth term must extrapolate from ~7-12% expected growth vintages into the unprecedented ~64% regime. The storage-only model is best in every year."))
save_fig(figA1, "figA1_out_of_sample", h = 5.2)

message("done: ", length(list.files(fig_dir, pattern = "png$")), " figures in ", fig_dir)
