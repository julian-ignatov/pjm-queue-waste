source("analysis/B00_common.R")
p <- build_panel()

# ---------- Exhibit 11: attrition - requests are not capacity ----------
coh <- p %>% filter(yr <= 2022, tech6 != "Other Technology") %>%
  group_by(tech6) %>%
  summarise(requests=n(),
            withdrawn=mean(q_status=="withdrawn"),
            operational=mean(q_status=="operational"),
            active=mean(q_status %in% c("active","suspended")), .groups="drop") %>%
  pivot_longer(c(withdrawn, active, operational), names_to="status", values_to="share") %>%
  mutate(status=factor(status, levels=c("withdrawn","active","operational"),
                       labels=c("Withdrawn","Still in the queue","Operational")),
         tech6=factor(tech6, levels=c("Gas","Wind","Hybrid","Battery","Solar")))
f11 <- ggplot(coh, aes(share, tech6, fill=status)) +
  geom_col(width=0.68, colour=SURF, linewidth=0.9) +
  geom_text(data=filter(coh, status=="Operational"),
            aes(x=1.0, label=percent(share, accuracy=0.1)), hjust=-0.25, size=3.2, colour=INK2) +
  scale_fill_manual(values=c("Withdrawn"="#c9c8c1","Still in the queue"="#2a78d6","Operational"="#1baf7a"), guide=guide_legend(reverse=TRUE)) +
  scale_x_continuous(labels=percent, expand=expansion(mult=c(0,0.13))) +
  labs(title="Gas requests reach operation five times as often as solar, nine times as often as battery",
       subtitle="Current status of interconnection requests filed 2019-2022, by technology. These cohorts have had at least three years\nin the queue. Labels at right give the share that is now operational.",
       x="Share of requests in that cohort", y=NULL,
       caption=paste0(SRC, "\nPopulation: 2019-2022 request cohorts, excluding 'Other Technology' (n = 11,462). Status is as of the LBNL year-end 2025 data file.",
       "\nOperational share understates completion for the later cohorts, which have had less time; the ranking is stable within each single cohort year",
       "\n(2019 cohort operational share: Gas 33%, Wind 12%, Solar 10%, Battery 6%, Hybrid 6%). LBNL notes that operational and withdrawn records may be delayed",
       "\nor unavailable for some balancing authorities, so completion rates are lower bounds. Withdrawal is not project failure: a project may re-enter later.")) +
  theme_grid()
save_fig(f11, "F11_attrition.png", 9.6, 5.0)
save_tab(p %>% filter(yr<=2022) %>% group_by(technology=tech6, cohort_year=yr) %>%
  summarise(requests=n(), pct_withdrawn=round(100*mean(q_status=="withdrawn"),1),
            pct_operational=round(100*mean(q_status=="operational"),1),
            pct_active_or_suspended=round(100*mean(q_status %in% c("active","suspended")),1), .groups="drop"),
  "E12_attrition_by_cohort.csv")

# ---------- Exhibit 12: request size ----------
sz <- p %>% filter(tech6 != "Other Technology") %>% group_by(yr, tech6) %>%
  summarise(med=median(mw1, na.rm=TRUE), .groups="drop")
f12 <- ggplot(sz, aes(yr, med, colour=tech6)) +
  geom_line(linewidth=1.1) + geom_point(size=2) +
  geom_text(data=filter(sz, yr==2025), aes(label=tech6), hjust=-0.12, size=3.2, fontface="bold", show.legend=FALSE) +
  scale_colour_manual(values=PAL, guide="none") +
  scale_x_continuous(breaks=2019:2025, limits=c(2019, 2026.3)) +
  scale_y_continuous(limits=c(0,450), breaks=seq(0,400,100)) +
  labs(title="Requests got bigger everywhere, but the gas unit quadrupled",
       subtitle="Median requested capacity per interconnection request, by technology and request year (mw_1 field, MW).",
       x=NULL, y="Median requested MW per request",
       caption=paste0(SRC, "\n", CAV,
       "\nFor a hybrid request mw_1 is only the first-listed technology's capacity, so the hybrid line understates total project size. Requests of 500 MW or more:",
       "\ngas rose from 26 (2019) to 127 (2025), while standalone solar stayed flat at 21 and 17. Median is used rather than mean: the distribution is heavily right-skewed.")) +
  theme_grid()
save_fig(f12, "F12_request_size.png", 9.4, 5.2)
save_tab(p %>% group_by(request_year=yr, technology=tech6) %>%
  summarise(requests=n(), median_mw=round(median(mw1,na.rm=TRUE),1), mean_mw=round(mean(mw1,na.rm=TRUE),1),
            p90_mw=round(quantile(mw1,0.9,na.rm=TRUE),1), requests_ge_500mw=sum(mw1>=500,na.rm=TRUE), .groups="drop"),
  "E13_request_size.csv")

# ---------- Exhibit 13: hybrid capacity data quality ----------
hy <- p %>% filter(is_hybrid) %>% group_by(region) %>%
  summarise(hybrid_requests=n(), with_mw2=sum(!is.na(mw_2)), pct=with_mw2/hybrid_requests,
            mw1_gw=sum(mw1,na.rm=TRUE)/1000, mw2_gw=sum(mw_2,na.rm=TRUE)/1000, .groups="drop") %>%
  arrange(pct) %>% mutate(region=factor(region, levels=region))
f13 <- ggplot(hy, aes(pct, region)) +
  geom_col(fill="#e87ba4", width=0.66) +
  geom_text(aes(label=sprintf("%d of %d", with_mw2, hybrid_requests)), hjust=-0.12, size=3.1, colour=INK2) +
  scale_x_continuous(labels=percent, limits=c(0,1.18), breaks=seq(0,1,0.25), expand=expansion(mult=c(0,0))) +
  labs(title="Hybrid component capacity is entirely unreported in seven of nine regions",
       subtitle="Share of hybrid (co-located) interconnection requests for which the source file reports the second technology's\ncapacity (mw_2). LBNL deliberately excludes its imputed hybrid storage capacity from this public extract.",
       x="Share of hybrid requests with a reported mw_2 value", y=NULL,
       caption=paste0(SRC, "\nPopulation: 4,350 hybrid requests (type_2 populated), 2019-2025. LBNL codebook, field mw_2: 'The full report includes imputed storage capacity for hybrid and",
       "\nco-located generators where mw_2 and mw_3 values are missing. Those imputed values are excluded from the data reported here.'",
       "\nConsequence: a hybrid request's reported mw_1 is only its first technology. Summing mw_1 across hybrids understates U.S. requested capacity by 6.6 to 65.6 GW per",
       "\nyear - 1.2% to 11.4% of LBNL's published annual total - and the shortfall sits in the regions that report mw_2 least. Hybrid capacity is not comparable across regions",
       "\nor over time from this extract. Coverage also falls sharply over the period: 38.8% of 2023 hybrids report mw_2, against 4.0% in 2024 and 4.5% in 2025.")) +
  theme_grid() + theme(panel.grid.major.y=element_blank())
save_fig(f13, "F13_hybrid_coverage.png", 9.4, 5.0)
save_tab(hy %>% transmute(region, hybrid_requests, with_mw2, pct_with_mw2=round(100*pct,1),
                          hybrid_mw1_gw=round(mw1_gw,1), observed_mw2_gw=round(mw2_gw,1)), "E14_hybrid_coverage.csv")
cat("B05 done\n")
