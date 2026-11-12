library(jsonlite)

eia_key <- Sys.getenv("EIA_API_KEY")  # set in ~/.Renviron (never commit keys)
if (!nzchar(eia_key)) stop("Set EIA_API_KEY in ~/.Renviron")

ercot_demand <- data.frame()

offset <- 0

repeat {
  
  url <- paste0(
    "https://api.eia.gov/v2/electricity/rto/region-data/data/?",
    "api_key=", eia_key,
    "&frequency=hourly",
    "&data[0]=value",
    "&facets[respondent][]=ERCO",
    "&facets[type][]=D",
    "&start=2019-01-01T00",
    "&end=2026-09-09T00",
    "&sort[0][column]=period",
    "&sort[0][direction]=asc",
    "&offset=", offset,
    "&length=5000"
  )
  
  response <- fromJSON(url)
  
  chunk <- response$response$data
  
  ercot_demand <- rbind(ercot_demand, chunk)
  
  if (nrow(chunk) < 5000) {
    break
  }
  
  offset <- offset + 5000
}

nrow(ercot_demand)
head(ercot_demand)
tail(ercot_demand)

ercot_demand$period <- as.POSIXct(
  ercot_demand$period,
  format = "%Y-%m-%dT%H",
  tz = "UTC"
)

ercot_demand$value <- as.numeric(ercot_demand$value)

str(ercot_demand)


ercot_demand$month <- format(ercot_demand$period, "%Y-%m")

monthly_demand <- aggregate(
  value ~ month,
  data = ercot_demand,
  FUN = function(x) c(
    avg_load = mean(x),
    peak_load = max(x),
    total_mwh = sum(x)
  )
)

monthly_demand <- data.frame(
  month = monthly_demand$month,
  avg_load_mw = monthly_demand$value[, "avg_load"],
  peak_load_mw = monthly_demand$value[, "peak_load"],
  total_load_mwh = monthly_demand$value[, "total_mwh"]
)

head(monthly_demand)
