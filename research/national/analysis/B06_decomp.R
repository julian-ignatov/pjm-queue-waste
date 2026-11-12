source("analysis/B00_common.R")
p <- build_panel()

# =====================================================================
# 1. How much of the post-2023 national decline is window closure?
# =====================================================================
# Markets with a documented closed general application window in a given year.
closed <- tribble(
  ~region,  ~yr,
  "CAISO", 2022, "CAISO", 2024, "CAISO", 2025,
  "PJM",   2024, "PJM",   2025,
  "NYISO", 2025,
  "ISO-NE",2025,
  "MISO",  2023
)
nat <- p %>% count(yr, name="all_requests")
adj <- p %>% anti_join(closed, by=c("region","yr")) %>% count(yr, name="open_window_requests")
# consistently-reporting comparison set: regions never in the closed list
never_closed <- setdiff(unique(p$region), unique(closed$region))
cons <- p %>% filter(region %in% never_closed) %>% count(yr, name="always_open_requests")
erc  <- p %>% filter(region=="ERCOT") %>% count(yr, name="ercot_requests")
dec <- nat %>% left_join(adj, by="yr") %>% left_join(cons, by="yr") %>% left_join(erc, by="yr")
cat("\n=== national totals vs coverage-adjusted totals ===\n"); print(as.data.frame(dec))
cat("never-closed regions:", paste(never_closed, collapse=", "), "\n")
save_tab(dec %>% rename(request_year=yr), "E15_coverage_adjusted_totals.csv")

plotd <- dec %>% pivot_longer(-yr, names_to="series", values_to="n") %>%
  mutate(series=factor(series, levels=c("all_requests","open_window_requests","always_open_requests","ercot_requests"),
    labels=c("All nine LBNL regions",
             "Excluding region-years with a documented closed window",
             "Four never-closed regions (ERCOT, SPP, Southeast, West)",
             "ERCOT only (no application window at all)"))) %>%
  group_by(series) %>% mutate(index = 100*n/n[yr==2019]) %>% ungroup()
endl <- plotd %>% filter(yr==2025)
f14 <- ggplot(plotd, aes(yr, index, colour=series)) +
  geom_hline(yintercept=100, colour=GRID, linewidth=0.6) +
  geom_line(linewidth=1.15) + geom_point(size=2.2) +
  scale_colour_manual(values=c("#2a78d6","#eb6834","#1baf7a","#4a3aa7")) +
  scale_x_continuous(breaks=2019:2025) +
  scale_y_continuous(limits=c(0,270), expand=expansion(mult=c(0,0.02))) +
  guides(colour=guide_legend(nrow=2)) +
  labs(title="Closed windows mask how much the open markets actually grew",
       subtitle="U.S. interconnection requests per year, indexed to each population's 2019 total = 100. By 2023 the never-closed regions had grown\n2.5x while the national count had grown 1.5x. Part of the post-2023 fall is administrative and part is not: it appears in ERCOT too,\nthough ERCOT peaks a year later. 2019 counts: 2,329 all regions; 953 never-closed regions; 245 ERCOT.",
       x=NULL, y="Requests filed, index (2019 = 100)",
       caption=paste0(SRC, "\n", CAV,
       "\nDocumented closed region-years excluded from the second series: CAISO 2022, 2024, 2025; PJM 2024, 2025; NYISO 2025; ISO-NE 2025; MISO 2023 (applications halted June",
       "\n2023 pending FERC approval of queue reform; the 2023 cycle window opened in April 2024). Sources for each are given in Section 4 of the report.",
       "\nThe four never-closed regions still contain entity-level batching (SPP runs an annual DISIS window; several West and Southeast balancing authorities run their own),",
       "\nso only the ERCOT series is free of window timing. Two opposing biases affect 2025: 388 PJM records dated 2025 carry legacy AG2/AH1 identifiers and TC2 cluster labels,",
       "\nwhich inflates the first two series; and LBNL notes that its sample fills in over time, so the most recent year is likely to be revised upward.")) +
  theme_grid()
