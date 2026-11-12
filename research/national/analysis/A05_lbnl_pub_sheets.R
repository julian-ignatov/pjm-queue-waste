suppressPackageStartupMessages({library(readxl); library(dplyr)})
options(width=250)
xl <- "../Stage 1/RawData/LBNL_Ix_Queue_Data_File_thru2025.xlsx"
dump <- function(sh, maxrow=60, w=320) {
  cat("\n\n############ SHEET:", sh, "############\n")
  d <- suppressMessages(read_excel(xl, sheet=sh, col_names=FALSE, .name_repair="minimal"))
  n <- min(nrow(d), maxrow)
  for (i in 1:n) {
    vals <- unlist(d[i,]); vals <- ifelse(is.na(vals), "", as.character(vals))
    vals <- ifelse(grepl("^[-0-9.]+$", vals) & nchar(vals)>6, sprintf("%.4g", suppressWarnings(as.numeric(vals))), vals)
    row <- paste(vals, collapse=" | ")
    if (nzchar(trimws(gsub("[|]","",row)))) cat(sprintf("%3d: %s\n", i, substr(row,1,w)))
  }
  cat("(rows total:", nrow(d), ")\n")
}
dump("05. Annual Requests", 40)
dump("14. Hybrid Capacity", 40)
dump("20. ERAS and RRI Requests", 40)
