suppressPackageStartupMessages({library(data.table)})
options(width=230)
base <- "../Confounding Variables Stage"
files <- c("2021"="ATBe2021.csv","2022"="ATBe2022.csv","2023"="ATBe2023.csv","2024"="ATBe 2024.csv","2025"="ATBe2025.csv")
for (v in names(files)) {
  d <- fread(file.path(base, files[[v]]), showProgress=FALSE); setnames(d, tolower(names(d)))
  d[, cmv := suppressWarnings(as.numeric(core_metric_variable))]
  d[, val := suppressWarnings(as.numeric(value))]
  cat("\n\n######## ATB", v, "########\n")
  cat("technologies:", paste(sort(unique(as.character(d$technology))), collapse=" | "), "\n")
  if ("tax_credit_case" %in% names(d)) cat("tax_credit_case:", paste(sort(unique(as.character(d$tax_credit_case))), collapse=" | "), "\n")
  cat("units for CAPEX:", paste(unique(as.character(d[core_metric_parameter=="CAPEX"]$units)), collapse=" | "), "\n")
  # Solar exact
  sol <- d[technology %in% c("UtilityPV","Utility PV") & cmv==2030 & core_metric_parameter %in% c("CAPEX","LCOE","CF")]
  cat("\n-- SOLAR (technology=UtilityPV) Class5 across case/crp/scenario --\n")
  print(dcast(sol[techdetail=="Class5"], scenario+core_metric_case+crpyears ~ core_metric_parameter, value.var="val",
              fun.aggregate=function(x) round(mean(x),3)))
  # Gas
  gas <- d[grepl("NaturalGas", technology) & cmv==2030 & core_metric_parameter %in% c("CAPEX","LCOE","CF")]
  cat("\n-- GAS techdetail x display_name (2030, Moderate, R&D, CRP30) --\n")
  gg <- gas[scenario=="Moderate" & core_metric_case=="R&D" & as.character(crpyears)=="30"]
  if ("display_name" %in% names(gg)) print(unique(gg[, .(technology, techdetail, display_name)])) else print(unique(gg[,.(technology,techdetail)]))
  print(dcast(gg, technology+techdetail ~ core_metric_parameter, value.var="val", fun.aggregate=function(x) round(mean(x),3)))
  rm(d); gc(verbose=FALSE)
}
