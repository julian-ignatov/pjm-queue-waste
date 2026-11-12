suppressPackageStartupMessages({library(readxl); library(dplyr)})
options(width=250)
xl <- "../Stage 1/RawData/LBNL_Ix_Queue_Data_File_thru2025.xlsx"
dump <- function(sh, maxrow=200, w=300) {
  cat("\n\n############ SHEET:", sh, "############\n")
  d <- suppressMessages(read_excel(xl, sheet=sh, col_names=FALSE, .name_repair="minimal"))
  n <- min(nrow(d), maxrow)
  for (i in 1:n) {
    vals <- unlist(d[i,]); vals <- ifelse(is.na(vals), "", as.character(vals))
    row <- paste(vals, collapse=" | ")
    if (nzchar(trimws(gsub("[|]","",row)))) cat(sprintf("%3d: %s\n", i, substr(row,1,w)))
  }
  cat("(rows total:", nrow(d), ")\n")
}
dump("00. Background + Methods", 120)
dump("02. Data Sample by Region", 120)
dump("01. Balancing Areas", 80)
