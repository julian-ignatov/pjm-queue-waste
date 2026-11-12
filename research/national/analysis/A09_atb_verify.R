# A09: Independent re-extraction of ATB 2030 / Moderate / R&D / 30yr CRP
suppressPackageStartupMessages({library(data.table)})
options(width=230)
base <- "../Confounding Variables Stage"
files <- c("2019"="ATBe2019.csv","2020"="ATBe2020.csv","2021"="ATBe2021.csv","2022"="ATBe2022.csv",
           "2023"="ATBe2023.csv","2024"="ATBe 2024.csv","2025"="ATBe2025.csv")
res <- list()
for (v in names(files)) {
  d <- fread(file.path(base, files[[v]]), showProgress=FALSE)
  setnames(d, tolower(names(d)))
  cat("\n#### ATB vintage", v, " rows:", nrow(d), " atb_year values:", paste(unique(d$atb_year), collapse=","), "\n")
  cat("  scenarios:", paste(sort(unique(as.character(d$scenario))), collapse=" | "), "\n")
  cat("  cases:", paste(sort(unique(as.character(d$core_metric_case))), collapse=" | "), "\n")
  cat("  crpyears:", paste(sort(unique(as.character(d$crpyears))), collapse=" | "), "\n")
  cat("  params:", paste(sort(unique(as.character(d$core_metric_parameter))), collapse=" | "), "\n")
  d[, cmv := suppressWarnings(as.numeric(core_metric_variable))]
  d[, val := suppressWarnings(as.numeric(value))]
  scen <- if ("Moderate" %in% d$scenario) "Moderate" else "Mid"
  sub <- d[cmv==2030 & scenario==scen & core_metric_case=="R&D" & as.character(crpyears)=="30" &
           core_metric_parameter %in% c("CAPEX","LCOE","CF","OCC")]
  # Wind class 4 land-based
  w <- sub[grepl("^LandbasedWind|^Land-Based Wind|^LandBasedWind", technology, ignore.case=TRUE) |
             grepl("landbased", technology, ignore.case=TRUE)]
  cat("  -- land-based wind techdetails:", paste(sort(unique(as.character(w$techdetail))), collapse=" | "), "\n")
  print(dcast(w[techdetail %in% c("Class4","Class 4","LTRG1","LTRG4")], techdetail ~ core_metric_parameter,
              value.var="val", fun.aggregate=function(x) round(mean(x),4)))
  s <- sub[grepl("UtilityPV|Utility PV|Utility-Scale PV", technology, ignore.case=TRUE)]
  cat("  -- utility PV techdetails:", paste(sort(unique(as.character(s$techdetail))), collapse=" | "), "\n")
  print(dcast(s[grepl("Class5|Class 5|KansasCity|Phoenix", techdetail)], techdetail ~ core_metric_parameter,
              value.var="val", fun.aggregate=function(x) round(mean(x),4)))
  b <- sub[grepl("Battery|Storage", technology, ignore.case=TRUE) & !grepl("Pumped|Commercial|Residential|Utility PV|PVPlusBattery|Hydro", technology, ignore.case=TRUE)]
  cat("  -- battery technologies:", paste(sort(unique(as.character(b$technology))), collapse=" | "), "\n")
  cat("  -- battery techdetails:", paste(sort(unique(as.character(b$techdetail))), collapse=" | "), "\n")
  print(dcast(b[grepl("4Hr|4 Hr|4hr", techdetail)], technology + techdetail ~ core_metric_parameter,
              value.var="val", fun.aggregate=function(x) round(mean(x),4)))
  g <- sub[grepl("NaturalGas", technology, ignore.case=TRUE)]
  cat("  -- gas techdetails:", paste(sort(unique(as.character(g$techdetail))), collapse=" | "), "\n")
  print(dcast(g[grepl("^CCAvgCF|^CC$", techdetail)], technology + techdetail ~ core_metric_parameter,
              value.var="val", fun.aggregate=function(x) round(mean(x),4)))
  rm(d); gc(verbose=FALSE)
}
