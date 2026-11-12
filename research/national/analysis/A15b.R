suppressPackageStartupMessages({library(dplyr); library(lubridate)}); options(width=200)
fix <- readRDS("analysis/output/LBNL_raw_fixed.rds")
p <- fix %>% filter(region=="PJM", !is.na(q_date)) %>%
  mutate(yr=year(as.Date(q_date)), prefix=sub("-.*$","",q_id), num=suppressWarnings(as.numeric(sub("^[^-]*-","",q_id))))
cat("AG2 series: q_id numeric range by request year\n")
print(p %>% filter(prefix %in% c("AG2","AH1")) %>% group_by(prefix, yr) %>%
  summarise(n=n(), min_num=min(num,na.rm=TRUE), max_num=max(num,na.rm=TRUE),
            med_num=median(num,na.rm=TRUE), .groups="drop") %>% as.data.frame())
cat("\nOverlap of numeric ranges? sample of AG2 with 2021 vs 2025 dates:\n")
print(p %>% filter(prefix=="AG2", yr %in% c(2021,2025)) %>% arrange(num) %>%
  select(q_id, yr, q_date, cluster, IA_phase_clean, prop_year, type_clean) %>% head(12) %>% as.data.frame())
cat("\nAG2 2021-dated: distinct months\n"); print(p %>% filter(prefix=="AG2", yr==2021) %>% count(floor_date(as.Date(q_date),"month")) %>% as.data.frame())
cat("\nAG2 2025-dated: distinct months\n"); print(p %>% filter(prefix=="AG2", yr==2025) %>% count(floor_date(as.Date(q_date),"month")) %>% as.data.frame())
cat("\ncluster label x year for AG2/AH1:\n")
print(p %>% filter(prefix %in% c("AG2","AH1")) %>% count(prefix, yr, cluster) %>% as.data.frame())
