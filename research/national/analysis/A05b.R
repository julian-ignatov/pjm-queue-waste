suppressPackageStartupMessages({library(readxl); library(dplyr)})
options(width=250)
xl <- "../Stage 1/RawData/LBNL_Ix_Queue_Data_File_thru2025.xlsx"
d <- suppressMessages(read_excel(xl, sheet="05. Annual Requests", col_names=FALSE, .name_repair="minimal"))
for (i in 40:nrow(d)) { vals <- unlist(d[i,]); vals <- ifelse(is.na(vals),"",as.character(vals)); cat(sprintf("%3d: %s\n", i, paste(vals, collapse=" | "))) }
cat("\n\n### 21. Operational Volume Trend ###\n")
d2 <- suppressMessages(read_excel(xl, sheet="21. Operational Volume Trend", col_names=FALSE, .name_repair="minimal"))
for (i in 1:min(60,nrow(d2))) { vals <- unlist(d2[i,]); vals <- ifelse(is.na(vals),"",as.character(vals)); r <- paste(vals, collapse=" | "); if (nzchar(trimws(gsub("[|]","",r)))) cat(sprintf("%3d: %s\n", i, substr(r,1,250))) }
