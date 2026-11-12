suppressPackageStartupMessages({library(dplyr); library(lubridate); library(tidyr)})
options(width=250)
fix <- readRDS("analysis/output/LBNL_raw_fixed.rds")
p <- fix %>% mutate(request_date=as.Date(q_date), yr=year(request_date), mo=floor_date(request_date,"month"),
  is_hybrid = !is.na(type_2),
  tech6 = case_when(type_clean=="Solar"~"Solar", type_clean=="Wind"~"Wind", type_clean=="Battery"~"Battery",
                    type_clean=="Gas"~"Gas", is_hybrid~"Hybrid", TRUE~"Other Technology"),
  mw1 = ifelse(mw_1 < 0, NA_real_, mw_1),
  mw_total_obs = rowSums(cbind(mw1, mw_2, mw_3), na.rm=TRUE)) %>%
  filter(!is.na(request_date), request_date>=as.Date("2019-01-01"), request_date<as.Date("2026-01-01"))

cat("################ 1. NATIONAL TECH MIX - PROJECT COUNTS ################\n")
t <- p %>% count(yr, tech6) %>% pivot_wider(names_from=yr, values_from=n, values_fill=0)
print(as.data.frame(t))
cat("\n-- shares (%) --\n")
s <- p %>% count(yr,tech6) %>% group_by(yr) %>% mutate(sh=round(100*n/sum(n),1)) %>%
  select(-n) %>% pivot_wider(names_from=yr, values_from=sh, values_fill=0)
print(as.data.frame(s))

cat("\n################ 2. NATIONAL TECH MIX - REQUESTED GW (mw_1 only) ################\n")
g1 <- p %>% group_by(yr,tech6) %>% summarise(gw=round(sum(mw1,na.rm=TRUE)/1000,1), .groups="drop") %>%
  pivot_wider(names_from=yr, values_from=gw, values_fill=0)
print(as.data.frame(g1))
cat("\n################ 2b. TECH MIX - GW incl. observed mw_2/mw_3 (LBNL published basis) ################\n")
g2 <- p %>% group_by(yr,tech6) %>% summarise(gw=round(sum(mw_total_obs,na.rm=TRUE)/1000,1), .groups="drop") %>%
  pivot_wider(names_from=yr, values_from=gw, values_fill=0)
print(as.data.frame(g2))

cat("\n################ 3. HYBRID DETAIL (type_clean) ################\n")
hd <- p %>% filter(is_hybrid) %>% count(yr, type_clean) %>% group_by(type_clean) %>% filter(sum(n)>=30) %>% ungroup() %>%
  pivot_wider(names_from=yr, values_from=n, values_fill=0)
print(as.data.frame(hd))

cat("\n################ 4. STORAGE PARTICIPATION: any battery component ################\n")
p2 <- p %>% mutate(has_batt = grepl("Battery", type_clean),
                   batt_class = case_when(type_clean=="Battery"~"Standalone Battery",
                                          type_clean=="Solar+Battery"~"Solar+Battery",
                                          has_batt~"Other Battery Hybrid", TRUE~"No Battery"))
print(p2 %>% count(yr, batt_class) %>% pivot_wider(names_from=yr, values_from=n, values_fill=0) %>% as.data.frame())
cat("\n-- share of all requests containing a battery component (%) --\n")
print(p2 %>% group_by(yr) %>% summarise(n=n(), with_batt=sum(has_batt), pct=round(100*mean(has_batt),1)) %>% as.data.frame())

cat("\n################ 5. TECH MIX BY REGION x YEAR (counts) ################\n")
for (rg in sort(unique(p$region))) {
  cat("\n---", rg, "--- project counts by tech x year\n")
  print(p %>% filter(region==rg) %>% count(yr,tech6) %>% pivot_wider(names_from=yr,values_from=n,values_fill=0) %>% as.data.frame())
}

cat("\n################ 6. CONTINUOUS-FILING SUBSET (ERCOT + West + Southeast) ################\n")
cf <- p %>% filter(region %in% c("ERCOT","West","Southeast"))
print(cf %>% count(yr,tech6) %>% group_by(yr) %>% mutate(tot=sum(n), sh=round(100*n/tot,1)) %>%
  select(yr,tech6,n,sh) %>% pivot_wider(names_from=yr, values_from=c(n,sh), values_fill=0) %>% as.data.frame())
cat("\ntotals:\n"); print(cf %>% count(yr) %>% as.data.frame())

cat("\n################ 7. GAS DETAIL ################\n")
print(p %>% filter(tech6=="Gas") %>% count(region,yr) %>% pivot_wider(names_from=yr,values_from=n,values_fill=0) %>% as.data.frame())
cat("\nGas GW by year (mw_1):\n")
print(p %>% filter(tech6=="Gas") %>% group_by(yr) %>% summarise(n=n(), gw=round(sum(mw1,na.rm=TRUE)/1000,1), median_mw=median(mw1,na.rm=TRUE)) %>% as.data.frame())
