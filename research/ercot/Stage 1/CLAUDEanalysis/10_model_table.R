# =============================================================================
# 10_model_table.R -- deliverable C: every model tested, with a recommendation
# Emits MODEL_INVENTORY.md
# =============================================================================
source("00_setup.R")
INV <- read.csv("output/tables/t_master_model_inventory.csv")

# Recommendation for each model family. Assigned by economic and diagnostic
# reasoning (see STAGE1_REPORT.md sections 7-14), not by R-squared.
rec <- function(id) {
  if (id %in% c("G1L_FULL")) return("**PRIMARY** Stage 1 model")
  if (id %in% c("G4L_FULL")) return("**SECONDARY** / robustness model")
  if (id %in% c("MED1","MED2","RENT1","RENT2"))
    return("**ADOPT** as the scarcity-decomposition pair")
  if (id %in% c("SCAR1","SCAR2"))
    return("Descriptive only -- flag is outcome-derived")
  if (grepl("^A_FULL$", id))
    return("Retire: rejected by Box-Cox; 172% out-of-sample MAPE")
  if (grepl("^A_NORMAL$|^B_NORMAL$|^C_NORMAL$|^C2_NORMAL$", id))
    return("Retire: arbitrary threshold, heteroskedastic, serially correlated")
  if (grepl("^A_trend|^F_trend|^H3_", id))
    return("Diagnostic only: demonstrates the trend/capacity collinearity")
  if (grepl("^D_", id))
    return("Retire: structurally unidentifiable (VIF up to 184)")
  if (grepl("^F_(FULL|EX_URI|NORMAL)$|^Fpk_", id))
    return("Keep as a supporting elasticity specification")
  if (grepl("^G1L_|^G4L_", id))
    return("Supporting: subsample stability check on the preferred models")
  if (grepl("^G1_|^G2_|^G3_|^G4_", id))
    return("Superseded by the log versions (G1L / G4L)")
  if (grepl("^H1_|^H2_", id))
    return("Do not report: renewable-share sign is not identified")
  if (grepl("^I[123]_", id))
    return("Negative result: interaction insignificant, do not include")
  if (grepl("^J1_", id)) return("Reject: month dummies do not earn 11 df")
  if (grepl("^J2_", id)) return("Diagnostic: quantifies the unexplained drift")
  if (grepl("^J3_|^J4_", id)) return("Weak: lag adds little on its own")
  if (grepl("^J5_", id)) return("Informative but RESET fails; not preferred")
  if (grepl("^J0_", id)) return("Baseline for the nested F-tests")
  if (id == "E_prior")  return("Reproduction only: technology terms not credible")
  if (id == "E_parsim") return("Better than E_prior; keep d_load and d_hh only")
  if (id == "E_log")    return("Best first-difference form, but RESET fails")
  if (grepl("^E_", id)) return("Diagnostic: shows differencing destroys the signal")
  if (grepl("^A_nocap", id)) return("Diagnostic: cost of dropping capacity")
  "Supporting"
}
INV$recommendation <- sapply(INV$id, rec)
write.csv(INV, "output/tables/t_master_model_inventory.csv", row.names = FALSE)

esc <- function(x) gsub("\\|", "\\\\|", x)
lines <- c(
  "# Stage 1 — Complete Model Inventory",
  "",
  paste0("Every model fitted in this study (", nrow(INV), " specifications). ",
         "Key coefficients are the up-to-four largest by |t|, with p-values in ",
         "parentheses. Diagnostic concerns are flagged when VIF > 10, max ",
         "Cook's D > 0.5, Breusch-Pagan p < 0.05, Breusch-Godfrey(2) p < 0.05, ",
         "or RESET p < 0.05."),
  "",
  paste0("Samples: **FULL** = all 90 months; **EX_URI** = 89 months, Feb-2021 ",
         "removed; **NORMAL** = 88 months, avg_dam_price <= 200; ",
         "**DIFF-NORMAL** = 85 first differences excluding extreme months and ",
         "the months following them; **DIFF-FULL** = 89 contiguous first ",
         "differences."),
  "",
  "| # | ID | Specification | Sample | n | R² | Adj R² | Key coefficients (p) | Diagnostic concerns | Recommendation |",
  "|---:|---|---|---|---:|---:|---:|---|---|---|")
for (i in seq_len(nrow(INV))) {
  r <- INV[i, ]
  lines <- c(lines, sprintf("| %d | `%s` | %s | %s | %d | %.3f | %.3f | %s | %s | %s |",
    i, r$id, esc(r$specification), r$sample, r$n, r$r2, r$adj_r2,
    esc(r$key_coefficients), esc(r$diagnostic_concerns), r$recommendation))
}
lines <- c(lines, "",
  "## Out-of-sample comparison",
  "",
  "Expanding-window one-step-ahead forecasts, 54 forecasts beginning 2022-01.",
  "Log models retransformed with a Duan smearing factor so all errors are on",
  "the dollar scale. February 2021 is always in the training window.",
  "")
O <- read.csv("output/tables/t_oos.csv")
lines <- c(lines,
  "| Model | MAE | RMSE | Median AE | MAPE |", "|---|---:|---:|---:|---:|")
for (i in seq_len(nrow(O)))
  lines <- c(lines, sprintf("| %s | $%.2f | $%.2f | $%.2f | %.1f%% |",
    O$model[i], O$MAE[i], O$RMSE[i], O$median_AE[i], O$MAPE[i]))

writeLines(lines, "MODEL_INVENTORY.md")
cat("wrote MODEL_INVENTORY.md with", nrow(INV), "models\n")
