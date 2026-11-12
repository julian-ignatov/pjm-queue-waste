# B00: shared setup for national queue research exhibits
suppressPackageStartupMessages({
  library(dplyr); library(tidyr); library(lubridate); library(ggplot2); library(scales); library(ragg)
})
OUT_FIG <- "reports/figures"; OUT_TAB <- "reports/exhibits"
dir.create(OUT_FIG, recursive=TRUE, showWarnings=FALSE); dir.create(OUT_TAB, recursive=TRUE, showWarnings=FALSE)

# --- Palette: dataviz reference categorical palette (light mode), fixed slot order.
# Slots 1-5 assigned to technologies in the validated adjacent order; neutral for "Other".
PAL <- c("Battery"="#2a78d6", "Gas"="#eb6834", "Wind"="#1baf7a",
         "Solar"="#eda100",  "Hybrid"="#e87ba4", "Other Technology"="#8c8c85")
TECH_ORDER <- c("Battery","Gas","Wind","Solar","Hybrid","Other Technology")
INK1 <- "#0b0b0b"; INK2 <- "#52514e"; INK3 <- "#87867e"; SURF <- "#fcfcfb"; GRID <- "#e6e5e0"

theme_grid <- function(base=11) {
  theme_minimal(base_size=base) +
    theme(plot.background=element_rect(fill=SURF, colour=NA),
          panel.background=element_rect(fill=SURF, colour=NA),
          panel.grid.minor=element_blank(),
          panel.grid.major=element_line(colour=GRID, linewidth=0.35),
          axis.text=element_text(colour=INK2), axis.title=element_text(colour=INK2, size=base-1),
          plot.title=element_text(colour=INK1, face="bold", size=base+3, margin=margin(b=3)),
          plot.subtitle=element_text(colour=INK2, size=base-0.5, margin=margin(b=10)),
          plot.caption=element_text(colour=INK3, size=base-2.5, hjust=0, margin=margin(t=10)),
          legend.text=element_text(colour=INK2), legend.title=element_blank(),
          legend.position="top", legend.justification="left", legend.margin=margin(b=0),
          strip.text=element_text(colour=INK1, face="bold", size=base-0.5),
          plot.margin=margin(12,16,10,12))
}
save_fig <- function(p, file, w=9.2, h=5.6) {
  agg_png(file.path(OUT_FIG, file), width=w, height=h, units="in", res=200, background=SURF)
  print(p); invisible(dev.off()); cat("  wrote", file, "\n")
}
save_tab <- function(d, file) { write.csv(d, file.path(OUT_TAB, file), row.names=FALSE); cat("  wrote", file, "\n") }

SRC <- "Source: LBNL/Interconnection.fyi, Queued Up interconnection queue data file through year-end 2025, sheet '03. Complete Queue Data'."
CAV <- "Population: all transmission-connected interconnection requests with a valid request date, 2019-01-01 to 2025-12-31 (n = 19,794)."

# --- Build the project-level research panel from a corrected re-import of the source workbook
build_panel <- function() {
  fix <- readRDS("analysis/output/LBNL_raw_fixed.rds")
  fix %>% mutate(
    request_date = as.Date(q_date), yr = year(request_date), mo = floor_date(request_date, "month"),
    is_hybrid = !is.na(type_2),
    tech6 = factor(case_when(type_clean=="Solar"~"Solar", type_clean=="Wind"~"Wind",
                             type_clean=="Battery"~"Battery", type_clean=="Gas"~"Gas",
                             is_hybrid~"Hybrid", TRUE~"Other Technology"), levels=TECH_ORDER),
    has_battery = grepl("Battery", type_clean),
    mw1 = if_else(mw_1 < 0, NA_real_, as.numeric(mw_1)),
    mw_obs_total = rowSums(cbind(mw1, mw_2, mw_3), na.rm=TRUE),
    mw_obs_total = if_else(is.na(mw1) & is.na(mw_2) & is.na(mw_3), NA_real_, mw_obs_total)
  ) %>% filter(!is.na(request_date), request_date >= as.Date("2019-01-01"), request_date < as.Date("2026-01-01"))
}
