source("analysis/B00_common.R")
p <- build_panel()

atb <- read.csv("ATB_combined_2019_2025.csv", stringsAsFactors=FALSE) %>%
  transmute(vintage=atb_vintage, technology, CAPEX, LCOE, CF, representative_configuration, capex_comparability)
# documented gap resolution (sensitivity only - the authoritative panel is not modified; see appendix A.7)
ext <- atb %>% mutate(
  CAPEX_ext = case_when(vintage==2020 & technology=="Wind" ~ 1226.7177,
                        vintage==2023 & technology=="Battery" ~ NA_real_, TRUE ~ CAPEX),
  capex_source = case_when(vintage==2020 & technology=="Wind" ~ "resolved here: LTRG4 class (analogue of later Class4)",
                           vintage==2023 & technology=="Battery" ~ "unavailable in ATB 2023 (OCC only; OCC is not CAPEX)",
                           is.na(CAPEX) ~ "unavailable", TRUE ~ "as published"))
save_tab(ext, "E08_atb_panel.csv")

# ---------- Exhibit 8: ATB CAPEX expectations ----------
idx <- ext %>% filter(vintage >= 2020) %>% group_by(technology) %>%
  mutate(base=CAPEX_ext[vintage==2021], index=100*CAPEX_ext/base) %>% ungroup()
endlab <- idx %>% filter(!is.na(index)) %>% group_by(technology) %>% filter(vintage==max(vintage)) %>% ungroup()
gapseg <- idx %>% filter(technology=="Battery", vintage %in% c(2022,2024)) %>%
  summarise(x=2022, xend=2024, y=index[vintage==2022], yend=index[vintage==2024])
f8 <- ggplot(idx, aes(vintage, index, colour=technology)) +
  annotate("rect", xmin=2022.6, xmax=2025.6, ymin=-Inf, ymax=Inf, fill="#f2f1ec") +
  annotate("text", x=2022.72, y=58, label="ATB vintages published after the\nInflation Reduction Act (Aug 2022)",
           hjust=0, size=3, colour=INK3, lineheight=0.95) +
  geom_hline(yintercept=100, colour=GRID, linewidth=0.6) +
  geom_segment(data=gapseg, aes(x=x, xend=xend, y=y, yend=yend), inherit.aes=FALSE,
               colour=PAL[["Battery"]], linewidth=0.6, linetype="21") +
  geom_line(linewidth=1.15, na.rm=TRUE) + geom_point(size=2.2, na.rm=TRUE) +
  annotate("point", x=2023, y=150.3, shape=21, size=3, stroke=1.1, colour=PAL[["Battery"]], fill=SURF) +
  annotate("text", x=2022.45, y=163, label="battery CAPEX not\npublished in ATB 2023", size=2.7, colour=INK3, lineheight=0.95, hjust=1) +
  ggrepel::geom_text_repel(data=endlab, aes(label=technology), hjust=0, size=3.3, fontface="bold",
                           direction="y", nudge_x=0.16, segment.colour=NA, show.legend=FALSE, seed=1) +
  scale_colour_manual(values=PAL, guide="none") +
  scale_x_continuous(breaks=2020:2025, limits=c(2019.9, 2026.1)) +
  scale_y_continuous(limits=c(45,210), breaks=seq(50,200,25)) +
  labs(title="Expected capital costs rose sharply after 2022 for every technology at once",
       subtitle="NREL Annual Technology Baseline capital cost for a 2030 commercial-operation year, Moderate scenario, R&D case, 30-year\ncost-recovery period. Indexed to each technology's ATB 2021 value = 100. Because all four move together and all four rise after\n2022, an ATB cost series in a national panel is close to collinear with time.",
       x="ATB vintage (publication year)", y="Expected 2030 CAPEX, index (2021 = 100)",
       caption=paste0("Source: NREL Annual Technology Baseline electricity data files, vintages 2019-2025, extracted at core_metric_variable = 2030, Moderate scenario, R&D case, 30-year CRP.",
       "\nRepresentative configurations: Class 5 utility PV; Class 4 land-based wind; 4-hour utility-scale battery; F-frame combined-cycle gas. Values are nominal $/kW in each",
       "\nvintage's own dollar year, so part of the post-2022 rise is the change of dollar year and, from ATB 2024, a newly separated grid-connection cost component.",
       "\nATB 2023 publishes overnight capital cost but not CAPEX for battery storage; OCC excludes grid-connection and construction-financing cost and is not a substitute.",
       "\nThe 2019 vintage is excluded from the index: its solar and wind CAPEX do not vary by resource class, so its configuration is not comparable with later vintages.")) +
  theme_grid()
