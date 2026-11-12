suppressPackageStartupMessages({library(data.table)})
options(width=200)
base <- "../Confounding Variables Stage"
files <- c("2019"="ATBe2019.csv","2020"="ATBe2020.csv","2021"="ATBe2021.csv","2022"="ATBe2022.csv",
           "2023"="ATBe2023.csv","2024"="ATBe 2024.csv","2025"="ATBe2025.csv")
get1 <- function(d, scen, tech, td=NULL, dn=NULL, par) {
  x <- d[cmv==2030 & scenario==scen & as.character(crpyears)=="30" & core_metric_case=="R&D" &
         core_metric_parameter==par & technology==tech & tax_credit_case==""]
  if (!is.null(td)) x <- x[techdetail %in% td]
  if (!is.null(dn)) x <- x[display_name %in% dn]
  u <- unique(round(x$val, 6)); if (length(u)==0) return(NA_real_)
  if (length(u)>1) { cat("   !! multiple values for", tech, par, ":", paste(u, collapse=", "), "\n"); return(NA_real_) }
  u
}
rows <- list()
for (v in names(files)) {
  d <- fread(file.path(base, files[[v]]), showProgress=FALSE); setnames(d, tolower(names(d)))
  d[, cmv := suppressWarnings(as.numeric(core_metric_variable))]
  d[, val := suppressWarnings(as.numeric(value))]
  if (!"display_name" %in% names(d)) d[, display_name := NA_character_]
  if (!"tax_credit_case" %in% names(d)) d[, tax_credit_case := ""]
  d[is.na(tax_credit_case), tax_credit_case := ""]
  scen <- if ("Moderate" %in% d$scenario) "Moderate" else "Mid"
  cat("--- vintage", v, "scenario used:", scen, "---\n")
  # technology/config selection, documented
  if (v %in% c("2019","2020")) { pvtd <- "KansasCity"; wdtd <- "LTRG4"; gtech<-"NaturalGas"; gtd<-"CCAvgCF"; gdn<-NULL
                                 btech <- "Battery"; btd <- if (v=="2019") NULL else "4Hr Battery Storage" }
  else { pvtd <- "Class5"; wdtd <- "Class4"; gtech <- "NaturalGas_FE"
         btech <- "Utility-Scale Battery Storage"; btd <- "4Hr Battery Storage"
         if (v %in% c("2021","2022")) { gtd <- "CCAvgCF"; gdn <- NULL }
         else if (v=="2023") { gtd <- NULL; gdn <- "NG Combined Cycle (F-Frame)" }
         else { gtd <- "NG 2-on-1 Combined Cycle (F-Frame)"; gdn <- NULL } }
  for (par in c("CAPEX","LCOE","CF")) {
    rows[[length(rows)+1]] <- data.table(vintage=as.integer(v), tech="Solar",   param=par, value=get1(d,scen,"UtilityPV",pvtd,NULL,par))
    rows[[length(rows)+1]] <- data.table(vintage=as.integer(v), tech="Wind",    param=par, value=get1(d,scen,"LandbasedWind",wdtd,NULL,par))
    rows[[length(rows)+1]] <- data.table(vintage=as.integer(v), tech="Battery", param=par, value=get1(d,scen,btech,btd,NULL,par))
    rows[[length(rows)+1]] <- data.table(vintage=as.integer(v), tech="Gas",     param=par, value=get1(d,scen,gtech,gtd,gdn,par))
  }
  rm(d); gc(verbose=FALSE)
}
r <- rbindlist(rows)
cat("\n################ INDEPENDENTLY RE-EXTRACTED ATB PANEL (2030, Mid/Moderate, R&D, CRP30) ################\n")
w <- dcast(r, tech + param ~ vintage, value.var="value")
print(w)
fwrite(r, "analysis/output/atb_reextracted_long.csv"); fwrite(w, "analysis/output/atb_reextracted_wide.csv")
cat("\n################ COMPARISON TO PIPELINE PANEL ################\n")
pipe <- fread("ATB_combined_2019_2025.csv")
setnames(pipe, "atb_vintage", "vintage"); setnames(pipe, "technology", "tech")
pl <- melt(pipe[, .(vintage, tech, CAPEX, LCOE, CF)], id.vars=c("vintage","tech"), variable.name="param", value.name="pipeline")
cmp <- merge(r, pl, by=c("vintage","tech","param"), all=TRUE)
cmp[, match := fifelse(is.na(value)&is.na(pipeline), "both NA",
              fifelse(is.na(value)|is.na(pipeline), "ONE MISSING",
              fifelse(abs(value-pipeline) < 1e-4, "match", "DIFFER")))]
print(cmp[order(param, tech, vintage)], nrows=100)
cat("\nSummary:\n"); print(cmp[, .N, by=match])
