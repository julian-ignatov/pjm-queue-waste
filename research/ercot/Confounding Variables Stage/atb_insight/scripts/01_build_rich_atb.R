# 01_build_rich_atb.R
# Build the rich ATB analysis dataset from ATB_ercot_full.csv for the four
# representative configurations, keeping every financial case, scenario, CRP,
# tax-credit case and forecast year, and adding technology-level financing
# variables. Nothing is relabelled: CAPEX, OCC, GCC, CFC stay separate metrics.
suppressMessages({library(data.table); library(dplyr); library(tidyr)})
ROOT <- here::here("research/ercot/Confounding Variables Stage")
RO   <- file.path(ROOT, "research_outputs")
OUT  <- file.path(ROOT, "atb_insight/data")

f <- fread(file.path(RO, "ATB_ercot_full.csv"), showProgress = FALSE)
f[tax_credit_case == "" | is.na(tax_credit_case), tax_credit_case := "none"]
f[, crpyears := as.character(crpyears)]

# ---- 1. representative configuration crosswalk (methodology already fixed) ----
rep <- f[
  (queue_technology == "Battery" & (techdetail == "4Hr Battery Storage" |
                                    (atb_year == 2019 & techdetail == "*"))) |
  (queue_technology == "Gas"     & (techdetail == "CCAvgCF" |
                                    (atb_year == 2023 & techdetail2 == "F-Frame CC") |
                                    techdetail == "NG 2-on-1 Combined Cycle (F-Frame)")) |
  (queue_technology == "Solar"   & techdetail == "Class5") |
  (queue_technology == "Wind"    & techdetail == "Class4")
]
rep[, comparability := fifelse(queue_technology %in% c("Solar", "Wind") & atb_year <= 2020,
                               "pre-break (not used)", "Primary")]
# Solar/Wind 2019-2020 use location / LTRG systems; Class5/Class4 do not exist there,
# so the filter above already excludes them. Add the 2019-2020 pre-break series
# separately for graphical context only (a single mid-resource configuration).
pre <- f[(queue_technology == "Solar" & atb_year <= 2020 & techdetail == "KansasCity") |
         (queue_technology == "Wind"  & atb_year <= 2020 & techdetail == "LTRG4")]
pre[, comparability := "pre-break context only"]

# ---- 2. technology-level financing variables (techdetail == '*') ----
fin_params <- c("WACC Real", "WACC Nominal", "Debt Fraction",
                "Calculated Interest Rate Real", "Calculated Rate of Return on Equity Real",
                "Interest Rate Nominal", "Rate of Return on Equity Nominal",
                "Inflation Rate", "Tax Rate (Federal and State)", "FCR", "CRF")
fin <- f[core_metric_parameter %in% fin_params & techdetail == "*"]
fin[, comparability := "technology-level financing"]

rich <- rbindlist(list(rep, pre, fin), use.names = TRUE, fill = TRUE)
rich <- rich[, .(atb_vintage = atb_year, technology = queue_technology,
                 source_technology = technology, techdetail, techdetail2, display_name,
                 forecast_year = core_metric_variable_num, scenario,
                 financial_case = core_metric_case, tax_credit_case, crpyears,
                 metric = core_metric_parameter, units, value = value_num, comparability)]
rich <- unique(rich)
setorder(rich, technology, metric, atb_vintage, financial_case, scenario, crpyears, forecast_year)
fwrite(rich, file.path(OUT, "ATB_rich_long.csv"))
cat("ATB_rich_long rows:", nrow(rich), "\n")

# ---- 3. dollar-year table (ATB documentation; 2025 assumed by pattern) ----
# CPI-U annual averages (BLS), the deflator ATB itself uses for dollar-year conversion.
cpi <- data.table(dollar_year = 2017:2024,
                  cpi_u = c(245.120, 251.107, 255.657, 258.811, 270.970, 292.655, 304.702, 313.689))
dy <- data.table(atb_vintage = 2019:2025, dollar_year = 2017:2023,
                 source = c(rep("ATB documentation", 6), "assumed by pattern (2025 docs not verified)"))
dy <- merge(dy, cpi, by = "dollar_year")
dy[, deflator_to_2023usd := 304.702 / cpi_u]
fwrite(dy, file.path(OUT, "atb_dollar_years.csv"))
print(dy)

# ---- 4. quick audit of what exists per technology x vintage x metric x case ----
aud <- rich[comparability != "pre-break context only",
            .(n = .N, cases = paste(sort(unique(financial_case)), collapse = "|"),
              tcc = paste(sort(unique(tax_credit_case)), collapse = "|"),
              crps = paste(sort(unique(crpyears)), collapse = "|"),
              fy_min = min(forecast_year), fy_max = max(forecast_year)),
            by = .(technology, metric, atb_vintage)]
setorder(aud, technology, metric, atb_vintage)
fwrite(aud, file.path(OUT, "audit_metric_availability.csv"))
print(as.data.frame(aud[metric %in% c("LCOE", "CF", "WACC Real", "Debt Fraction", "FCR", "CRF")]), width = 200)