save_fig(f8, "F08_atb_capex.png", 9.8, 5.9)

# ---------- Exhibit 9: ATB CAPEX vs queue share ----------
cal <- read.csv("ATB_month_calendar.csv", stringsAsFactors=FALSE) %>% mutate(mo=as.Date(month))
q <- p %>% filter(tech6 %in% c("Solar","Wind","Battery","Gas")) %>%
  left_join(cal %>% select(mo, atb_vintage), by="mo") %>% filter(!is.na(atb_vintage))
den <- p %>% left_join(cal %>% select(mo, atb_vintage), by="mo") %>% filter(!is.na(atb_vintage)) %>% count(atb_vintage, name="all_req")
cat("requests with an in-force vintage:", sum(den$all_req), " range per vintage:", min(den$all_req), "-", max(den$all_req), "\n")
shr <- q %>% count(atb_vintage, tech6, name="req") %>% left_join(den, by="atb_vintage") %>%
  mutate(share=req/all_req) %>% rename(vintage=atb_vintage, technology=tech6)
jn <- shr %>% left_join(ext %>% select(vintage, technology, CAPEX_ext), by=c("vintage","technology")) %>% filter(!is.na(CAPEX_ext))
cors <- jn %>% group_by(technology) %>%
  summarise(n=n(), r=cor(CAPEX_ext, share), rs=cor(CAPEX_ext, share, method="spearman"), .groups="drop")
print(as.data.frame(cors))
labdf <- cors %>% mutate(lab=sprintf("n = %d   r = %+.2f", n, r))
f9 <- ggplot(jn, aes(CAPEX_ext, share)) +
  geom_path(colour=GRID, linewidth=0.8) +
  geom_point(aes(colour=technology), size=3) +
  geom_text(aes(label=vintage), size=2.7, colour=INK2, vjust=-1.15) +
  geom_text(data=labdf, aes(x=-Inf, y=Inf, label=lab), hjust=-0.1, vjust=1.7, size=3.2, colour=INK2) +
  facet_wrap(~technology, scales="free", nrow=1) +
  scale_colour_manual(values=PAL, guide="none") +
  scale_y_continuous(labels=percent_format(accuracy=1), expand=expansion(mult=c(0.08,0.2))) +
  scale_x_continuous(expand=expansion(mult=0.12)) +
  labs(title="ATB cost expectations do not explain queue composition - and for gas the sign is backwards",
       subtitle="Each point is one ATB vintage: the expected 2030 capital cost it published, against that technology's share of the\nU.S. interconnection requests filed while that vintage was the most recent one available. Points joined in vintage order.",
       x="Expected 2030 CAPEX in that ATB vintage ($/kW, nominal)", y="Share of U.S. requests filed under that vintage",
       caption=paste0("Sources: LBNL/Interconnection.fyi queue data (requests) and NREL ATB 2019-2025 (cost expectations). Population: the 18,234 requests filed on or after 2019-07-23,",
       "\nthe first ATB publication date inside the window; the 1,560 requests filed before it have no in-force vintage and are excluded. A vintage is in force from the first",
       "\nmonth after its publication until the next vintage appears, so vintages cover unequal numbers of requests (2,430 to 4,024) and unequal sets of open application windows.",
       "\nWith five or six annual observations per technology, no correlation here is distinguishable from zero, and every technology's CAPEX rose together after 2022, leaving",
       "\nCAPEX close to collinear with time. These are descriptive associations only. No p-values are reported, because at this sample size none would be informative.")) +
  theme_grid()
