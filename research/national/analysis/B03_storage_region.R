source("analysis/B00_common.R")
p <- build_panel()

# ---------- Exhibit 6: storage participation ----------
st <- p %>% mutate(cls = case_when(type_clean=="Battery" ~ "Standalone battery",
                                   type_clean=="Solar+Battery" ~ "Solar + battery",
                                   has_battery ~ "Other battery hybrid",
                                   TRUE ~ "No storage component")) %>%
  count(yr, cls)
rate <- p %>% group_by(yr) %>% summarise(pct=mean(has_battery), .groups="drop")
rate_e <- p %>% filter(region=="ERCOT") %>% group_by(yr) %>% summarise(pct=mean(has_battery), .groups="drop") %>% mutate(g="ERCOT only")
rate_n <- rate %>% mutate(g="All U.S. regions")
rr <- bind_rows(rate_n, rate_e)
f6 <- ggplot(rr, aes(yr, pct, colour=g)) +
  geom_line(linewidth=1.1) + geom_point(size=2.3) +
  geom_text(data=filter(rr, yr==2023), aes(label=g), vjust=-1.4, hjust=0.5, size=3.3, show.legend=FALSE, fontface="bold") +
  scale_colour_manual(values=c("All U.S. regions"="#2a78d6","ERCOT only"="#4a3aa7"), guide="none") +
  scale_y_continuous(labels=percent, limits=c(0,0.8), expand=expansion(mult=c(0,0.02))) +
  scale_x_continuous(breaks=2019:2025) +
  labs(title="Storage entered most of the queue, then receded",
       subtitle="Share of interconnection requests that include a battery component, either standalone or co-located. The peak is 2023
nationally and 2024 in ERCOT - the difference is CAISO, whose storage-heavy April 2023 window was its last.",
       x=NULL, y="Share of requests including storage",
       caption=paste0(SRC, "\n", CAV,
       "\nA battery component is any request whose type_clean contains 'Battery'. The national series is affected by which markets had open windows each year: CAISO,",
       "\nwhose requests are ~90% storage-inclusive, contributed 594 requests in 2023 and none in 2024-2025. The ERCOT series is free of that effect.")) +
  theme_grid()
save_fig(f6, "F06_storage_participation.png", 9.4, 5.2)
save_tab(st %>% pivot_wider(names_from=cls, values_from=n, values_fill=0) %>%
           left_join(rate %>% transmute(yr, share_with_storage=round(pct,4)), by="yr") %>% rename(request_year=yr),
         "E06_storage_participation.csv")

# ---------- Exhibit 7: regional composition change ----------
per <- p %>% mutate(period = case_when(yr<=2021~"2019-2021", yr>=2023~"2023-2025", TRUE~NA_character_)) %>%
  filter(!is.na(period)) %>% count(region, period, tech6) %>% group_by(region, period) %>%
  mutate(share=n/sum(n), tot=sum(n)) %>% ungroup()
sel <- per %>% filter(tech6 %in% c("Solar","Gas","Battery","Hybrid"))
wide <- sel %>% select(region, period, tech6, share) %>% pivot_wider(names_from=period, values_from=share) %>%
  mutate(region=factor(region, levels=rev(c("ERCOT","Southeast","West","MISO","SPP","NYISO","ISO-NE","PJM","CAISO"))))
f7 <- ggplot(wide, aes(y=region)) +
  geom_segment(aes(x=`2019-2021`, xend=`2023-2025`, yend=region), colour=GRID, linewidth=1.6) +
  geom_point(aes(x=`2019-2021`), colour="#c9c8c1", size=2.6) +
  geom_point(aes(x=`2023-2025`, colour=tech6), size=3.1) +
  facet_wrap(~tech6, nrow=1) +
  scale_colour_manual(values=PAL, guide="none") +
  scale_x_continuous(labels=percent_format(accuracy=1), breaks=c(0,0.25,0.5,0.75)) +
  labs(title="Standalone storage gained share in every market; solar lost share in eight of nine",
       subtitle="Share of each region's interconnection requests by technology. Grey dot = 2019-2021 average; coloured dot = 2023-2025 average.\nBattery rose in 9 of 9 regions, solar fell in 8 of 9, gas rose in 6 of 9 - concentrated in the Southeast (+9.2pp) and MISO (+6.3pp).",
       x="Share of that region's requests in the period", y=NULL,
       caption=paste0(SRC, "\n", CAV,
       "\nCoverage warning: CAISO's 2023-2025 figure rests entirely on its April 2023 Cluster 15 window (594 requests; no requests in 2024-2025). PJM's rests on 167 requests in 2023",
       "\nplus 388 records dated 2025 that carry legacy AG2/AH1 queue identifiers and Transition Cycle 2 cluster labels (see Section 4). ISO-NE and NYISO 2025 are near-empty.",
       "\n'West' and 'Southeast' are non-ISO aggregates of 50 balancing authorities, several of which run their own cluster windows (e.g. BPA: 225 requests in 2023, 12 in 2024).")) +
  theme_grid()
save_fig(f7, "F07_regional_change.png", 10.4, 5.4)
save_tab(per %>% transmute(region, period, technology=tech6, requests=n, share=round(share,4), period_total=tot), "E07_regional_change.csv")
cat("B03 done\n")
