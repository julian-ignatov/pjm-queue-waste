# =============================================================================
# 01b_price_provenance.R -- independent recomputation of the monthly DAM price
# from the raw ERCOT HB_NORTH workbooks, plus the hourly price distribution
# that the monthly average conceals.
# =============================================================================
suppressPackageStartupMessages(library(readxl))
sink("output/01b_price_provenance.txt", split = TRUE)

files <- list.files("../RawData/Prices", pattern = "xlsx$",
                    full.names = TRUE, recursive = TRUE)
yrs <- sub(".*DAMLZHBSPP_(\\d{4})\\.xlsx$", "\\1", files)

res <- list()
for (i in seq_along(files)) {
  for (sh in excel_sheets(files[i])) {
    x <- suppressMessages(read_excel(files[i], sheet = sh))
    if (nrow(x) == 0) next
    h <- x[x[["Settlement Point"]] == "HB_NORTH", ]
    if (nrow(h) == 0) next
    p <- as.numeric(h[["Settlement Point Price"]])
    mn <- format(as.Date(paste(yrs[i], sh, "01"), format = "%Y %b %d"), "%Y-%m")
    res[[length(res) + 1]] <- data.frame(
      month = mn, n_hours = length(p),
      mean = mean(p), median = median(p), sd = sd(p),
      p05 = quantile(p, .05), p95 = quantile(p, .95),
      max = max(p), min = min(p),
      hrs_neg = sum(p < 0), hrs_gt100 = sum(p > 100),
      hrs_gt500 = sum(p > 500), hrs_gt1000 = sum(p > 1000),
      share_top1pct_of_sum = sum(sort(p, TRUE)[1:max(1, round(.01 * length(p)))]) / sum(p),
      row.names = NULL)
  }
}
hourly <- do.call(rbind, res)
hourly <- hourly[order(hourly$month), ]
write.csv(hourly, "output/tables/t_hourly_price_stats.csv", row.names = FALSE)

merged <- read.csv("../CSV/stage1_merged_dataset.csv")
cmp <- merge(merged[, c("month", "avg_dam_price")], hourly, by = "month",
             all = TRUE)
cmp$delta <- cmp$avg_dam_price - cmp$mean

cat("\n=== Reproduction of avg_dam_price from raw ERCOT workbooks ===\n")
cat("max |merged - recomputed| over matched months:",
    max(abs(cmp$delta), na.rm = TRUE), "\n")
cat("months in raw price data but NOT in merged panel:\n")
print(cmp[is.na(cmp$avg_dam_price), c("month", "n_hours", "mean", "max")],
      row.names = FALSE)

cat("\n=== Hours per month (DST / completeness) ===\n")
print(hourly[hourly$n_hours != 744 & hourly$n_hours != 720 &
             hourly$n_hours != 672 & hourly$n_hours != 696,
             c("month", "n_hours")], row.names = FALSE)

cat("\n=== What the monthly mean hides: concentration of the monthly total ===\n")
top <- hourly[order(-hourly$mean), ][1:12, ]
print(top[, c("month","mean","median","max","hrs_gt100","hrs_gt500",
              "hrs_gt1000","share_top1pct_of_sum")], row.names = FALSE)

cat("\n=== Negative-price hours by year (cannibalisation indicator) ===\n")
hourly$yr <- substr(hourly$month, 1, 4)
print(aggregate(cbind(n_hours, hrs_neg, hrs_gt100) ~ yr, hourly, sum),
      row.names = FALSE)

cat("\n=== Mean vs median monthly price: scarcity skew by year ===\n")
agg <- aggregate(cbind(mean, median) ~ yr, hourly, mean)
agg$mean_over_median <- round(agg$mean / agg$median, 3)
print(agg, row.names = FALSE)

sink()
cat("\nwrote output/01b_price_provenance.txt\n")
