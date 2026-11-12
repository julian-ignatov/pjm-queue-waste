source("analysis/B00_common.R")
p <- build_panel()
cat("=== tech group counts 2019-2025 ===\n"); print(as.data.frame(count(p, tech6)))
cat("\n=== hybrid composition ===\n")
h <- p %>% filter(is_hybrid); cat("hybrids:", nrow(h), " Solar+Battery:", sum(h$type_clean=="Solar+Battery"),
  sprintf(" (%.1f%%)\n", 100*mean(h$type_clean=="Solar+Battery")))
cat("\n=== 2025 capacity shares (mw_1 basis) ===\n")
x <- p %>% filter(yr==2025) %>% group_by(tech6) %>% summarise(gw=sum(mw1,na.rm=TRUE)/1000) %>% mutate(sh=round(100*gw/sum(gw),1))
print(as.data.frame(x))
cat("\n=== ATB 2021->2025 CAPEX change ===\n")
a <- read.csv("ATB_combined_2019_2025.csv") %>% filter(atb_vintage %in% c(2021,2025)) %>%
  select(atb_vintage, technology, CAPEX) %>% tidyr::pivot_wider(names_from=atb_vintage, values_from=CAPEX)
names(a) <- c("technology","v2021","v2025"); print(as.data.frame(a %>% mutate(pct=round(100*(v2025/v2021-1),1))))
cat("\n=== ERCOT battery + hybrid shares ===\n")
print(p %>% filter(region=="ERCOT") %>% group_by(yr) %>%
  summarise(n=n(), solar=round(100*mean(tech6=="Solar"),1), gas=round(100*mean(tech6=="Gas"),1),
            storage_incl=round(100*mean(has_battery),1), standalone_batt=sum(tech6=="Battery")) %>% as.data.frame())
cat("\n=== 2019-2022 attrition percentages (for report table) ===\n")
print(p %>% filter(yr<=2022, tech6!="Other Technology") %>% group_by(tech6) %>%
  summarise(n=n(), wd=round(100*mean(q_status=="withdrawn"),1),
            inq=round(100*mean(q_status %in% c("active","suspended")),1),
            op=round(100*mean(q_status=="operational"),1)) %>% as.data.frame())
cat("\n=== ISO-NE / NYISO 2025 counts ===\n")
print(p %>% filter(yr==2025) %>% count(region) %>% as.data.frame())
cat("\n=== battery declines 2023->2025 by region (standalone) ===\n")
print(p %>% filter(tech6=="Battery", yr %in% c(2023,2025)) %>% count(region, yr) %>%
  tidyr::pivot_wider(names_from=yr, values_from=n, values_fill=0) %>% as.data.frame())
