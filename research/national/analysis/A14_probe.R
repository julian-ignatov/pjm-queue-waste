suppressPackageStartupMessages({library(dplyr); library(lubridate); library(tidyr)}); options(width=230)
fix <- readRDS("analysis/output/LBNL_raw_fixed.rds")
p <- fix %>% mutate(request_date=as.Date(q_date), yr=year(request_date), mo=floor_date(request_date,"month"),
  is_hybrid=!is.na(type_2),
  tech6=case_when(type_clean=="Solar"~"Solar",type_clean=="Wind"~"Wind",type_clean=="Battery"~"Battery",
                  type_clean=="Gas"~"Gas",is_hybrid~"Hybrid",TRUE~"Other Technology"),
  mw1=ifelse(mw_1<0,NA_real_,mw_1)) %>%
  filter(!is.na(request_date), request_date>=as.Date("2019-01-01"), request_date<as.Date("2026-01-01"))

cat("########### PJM 2025 REQUESTS: what are they? ###########\n")
print(p %>% filter(region=="PJM", yr==2025) %>% count(project_type, service, tech6) %>% arrange(desc(n)) %>% head(25) %>% as.data.frame())
cat("\nPJM 2025 by month x project_type:\n")
print(p %>% filter(region=="PJM", yr==2025) %>% count(month(mo), project_type) %>% pivot_wider(names_from=project_type, values_from=n, values_fill=0) %>% as.data.frame())
cat("\nPJM project_type share by year:\n")
print(p %>% filter(region=="PJM") %>% count(yr, project_type) %>% pivot_wider(names_from=project_type, values_from=n, values_fill=0) %>% as.data.frame())
cat("\nPJM 2025 q_id samples:\n"); print(head(p %>% filter(region=="PJM", yr==2025) %>% select(q_id, mo, project_type, service, type_clean, mw1) %>% arrange(mo), 15) %>% as.data.frame())

cat("\n########### ERAS / RRI identification ###########\n")
cat("q_id containing 'ERAS':", sum(grepl("ERAS", p$q_id, ignore.case=TRUE)), "\n")
print(p %>% filter(grepl("ERAS", q_id, ignore.case=TRUE)) %>% count(region, yr, tech6) %>% as.data.frame())
cat("cluster field containing ERAS/RRI:", sum(grepl("ERAS|RRI", p$cluster, ignore.case=TRUE), na.rm=TRUE), "\n")
print(p %>% filter(grepl("ERAS|RRI", cluster, ignore.case=TRUE)) %>% count(region, yr, cluster) %>% head(20) %>% as.data.frame())

cat("\n########### PROJECT_TYPE: surplus/replacement over time ###########\n")
print(p %>% count(yr, project_type) %>% pivot_wider(names_from=project_type, values_from=n, values_fill=0) %>% as.data.frame())

cat("\n########### ATTRITION: status by request cohort ###########\n")
print(p %>% count(yr, q_status) %>% pivot_wider(names_from=q_status, values_from=n, values_fill=0) %>%
  mutate(total=rowSums(across(-yr)), pct_withdrawn=round(100*withdrawn/total,1), pct_active=round(100*active/total,1)) %>% as.data.frame())
cat("\nBy technology (2019-2022 cohorts only, >=3yr maturity):\n")
print(p %>% filter(yr<=2022) %>% count(tech6, q_status) %>% pivot_wider(names_from=q_status, values_from=n, values_fill=0) %>%
  mutate(total=rowSums(across(-tech6)), pct_withdrawn=round(100*withdrawn/total,1), pct_operational=round(100*operational/total,1)) %>% as.data.frame())
cat("\nIA executed / operational share by cohort year and tech:\n")
print(p %>% filter(yr<=2022) %>% group_by(yr, tech6) %>%
  summarise(n=n(), pct_wd=round(100*mean(q_status=="withdrawn"),1), pct_op=round(100*mean(q_status=="operational"),1), .groups="drop") %>%
  pivot_wider(names_from=tech6, values_from=c(n,pct_wd,pct_op)) %>% as.data.frame())

cat("\n########### WEST / SOUTHEAST ENTITY DETAIL ###########\n")
for (rg in c("West","Southeast")) {
  cat("\n---", rg, "top entities by year ---\n")
  print(p %>% filter(region==rg) %>% count(entity, yr) %>% group_by(entity) %>% filter(sum(n)>=80) %>% ungroup() %>%
    pivot_wider(names_from=yr, values_from=n, values_fill=0) %>% arrange(desc(`2023`)) %>% as.data.frame())
}
cat("\n########### MEDIAN PROJECT SIZE BY TECH AND YEAR (MW, mw_1) ###########\n")
print(p %>% group_by(yr, tech6) %>% summarise(med=round(median(mw1,na.rm=TRUE),1), .groups="drop") %>%
  pivot_wider(names_from=yr, values_from=med) %>% as.data.frame())
cat("\n########### LARGE PROJECTS (>=500 MW) by tech and year ###########\n")
print(p %>% filter(mw1>=500) %>% count(yr, tech6) %>% pivot_wider(names_from=yr, values_from=n, values_fill=0) %>% as.data.frame())
