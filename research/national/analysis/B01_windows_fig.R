source("analysis/B00_common.R")
p <- build_panel()
allm <- seq(as.Date("2019-01-01"), as.Date("2025-12-01"), by="month")

# ---------- Exhibit 1: regional filing calendar ----------
grid <- expand_grid(region=sort(unique(p$region)), mo=allm) %>%
  left_join(count(p, region, mo, name="n"), by=c("region","mo")) %>%
  mutate(n=coalesce(n,0L))
# regime label per region-month, from verified process documentation (see report Section 4)
regime <- function(rg, m) {
  y <- year(m)
  dplyr::case_when(
    rg=="CAISO" & m >= as.Date("2023-05-01") ~ "closed",
    rg=="CAISO" & m >= as.Date("2021-05-01") & m < as.Date("2023-04-01") ~ "closed",
    rg=="PJM"   & m >= as.Date("2023-08-01") ~ "closed",
    rg=="NYISO" & m >= as.Date("2024-10-15") ~ "closed",
    rg=="ISO-NE"& m >= as.Date("2025-01-01") ~ "closed",
    TRUE ~ "open/unverified")
}
grid <- grid %>% mutate(state = regime(region, mo))
ord <- c("ERCOT","Southeast","West","MISO","SPP","NYISO","ISO-NE","PJM","CAISO")
grid$region <- factor(grid$region, levels=rev(ord))

f1 <- ggplot(grid, aes(mo, region)) +
  geom_tile(aes(fill=pmin(n,300)), colour=SURF, linewidth=0.35) +
  geom_tile(data=filter(grid, state=="closed", n==0), fill="#f2f1ec", colour=SURF, linewidth=0.35) +
  geom_point(data=filter(grid, state=="closed", n==0), size=0.35, colour="#c9c8c1") +
  scale_fill_gradientn(colours=c("#f7f6f2","#cfe0f4","#7fb0e6","#2a78d6","#14396a"),
                       values=rescale(c(0,10,50,140,300)), limits=c(0,300),
                       breaks=c(0,50,150,300), labels=c("0","50","150","300+"),
                       name="New interconnection requests in month") +
  scale_x_date(date_breaks="1 year", date_labels="%Y", expand=expansion(mult=0.004)) +
  guides(fill=guide_colourbar(barwidth=13, barheight=0.5, title.position="top", title.vjust=1)) +
  labs(title="Monthly interconnection requests are set by administrative windows, not by demand",
       subtitle="Requests by LBNL region and month of request date, 2019-2025. Stippled cells are months in a documented\nclosed application window (CAISO, PJM, NYISO, ISO-NE); an empty cell elsewhere is unverified, not a measured zero.",
       x=NULL, y=NULL,
       caption=paste0(SRC, "\n", CAV,
       "\nWindow status from ISO/RTO and FERC filings (CAISO Cluster 15/16; PJM transition from 2023-07-10; NYISO transition cluster window 2024-08-01 to 2024-10-14;\nISO-NE Order 2023 transition effective 2025-05-03). Colour is capped at 300 requests; MISO 2022-09 (852) and MISO 2024-04 (544) exceed the cap.")) +
  theme_grid() + theme(panel.grid.major.y=element_blank(), legend.position="top")
save_fig(f1, "F01_filing_windows.png", 10.2, 5.9)

t1 <- grid %>% mutate(yr=year(mo)) %>% group_by(region, yr) %>%
  summarise(requests=sum(n), months_with_any_request=sum(n>0),
            months_documented_closed=sum(state=="closed"),
            largest_month_share=round(max(n)/pmax(sum(n),1),3), .groups="drop") %>% arrange(region, yr)
save_tab(t1, "E01_filing_window_diagnostics.csv")

# ---------- Exhibit 1b: concentration index ----------
conc <- p %>% count(region, yr, mo) %>% group_by(region, yr) %>%
  summarise(requests=sum(n), hhi=sum((n/sum(n))^2), .groups="drop") %>%
  mutate(eff_months = 1/hhi)
f1b <- ggplot(conc, aes(yr, eff_months, group=region)) +
  geom_hline(yintercept=12, colour=GRID, linewidth=0.6) +
  geom_line(colour=INK3, linewidth=0.7) + geom_point(size=1.8, colour="#2a78d6") +
  facet_wrap(~factor(region, levels=ord), nrow=2) +
  scale_y_continuous(limits=c(0,12.5), breaks=c(1,6,12)) +
  scale_x_continuous(breaks=c(2019,2022,2025), labels=c("2019","2022","2025"), expand=expansion(mult=0.14)) +
  theme(axis.text.x=element_text(size=8)) +
  labs(title="Only ERCOT files continuously; every other market batches",
       subtitle="Effective number of filing months per year (inverse Herfindahl of monthly request counts). 12 = requests spread evenly\nacross the calendar; 1 = the entire year's requests arrive in a single month.",
       x=NULL, y="Effective filing months per year",
       caption=paste0(SRC, "\n", CAV, "\nYears in which a market received no requests at all (CAISO 2024-2025) are omitted; a value of 1.0 for CAISO 2022, PJM 2024, NYISO 2025 and ISO-NE 2025\nreflects a handful of residual records, not an active window.")) +
  theme_grid()
save_fig(f1b, "F02_filing_concentration.png", 9.6, 5.4)
save_tab(conc %>% mutate(hhi=round(hhi,3), eff_months=round(eff_months,2)), "E02_filing_concentration.csv")
cat("B01 done\n")
