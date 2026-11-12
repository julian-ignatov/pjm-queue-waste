suppressPackageStartupMessages({library(dplyr); library(lubridate); library(tidyr)})
options(width=250)
fix <- readRDS("analysis/output/LBNL_raw_fixed.rds")
p <- fix %>% mutate(request_date=as.Date(q_date), yr=year(request_date), mo=floor_date(request_date,"month"),
                    q=quarter(request_date, with_year=TRUE)) %>%
  filter(!is.na(request_date), request_date>=as.Date("2019-01-01"), request_date<as.Date("2026-01-01"))

cat("################ A. REGION x YEAR PROJECT COUNTS ################\n")
t1 <- p %>% count(region, yr) %>% pivot_wider(names_from=yr, values_from=n, values_fill=0) %>% arrange(region)
print(as.data.frame(t1))
cat("\nTOTAL:\n"); print(p %>% count(yr) %>% as.data.frame())

cat("\n################ B. MONTHS WITH ZERO REQUESTS, BY REGION ################\n")
allm <- seq(as.Date("2019-01-01"), as.Date("2025-12-01"), by="month")
obs <- p %>% distinct(region, mo)
gaps <- expand_grid(region=unique(p$region), mo=allm) %>% anti_join(obs, by=c("region","mo"))
print(gaps %>% count(region, name="months_with_zero_requests") %>% arrange(desc(months_with_zero_requests)) %>% as.data.frame())
cat("\n-- zero-request months by region-year --\n")
print(gaps %>% mutate(yr=year(mo)) %>% count(region, yr) %>% pivot_wider(names_from=yr, values_from=n, values_fill=0) %>% as.data.frame())

cat("\n################ C. FILING CONCENTRATION (Herfindahl over months within year) ################\n")
conc <- p %>% count(region, yr, mo) %>% group_by(region, yr) %>%
  summarise(total=sum(n), n_months_active=n(), max_month_share=round(max(n)/sum(n),3),
            top_month=as.character(mo[which.max(n)]), hhi=round(sum((n/sum(n))^2),3), .groups="drop")
print(conc %>% arrange(region, yr) %>% as.data.frame())

cat("\n################ D. MONTHLY DETAIL FOR FLAGGED REGIONS ################\n")
for (rg in c("CAISO","PJM","MISO","NYISO","ISO-NE")) {
  cat("\n---", rg, "--- monthly counts 2019-2025\n")
  m <- p %>% filter(region==rg) %>% count(mo) %>% right_join(tibble(mo=allm), by="mo") %>%
    mutate(n=coalesce(n,0L), yr=year(mo), m=month(mo)) %>%
    select(yr,m,n) %>% pivot_wider(names_from=m, values_from=n, values_fill=0) %>% arrange(yr)
  print(as.data.frame(m))
}
cat("\n################ E. ERCOT / SPP / West / Southeast monthly (comparison) ################\n")
for (rg in c("ERCOT","SPP","West","Southeast")) {
  cat("\n---", rg, "---\n")
  m <- p %>% filter(region==rg) %>% count(mo) %>% right_join(tibble(mo=allm), by="mo") %>%
    mutate(n=coalesce(n,0L), yr=year(mo), m=month(mo)) %>% select(yr,m,n) %>%
    pivot_wider(names_from=m, values_from=n, values_fill=0) %>% arrange(yr)
  print(as.data.frame(m))
}
