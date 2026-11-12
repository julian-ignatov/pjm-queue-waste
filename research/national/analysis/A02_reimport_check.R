# A02: Re-import LBNL workbook with explicit types; compare to pipeline import
suppressPackageStartupMessages({library(readxl); library(dplyr); library(lubridate)})
options(width=200)
xl <- "../Stage 1/RawData/LBNL_Ix_Queue_Data_File_thru2025.xlsx"
cat("=== SHEETS ===\n"); print(excel_sheets(xl))
# header row detection
hdr <- read_excel(xl, sheet="03. Complete Queue Data", skip=1, n_max=3)
cat("\n=== header names ===\n"); print(names(hdr))
# full re-import with guess_max = Inf
fix <- read_excel(xl, sheet="03. Complete Queue Data", skip=1, guess_max=100000)
cat("\n=== dim ===\n"); print(dim(fix))
cat("\n=== mw class after guess_max=Inf ===\n")
print(sapply(fix[,c("mw_1","mw_2","mw_3")], function(x) class(x)[1]))
for (v in c("mw_1","mw_2","mw_3")) {
  x <- as.numeric(fix[[v]])
  cat(sprintf("%-6s nonNA=%6d NA=%6d min=%9.2f med=%9.2f mean=%9.2f max=%10.2f sum=%12.1f\n",
    v, sum(!is.na(x)), sum(is.na(x)), min(x,na.rm=TRUE), median(x,na.rm=TRUE), mean(x,na.rm=TRUE), max(x,na.rm=TRUE), sum(x,na.rm=TRUE)))
}
saveRDS(fix, "analysis/output/LBNL_raw_fixed.rds")
cat("\n=== rows where mw_2 present, by type_clean (top 20) ===\n")
print(fix %>% filter(!is.na(mw_2)) %>% count(type_clean, sort=TRUE) %>% head(20), n=20)
cat("\n=== compare mw_1 to old import ===\n")
old <- readRDS("LBNL_raw.rds")
cat("identical mw_1:", isTRUE(all.equal(as.numeric(old$mw_1), as.numeric(fix$mw_1))), "\n")
cat("identical q_id:", identical(old$q_id, fix$q_id), "\n")
cat("old mw_2 class:", class(old$mw_2), " new mw_2 class:", class(fix$mw_2), "\n")
cat("old mw_2 non-NA:", sum(!is.na(old$mw_2)), " new mw_2 non-NA:", sum(!is.na(fix$mw_2)), "\n")
