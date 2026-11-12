# A06: Independent reconciliation of pipeline outputs vs source
suppressPackageStartupMessages({library(dplyr); library(lubridate); library(tidyr); library(readr)})
options(width=220)
fix <- readRDS("analysis/output/LBNL_raw_fixed.rds")   # correct-type re-import
old <- readRDS("LBNL_raw.rds")

cat("################ 1. UNIQUENESS OF IDENTIFIERS ################\n")
cat("rows                      :", nrow(fix), "\n")
cat("distinct q_id             :", n_distinct(fix$q_id), "\n")
cat("distinct q_id+entity      :", nrow(distinct(fix, q_id, entity)), "\n")
cat("distinct q_id+entity+q_date+type_clean+mw_1:", nrow(distinct(fix,q_id,entity,q_date,type_clean,mw_1)), "\n")
dupkeys <- fix %>% count(q_id, entity) %>% filter(n>1)
cat("q_id+entity keys with >1 row:", nrow(dupkeys), " affecting rows:", sum(dupkeys$n), "\n")
cat("\n-- example duplicated q_id+entity --\n")
ex <- fix %>% semi_join(head(dupkeys,3), by=c("q_id","entity")) %>%
  select(q_id, entity, q_status, q_date, type_clean, mw_1, county, state, project_type)
print(as.data.frame(ex))

cat("\n################ 2. 2019-2025 RESEARCH SAMPLE ################\n")
p <- fix %>% mutate(request_date=as.Date(q_date), request_year=year(request_date),
                    month=floor_date(request_date,"month")) %>%
  filter(!is.na(request_date), request_date>=as.Date("2019-01-01"), request_date<as.Date("2026-01-01"))
cat("records 2019-2025:", nrow(p), "\n")
cat("distinct q_id+entity:", nrow(distinct(p,q_id,entity)), "\n")
cat("regions:", n_distinct(p$region), " entities:", n_distinct(p$entity), "\n")
cat("date range:", as.character(min(p$request_date)), "to", as.character(max(p$request_date)), "\n")
cat("\n-- LBNL published annual totals vs our count --\n")
pub <- tibble(request_year=2019:2025, lbnl_n=c(2329,2569,3135,3435,3400,2603,2323),
              lbnl_gw=c(364.250,380.010,577.744,681.899,860.936,536.732,549.988))
mine <- p %>% group_by(request_year) %>%
  summarise(our_n=n(), our_gw_mw1=sum(mw_1[mw_1>=0], na.rm=TRUE)/1000,
            our_gw_all=sum(pmax(mw_1,0),na.rm=TRUE)/1000 + sum(mw_2,na.rm=TRUE)/1000 + sum(mw_3,na.rm=TRUE)/1000)
print(as.data.frame(left_join(pub,mine,by="request_year") %>% mutate(n_diff=our_n-lbnl_n, gw_diff_mw1=round(our_gw_mw1-lbnl_gw,2))))
cat("\nTOTAL lbnl:", sum(pub$lbnl_n), " ours:", nrow(p), "\n")

cat("\n################ 3. EXCLUDED RECORDS ################\n")
cat("NA q_date rows (all years):", sum(is.na(fix$q_date)), "\n")
print(fix %>% filter(is.na(q_date)) %>% count(region, sort=TRUE) %>% as.data.frame())
cat("\nNA q_date by q_status:\n"); print(fix %>% filter(is.na(q_date)) %>% count(q_status) %>% as.data.frame())

cat("\n################ 4. MW QUALITY IN RESEARCH SAMPLE ################\n")
cat("mw_1 NA:", sum(is.na(p$mw_1)), "  mw_1<0:", sum(p$mw_1<0,na.rm=TRUE), "  mw_1==0:", sum(p$mw_1==0,na.rm=TRUE), "\n")
cat("negative mw_1 rows:\n"); print(p %>% filter(mw_1<0) %>% count(region,type_clean,project_type) %>% as.data.frame())
cat("\nproject_type distribution:\n"); print(p %>% count(project_type, sort=TRUE) %>% as.data.frame())

cat("\n################ 5. HYBRID COMPONENT MW COVERAGE (2019-2025) ################\n")
hy <- p %>% filter(!is.na(type_2))
cat("hybrid rows (type_2 populated):", nrow(hy), "\n")
cat("of which mw_2 present:", sum(!is.na(hy$mw_2)), sprintf(" (%.1f%%)\n", 100*mean(!is.na(hy$mw_2))))
cat("mw_1 GW for hybrids:", round(sum(pmax(hy$mw_1,0),na.rm=TRUE)/1000,1),
    " mw_2 GW observed:", round(sum(hy$mw_2,na.rm=TRUE)/1000,1),
    " mw_3 GW observed:", round(sum(hy$mw_3,na.rm=TRUE)/1000,1), "\n")
cat("\nmw_2 coverage by year:\n")
print(hy %>% group_by(request_year) %>% summarise(hybrids=n(), mw2_present=sum(!is.na(mw_2)), pct=round(100*mean(!is.na(mw_2)),1),
      mw1_gw=round(sum(pmax(mw_1,0),na.rm=TRUE)/1000,1), mw2_gw=round(sum(mw_2,na.rm=TRUE)/1000,1)) %>% as.data.frame())
cat("\nmw_2 coverage by region:\n")
print(hy %>% group_by(region) %>% summarise(hybrids=n(), mw2_present=sum(!is.na(mw_2)), pct=round(100*mean(!is.na(mw_2)),1)) %>% arrange(desc(hybrids)) %>% as.data.frame())

cat("\n################ 6. COMPARE TO PIPELINE OUTPUTS ################\n")
clean <- readRDS("LBNL_national_clean.rds")
cat("LBNL_national_clean rows:", nrow(clean), " (ours:", nrow(p), ")\n")
rm_ <- read_csv("LBNL_region_monthly.csv", show_col_types=FALSE)
cat("LBNL_region_monthly rows:", nrow(rm_), " sum count:", sum(rm_$new_project_count), "\n")
qo <- read_csv("National_queue_outcomes.csv", show_col_types=FALSE)
cat("National_queue_outcomes rows:", nrow(qo), " cols:", paste(names(qo),collapse=","), "\n")
cat("  sum new_project_count:", sum(qo$new_project_count), "\n")
mf <- read_csv("National_model_foundation.csv", show_col_types=FALSE)
cat("National_model_foundation rows:", nrow(mf), "\n  cols:", paste(names(mf),collapse=","), "\n")
cat("  distinct region-tech-month:", nrow(distinct(mf, region, month, technology_group)), "\n")
cat("  sum new_project_count:", sum(mf$new_project_count), "\n")
