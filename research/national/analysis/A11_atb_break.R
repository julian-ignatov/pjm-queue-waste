suppressPackageStartupMessages({library(data.table)})
options(width=200)
base <- "../Confounding Variables Stage"
files <- c("2019"="ATBe2019.csv","2020"="ATBe2020.csv","2021"="ATBe2021.csv","2022"="ATBe2022.csv",
           "2023"="ATBe2023.csv","2024"="ATBe 2024.csv","2025"="ATBe2025.csv")
out <- list()
for (v in names(files)) {
  d <- fread(file.path(base, files[[v]]), showProgress=FALSE); setnames(d, tolower(names(d)))
  d[, cmv := suppressWarnings(as.numeric(core_metric_variable))]
  d[, val := suppressWarnings(as.numeric(value))]
  if (!"display_name" %in% names(d)) d[, display_name := NA_character_]
  if (!"tax_credit_case" %in% names(d)) d[, tax_credit_case := ""]
  scen <- if ("Moderate" %in% d$scenario) "Moderate" else "Mid"
  sel <- function(tech, td=NULL, dn=NULL) {
    x <- d[cmv==2030 & scenario==scen & as.character(crpyears)=="30" &
           core_metric_parameter %in% c("CAPEX","LCOE","CF") & technology==tech & tax_credit_case %in% c("","ITC","PTC")]
    if (!is.null(td)) x <- x[techdetail %in% td]
    if (!is.null(dn)) x <- x[display_name %in% dn]
    x[, .(vintage=v, tech=tech, core_metric_case, tax_credit_case, param=core_metric_parameter,
          value=round(mean(val),3)), by=.(core_metric_case, tax_credit_case, core_metric_parameter)][
      , .(vintage, tech, case=core_metric_case, tc=tax_credit_case, param, value)]
  }
  pv <- if (v %in% c("2019","2020")) sel("UtilityPV", td=c("KansasCity")) else sel("UtilityPV", td="Class5")
  wd <- if (v %in% c("2019","2020")) sel("LandbasedWind", td=c("LTRG4")) else sel("LandbasedWind", td="Class4")
  out[[v]] <- rbind(pv, wd)
  rm(d); gc(verbose=FALSE)
}
r <- rbindlist(out)
cat("################ SOLAR (Utility PV, Class5/KansasCity, 2030, Moderate, CRP30) ################\n")
print(dcast(r[tech=="UtilityPV"], param + case + tc ~ vintage, value.var="value"))
cat("\n################ WIND (Land-based, Class4/LTRG4, 2030, Moderate, CRP30) ################\n")
print(dcast(r[tech=="LandbasedWind"], param + case + tc ~ vintage, value.var="value"))
fwrite(r, "analysis/output/atb_case_comparison.csv")
