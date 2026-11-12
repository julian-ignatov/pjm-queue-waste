suppressPackageStartupMessages({library(readxl); library(dplyr)})
options(width=220)
xl <- "../Stage 1/RawData/LBNL_Ix_Queue_Data_File_thru2025.xlsx"
cb <- read_excel(xl, sheet="04. Data Codebook", col_names=FALSE, .name_repair="minimal")
cat("=== CODEBOOK ===\n")
for (i in 1:nrow(cb)) {
  row <- paste(na.omit(unlist(cb[i,])), collapse=" | ")
  if (nzchar(trimws(row))) cat(sprintf("%3d: %s\n", i, substr(row,1,400)))
}