save_fig(f9, "F09_atb_vs_queue.png", 10.6, 5.3)
save_tab(jn %>% transmute(atb_vintage=vintage, technology, requests_under_vintage=req, all_requests_under_vintage=all_req,
                          share=round(share,4), atb_capex_usd_per_kw=round(CAPEX_ext,1)), "E09_atb_vs_queue.csv")
save_tab(cors %>% mutate(r=round(r,3), rs=round(rs,3)), "E10_atb_queue_correlations.csv")

# ---------- relative-cost test: does the prior ERCOT 'relative LCOE' finding generalise? ----------
lc <- ext %>% filter(technology %in% c("Solar","Wind"), !is.na(LCOE)) %>%
  select(vintage, technology, LCOE) %>% pivot_wider(names_from=technology, values_from=LCOE) %>%
  mutate(solar_wind_lcoe_ratio = Solar/Wind)
wshare <- p %>% filter(tech6 %in% c("Solar","Wind")) %>% left_join(cal %>% select(mo, atb_vintage), by="mo") %>%
  filter(!is.na(atb_vintage))
nat <- wshare %>% group_by(vintage=atb_vintage) %>%
  summarise(wind_share_of_ws_mw = sum(mw1[tech6=="Wind"],na.rm=TRUE)/sum(mw1,na.rm=TRUE),
            wind_share_of_ws_n  = mean(tech6=="Wind"), n_natl=n(), .groups="drop")
erc <- wshare %>% filter(region=="ERCOT") %>% group_by(vintage=atb_vintage) %>%
  summarise(ercot_wind_share_mw = sum(mw1[tech6=="Wind"],na.rm=TRUE)/sum(mw1,na.rm=TRUE), n_ercot=n(), .groups="drop")
noerc <- wshare %>% filter(region!="ERCOT") %>% group_by(vintage=atb_vintage) %>%
  summarise(nonercot_wind_share_mw = sum(mw1[tech6=="Wind"],na.rm=TRUE)/sum(mw1,na.rm=TRUE), n_other=n(), .groups="drop")
tst <- lc %>% inner_join(nat, by="vintage") %>% left_join(erc, by="vintage") %>% left_join(noerc, by="vintage")
cat("\n=== Solar/Wind relative-LCOE test (out-of-sample check on the prior ERCOT finding) ===\n")
print(as.data.frame(tst))
cat("\nnational wind MW share vs Solar/Wind LCOE ratio: r =", round(cor(tst$solar_wind_lcoe_ratio, tst$wind_share_of_ws_mw),3), " n =", nrow(tst), "\n")
cat("ERCOT    wind MW share vs ratio: r =", round(cor(tst$solar_wind_lcoe_ratio, tst$ercot_wind_share_mw, use="complete.obs"),3), "\n")
cat("non-ERCOT wind MW share vs ratio: r =", round(cor(tst$solar_wind_lcoe_ratio, tst$nonercot_wind_share_mw, use="complete.obs"),3), "\n")
save_tab(tst %>% mutate(across(where(is.numeric), ~round(.x,4))), "E20_solar_wind_relative_lcoe.csv")


# ---------- Exhibit 10: the ATB LCOE definitional break ----------
cc <- read.csv("analysis/output/atb_case_comparison.csv", stringsAsFactors=FALSE) %>%
  filter(param=="LCOE", tc %in% c("","ITC","PTC")) %>%
  mutate(case_grp = ifelse(grepl("^Market|^Exp", case), "Market / Expected case", "R&D case"),
         technology = recode(tech, "UtilityPV"="Solar (Class 5 utility PV)", "LandbasedWind"="Wind (Class 4 land-based)")) %>%
  group_by(vintage, technology, case_grp) %>% summarise(value=mean(value), .groups="drop")
