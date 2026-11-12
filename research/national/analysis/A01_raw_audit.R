# A01: Independent audit of the raw LBNL import
suppressPackageStartupMessages({library(dplyr); library(lubridate); library(tidyr)})
options(width = 200, pillar.sigfig = 5)
raw <- readRDS("LBNL_raw.rds")
cat("=== DIM ===\n"); print(dim(raw))
cat("\n=== NAMES ===\n"); print(names(raw))
cat("\n=== CLASSES ===\n"); print(sapply(raw, function(x) class(x)[1]))
cat("\n=== q_status ===\n"); print(raw %>% count(q_status, sort=TRUE), n=50)
cat("\n=== region ===\n"); print(raw %>% count(region, sort=TRUE), n=50)
cat("\n=== entity (top 40) ===\n"); print(raw %>% count(entity, sort=TRUE) %>% head(40), n=40)
cat("\n=== type_clean ===\n"); print(raw %>% count(type_clean, sort=TRUE), n=100)
cat("\n=== q_date summary ===\n"); print(summary(raw$q_date)); cat("NA q_date:", sum(is.na(raw$q_date)), "\n")
cat("\n=== q_id ===\n"); cat("rows:", nrow(raw), " distinct q_id:", n_distinct(raw$q_id), " NA:", sum(is.na(raw$q_id)), "\n")
cat("\n=== mw fields present ===\n"); print(grep("^mw", names(raw), value=TRUE))
cat("\n=== mw summaries ===\n")
for (v in grep("^mw", names(raw), value=TRUE)) {
  x <- suppressWarnings(as.numeric(raw[[v]]))
  cat(sprintf("%-8s n_nonNA=%6d  NA=%6d  min=%10.2f med=%10.2f mean=%10.2f max=%10.2f  n_zero=%d  n_neg=%d\n",
              v, sum(!is.na(x)), sum(is.na(x)), min(x,na.rm=TRUE), median(x,na.rm=TRUE), mean(x,na.rm=TRUE), max(x,na.rm=TRUE),
              sum(x==0, na.rm=TRUE), sum(x<0, na.rm=TRUE)))
}
cat("\n=== type_1/2/3 combos (top 40) ===\n")
print(raw %>% count(type_1, type_2, type_3, sort=TRUE) %>% head(40), n=40)
