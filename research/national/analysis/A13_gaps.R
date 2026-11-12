suppressPackageStartupMessages({library(data.table)}); options(width=200)
base <- "../Confounding Variables Stage"
cat("######## ATB 2023: is Battery CAPEX available under ANY case/crp? ########\n")
d <- fread(file.path(base,"ATBe2023.csv"), showProgress=FALSE); setnames(d, tolower(names(d)))
d[, cmv := suppressWarnings(as.numeric(core_metric_variable))]; d[, val := suppressWarnings(as.numeric(value))]
b <- d[technology=="Utility-Scale Battery Storage" & techdetail=="4Hr Battery Storage" & cmv==2030]
print(b[, .N, by=.(core_metric_parameter)][order(-N)])
print(unique(b[core_metric_parameter %in% c("CAPEX","OCC","GCC"), .(core_metric_parameter, scenario, core_metric_case, crpyears, val=round(val,2))])[order(core_metric_parameter,scenario,core_metric_case)])
cat("\n-- does ANY 2023 technology have CAPEX? --\n")
print(d[core_metric_parameter=="CAPEX", .N, by=technology][order(-N)][1:8])
rm(d); gc(verbose=FALSE)
cat("\n\n######## ATB 2019 ('Mid' scenario) verification ########\n")
d <- fread(file.path(base,"ATBe2019.csv"), showProgress=FALSE); setnames(d, tolower(names(d)))
d[, cmv := suppressWarnings(as.numeric(core_metric_variable))]; d[, val := suppressWarnings(as.numeric(value))]
cat("technologies:", paste(sort(unique(d$technology)), collapse=" | "), "\n")
s <- d[cmv==2030 & core_metric_case=="R&D" & as.character(crpyears)=="30" & scenario=="Mid" &
       core_metric_parameter %in% c("CAPEX","LCOE","CF")]
for (tc in c("UtilityPV","LandbasedWind","Battery","NaturalGas")) {
  cat("\n--", tc, "--\n")
  x <- s[technology==tc]
  print(dcast(x, techdetail ~ core_metric_parameter, value.var="val", fun.aggregate=function(z) round(mean(z),4)))
}