save_fig(f14, "F14_coverage_adjusted.png", 10.2, 5.8)

# =====================================================================
# 2. Candidate leading indicator: does ERCOT composition lead the rest?
# =====================================================================
sh <- function(d) d %>% count(yr, tech6) %>% group_by(yr) %>% mutate(s=n/sum(n)) %>% ungroup() %>% select(yr, tech6, s)
e  <- sh(p %>% filter(region=="ERCOT")) %>% rename(ercot=s)
o  <- sh(p %>% filter(region %in% c("SPP","Southeast","West"))) %>% rename(other=s)
ld <- e %>% left_join(o, by=c("yr","tech6")) %>% arrange(tech6, yr) %>% group_by(tech6) %>%
  mutate(other_next = lead(other)) %>% ungroup()
res <- ld %>% group_by(tech6) %>%
  summarise(n_same = sum(!is.na(ercot) & !is.na(other)),
            r_same = cor(ercot, other, use="complete.obs"),
            n_lead = sum(!is.na(ercot) & !is.na(other_next)),
            r_lead = cor(ercot, other_next, use="complete.obs"), .groups="drop")
cat("\n=== does ERCOT's composition lead the other always-open regions? ===\n")
print(as.data.frame(res %>% mutate(across(where(is.numeric), ~round(.x,3)))))
cat("\nNOTE: n = 7 contemporaneous and n = 6 lagged annual points per technology. Not a validated forecast test.\n")
save_tab(res %>% mutate(across(where(is.numeric), ~round(.x,3))) %>% rename(technology=tech6), "E16_ercot_lead_test.csv")
save_tab(ld %>% transmute(request_year=yr, technology=tech6, ercot_share=round(ercot,4),
                          other_always_open_share=round(other,4), other_share_next_year=round(other_next,4)),
         "E17_ercot_lead_series.csv")

# =====================================================================
# 3. Reconciliation table for the appendix
# =====================================================================
raw <- readRDS("analysis/output/LBNL_raw_fixed.rds")
pub <- tibble(request_year=2019:2025, lbnl_published_n=c(2329,2569,3135,3435,3400,2603,2323),
              lbnl_published_gw=c(364.250,380.010,577.744,681.899,860.936,536.732,549.988))
own <- p %>% group_by(request_year=yr) %>%
  summarise(our_n=n(),
            gw_mw1_only=sum(pmax(mw_1,0), na.rm=TRUE)/1000,
            gw_mw1_mw2_mw3=(sum(pmax(mw_1,0),na.rm=TRUE)+sum(mw_2,na.rm=TRUE)+sum(mw_3,na.rm=TRUE))/1000, .groups="drop")
rec <- pub %>% left_join(own, by="request_year") %>%
  mutate(count_diff = our_n - lbnl_published_n,
         gw_gap_from_mw1_only = round(lbnl_published_gw - gw_mw1_only, 2),
         gw_gap_pct = round(100*(lbnl_published_gw - gw_mw1_only)/lbnl_published_gw, 1),
         gw_residual_after_mw2_mw3 = round(gw_mw1_mw2_mw3 - lbnl_published_gw, 3),
         across(c(gw_mw1_only, gw_mw1_mw2_mw3), ~round(.x,2)))
cat("\n=== reconciliation against LBNL published annual totals ===\n"); print(as.data.frame(rec))
save_tab(rec, "E18_reconciliation.csv")

# regional coverage table for the appendix
cov <- p %>% group_by(region) %>%
  summarise(requests=n(), entities=n_distinct(entity),
            first_month=as.character(min(mo)), last_month=as.character(max(mo)),
            months_with_any_request=n_distinct(mo),
            hybrid_requests=sum(is_hybrid), hybrid_with_mw2=sum(is_hybrid & !is.na(mw_2)),
            requests_with_negative_mw1=sum(mw_1<0), .groups="drop") %>%
  mutate(months_missing_of_84 = 84 - months_with_any_request)
save_tab(cov, "E19_regional_coverage.csv")
print(as.data.frame(cov))
cat("B06 done\n")
