source("analysis/B00_common.R")
p <- build_panel()

# ---------- Exhibit 3: national technology mix, counts ----------
mix <- p %>% count(yr, tech6) %>% group_by(yr) %>% mutate(share=n/sum(n), tot=sum(n)) %>% ungroup()
lab <- mix %>% arrange(yr, tech6) %>% group_by(yr) %>%
  mutate(pos = 1 - (cumsum(share) - share/2)) %>% ungroup() %>%
  filter(yr %in% c(2019,2025), tech6 %in% c("Solar","Battery","Gas"))
f3 <- ggplot(mix, aes(factor(yr), share, fill=tech6)) +
  geom_col(width=0.72, colour=SURF, linewidth=0.9) +
  geom_text(data=lab, aes(y=pos, label=percent(share, accuracy=0.1)), colour="white", size=3.1, fontface="bold") +
  scale_fill_manual(values=PAL, breaks=TECH_ORDER) +
  scale_y_continuous(labels=percent, expand=expansion(mult=c(0,0.02))) +
  labs(title="Solar's share of new U.S. interconnection requests halved; gas tripled off a low base",
       subtitle="Share of interconnection requests by technology and year of request. Counts, not capacity. Hybrid = any co-located\nmulti-technology request (91% Solar+Battery); it is kept separate rather than split into its components.",
       x=NULL, y="Share of requests filed that year",
       caption=paste0(SRC, "\n", CAV,
       "\nAnnual totals: 2,329 / 2,569 / 3,135 / 3,435 / 3,400 / 2,603 / 2,323. These reconcile exactly with LBNL's own published annual counts (sheet '05. Annual Requests').",
       "\nComposition in any year reflects which markets had an open application window that year - see Figure 1. A request is not installed capacity - see Figure 11.")) +
  theme_grid()
save_fig(f3, "F03_national_tech_mix.png", 9.4, 5.6)
save_tab(mix %>% transmute(request_year=yr, technology=tech6, requests=n, share=round(share,4), year_total=tot), "E03_national_tech_mix.csv")

# ---------- Exhibit 4: ERCOT-only (continuously open market) ----------
e <- p %>% filter(region=="ERCOT") %>% count(yr, tech6) %>% group_by(yr) %>% mutate(share=n/sum(n)) %>% ungroup()
f4 <- ggplot(e, aes(factor(yr), share, fill=tech6)) +
  geom_col(width=0.72, colour=SURF, linewidth=0.9) +
  scale_fill_manual(values=PAL, breaks=TECH_ORDER) +
  scale_y_continuous(labels=percent, expand=expansion(mult=c(0,0.02))) +
  labs(title="The same shift appears in ERCOT, the one market with no application window at all",
       subtitle="ERCOT interconnection requests by technology and year. ERCOT accepts requests continuously, so its annual composition\ncannot be produced by window timing. Solar 48% -> 18%; storage-inclusive requests (Battery + Hybrid) 16% -> 69% (2024) -> 62%; Gas 7% -> 9%.",
       x=NULL, y="Share of ERCOT requests filed that year",
       caption=paste0(SRC, "\nPopulation: ERCOT interconnection requests with a valid request date, 2019-2025 (n = 2,535). Annual totals: 245 / 235 / 329 / 378 / 470 / 491 / 387.",
       "\nERCOT's effective filing months per year is 9.8-11.4 out of 12 in every year of the window (Figure 2), the highest of any region.")) +
  theme_grid()
save_fig(f4, "F04_ercot_tech_mix.png", 9.4, 5.6)
save_tab(e %>% transmute(request_year=yr, technology=tech6, requests=n, share=round(share,4)), "E04_ercot_tech_mix.csv")

# ---------- Exhibit 5: gas, three panels ----------
g <- p %>% filter(tech6=="Gas") %>% group_by(yr) %>%
  summarise(`Requests filed`=n(), `Requested capacity (GW)`=sum(mw1,na.rm=TRUE)/1000,
            `Median request size (MW)`=median(mw1,na.rm=TRUE), .groups="drop") %>%
  pivot_longer(-yr, names_to="metric", values_to="v") %>%
  mutate(metric=factor(metric, levels=c("Requests filed","Requested capacity (GW)","Median request size (MW)")))
f5 <- ggplot(g, aes(yr, v)) +
  geom_line(colour=PAL[["Gas"]], linewidth=1.1) + geom_point(colour=PAL[["Gas"]], size=2.4) +
  geom_text(aes(label=ifelse(yr %in% c(2021,2025), round(v,ifelse(metric=="Requested capacity (GW)",0,0)), "")),
            vjust=-1.05, size=3.2, colour=INK2) +
  facet_wrap(~metric, scales="free_y", nrow=1) +
  scale_x_continuous(breaks=c(2019,2021,2023,2025)) +
  scale_y_continuous(expand=expansion(mult=c(0.08,0.22)), limits=function(l) c(0, l[2])) +
  labs(title="Gas is the largest change in the U.S. queue: more requests, far more capacity, much bigger units",
       subtitle="Standalone natural gas interconnection requests, 2019-2025. Requested capacity uses the mw_1 field, which for a\nstandalone gas request is the full plant rating. Median unit size rose from 99 MW (2021) to 408 MW (2025).",
       x=NULL, y=NULL,
       caption=paste0(SRC, "\nPopulation: requests whose LBNL type_clean is exactly 'Gas' (excludes Gas+Battery and other gas hybrids), 2019-2025 (n = 946).",
       "\nIn 2025 gas accounted for 156 GW of requested capacity, more than standalone battery (104 GW) or standalone solar (97 GW). A request is not installed capacity:",
       "\namong 2019-2022 gas requests 24% are now operational, against 4% of solar and 3% of battery requests (Figure 11).")) +
  theme_grid()
save_fig(f5, "F05_gas.png", 9.8, 4.9)
save_tab(p %>% filter(tech6=="Gas") %>% group_by(request_year=yr) %>%
  summarise(requests=n(), requested_gw=round(sum(mw1,na.rm=TRUE)/1000,1), median_mw=round(median(mw1,na.rm=TRUE),1),
            requests_ge_500mw=sum(mw1>=500,na.rm=TRUE), .groups="drop"), "E05_gas_trend.csv")
cat("B02 done\n")