# ATB 2025 replaces the 'Market' case with an 'Exp' case that is not its successor (Exp and R&D CAPEX differ,
# whereas Market and R&D CAPEX were identical in 2021/2023/2024), so the 2025 Exp point is not plotted.
cc <- cc %>% filter(!(case_grp=="Market / Expected case" & vintage==2025))
brk <- cc %>% filter(vintage %in% c(2022,2023)) %>%
  pivot_wider(names_from=vintage, values_from=value) %>% mutate(pct=round(100*(`2023`/`2022`-1),1))
cat("\n=== 2022 -> 2023 change in expected 2030 LCOE, by case ===\n"); print(as.data.frame(brk))
save_tab(cc %>% mutate(value=round(value,2)) %>% rename(atb_vintage=vintage, lcoe_2030_usd_per_mwh=value), "E11_atb_lcoe_case_break.csv")
f10 <- ggplot(cc, aes(vintage, value, colour=case_grp)) +
  annotate("rect", xmin=2022.5, xmax=2025.4, ymin=-Inf, ymax=Inf, fill="#f2f1ec") +
  geom_line(linewidth=1.15) + geom_point(size=2.3) +
  geom_text(data=tibble(vintage=c(2024.1, 2023.9, 2024.1, 2023.9),
                        value=c(40.5, 16.5, 30.5, 5.0),
                        case_grp=rep(c("R&D case","Market case"), 2),
                        technology=rep(c("Solar (Class 5 utility PV)","Wind (Class 4 land-based)"), each=2)) %>%
              mutate(case_grp=ifelse(case_grp=="Market case","Market / Expected case",case_grp)),
            aes(label=case_grp), size=3.1, fontface="bold", show.legend=FALSE) +
  facet_wrap(~technology, nrow=1) +
  scale_colour_manual(values=c("R&D case"="#4a3aa7","Market / Expected case"="#1baf7a"), guide="none") +
  scale_x_continuous(breaks=2020:2025) +
  scale_y_continuous(limits=c(0,45), labels=dollar_format(suffix="")) +
  labs(title="The ATB LCOE series breaks in 2023, and the break is accounting, not cost",
       subtitle="NREL ATB expected 2030 levelised cost of energy, Moderate scenario, 30-year CRP, by ATB case. Through ATB 2022 the two cases\nwere nearly identical. From ATB 2023 the Market case carries the IRA tax credits and the R&D case does not, so the two diverge\nby up to 2.5x. Neither series measures the same thing before and after 2022.",
       x="ATB vintage (publication year)", y="Expected 2030 LCOE ($/MWh)",
       caption=paste0("Source: NREL Annual Technology Baseline electricity data files 2020-2025, core_metric_variable = 2030, Moderate scenario, 30-year CRP, tax-credit variants pooled.",
       "\nWind: the Market-case LCOE falls 57% from the 2022 vintage to the 2023 vintage ($21.77 to $9.31/MWh) while the R&D-case LCOE rises 12% ($20.77 to $23.26/MWh).",
       "\nSolar: Market falls 9% ($20.69 to $18.85) while R&D rises 56% ($20.59 to $32.20). ATB 2025 drops the Market case for an 'Exp' case that is not its successor - Exp and",
       "\nR&D CAPEX differ in 2025, whereas Market and R&D CAPEX were identical in 2021, 2023 and 2024 - so no 2025 point is plotted for the Market series.",
       "\nThe project's authoritative ATB panel uses the R&D case throughout, which is the right choice for a tax-credit-free cost series but is not continuous across 2022/2023.",
       "\nCAPEX is not affected: it is identical across the two cases in the 2021, 2023 and 2024 vintages and differs by 0.4% in 2022. CAPEX is therefore the more comparable measure.")) +
  theme_grid()
save_fig(f10, "F10_atb_lcoe_break.png", 9.8, 5.6)
cat("B04 done\n")
