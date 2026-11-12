# =============================================================================
# 11_build_report_html.R -- inline the figures into report_template.html and
# write the self-contained page that gets published.
# =============================================================================
suppressPackageStartupMessages(library(jsonlite))

tpl  <- readLines("report_template.html", warn = FALSE, encoding = "UTF-8")
html <- paste(tpl, collapse = "\n")

figs <- regmatches(html, gregexpr("\\{\\{FIG:[^}]+\\}\\}", html))[[1]]
cat("figures to inline:", length(figs), "\n")

for (tok in unique(figs)) {
  f    <- sub("\\{\\{FIG:(.*)\\}\\}", "\\1", tok)
  path <- file.path("output/figures", f)
  stopifnot(file.exists(path))
  raw  <- readBin(path, "raw", file.info(path)$size)
  uri  <- paste0("data:image/png;base64,", base64_enc(raw))
  alt  <- gsub("_", " ", sub("\\.png$", "", f))
  img  <- sprintf('<img src="%s" alt="%s" loading="lazy">', uri, alt)
  html <- gsub(tok, img, html, fixed = TRUE)
  cat("  inlined", f, "-", round(file.info(path)$size / 1024), "KB\n")
}

con <- file("ercot_stage1_report.html", open = "wb")
writeBin(charToRaw(html), con)
close(con)
cat("\nwrote ercot_stage1_report.html --",
    round(file.info("ercot_stage1_report.html")$size / 1024 / 1024, 2), "MB\n")
