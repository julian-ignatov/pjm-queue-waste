# Stage 2.5 -- 00_audit.R : data integrity check on merged Stage1 + LBNL queue data
suppressWarnings(suppressMessages({library(dplyr)}))
options(width=140, scipen=6)

CSV <- here::here("research/ercot/Stage 1/CSV")
m <- read.csv(file.path(CSV,"ERCOT_stage1_queue_merged_monthly.csv"), stringsAsFactors=FALSE)
q <- read.csv(file.path(CSV,"ERCOT_stage1_queue_merged_quarterly.csv"), stringsAsFactors=FALSE)

cat("=== MONTHLY: dim", dim(m), "\n")
cat("range:", min(m$month), "to", max(m$month), "\n")
cat("=== QUARTERLY: dim", dim(q), "\n")
cat("range:", min(q$quarter), "to", max(q$quarter), "\n\n")

cat("--- monthly NA counts (nonzero only) ---\n")
na <- colSums(is.na(m)); print(na[na>0])
cat("\n--- quarterly NA counts (nonzero only) ---\n")
na <- colSums(is.na(q)); print(na[na>0])

cat("\n--- monthly queue vars summary ---\n")
qv <- c("new_gas_mw","new_solar_mw","new_battery_mw","new_wind_mw","new_major_queue_mw")
print(summary(m[,qv]))
cat("\nzero counts monthly:\n"); print(sapply(m[,qv], function(x) sum(x==0, na.rm=TRUE)))

cat("\n--- quarterly queue vars summary ---\n")
print(summary(q[,qv]))
cat("\nzero counts quarterly:\n"); print(sapply(q[,qv], function(x) sum(x==0, na.rm=TRUE)))

cat("\n--- macro vars summary (monthly) ---\n")
print(summary(m[,c("avg_dam_price","henry_hub_price","firm_headroom_gw","peak_load_mw")]))

# does new_major_queue_mw == sum of the four?
m$sum4 <- m$new_gas_mw+m$new_solar_mw+m$new_battery_mw+m$new_wind_mw
cat("\nmax |new_major_queue_mw - sum of 4 techs| (monthly):", max(abs(m$new_major_queue_mw-m$sum4)), "\n")
q$sum4 <- q$new_gas_mw+q$new_solar_mw+q$new_battery_mw+q$new_wind_mw
cat("max |new_major_queue_mw - sum of 4 techs| (quarterly):", max(abs(q$new_major_queue_mw-q$sum4)), "\n")

# does quarterly aggregate reproduce from monthly?
mq <- m %>% group_by(quarter) %>% summarise(
  n=n(), gas=sum(new_gas_mw), solar=sum(new_solar_mw), bat=sum(new_battery_mw), wind=sum(new_wind_mw),
  price=mean(avg_dam_price), hh=mean(henry_hub_price), hr=mean(firm_headroom_gw), pk=mean(peak_load_mw))
chk <- merge(mq, q, by="quarter")
cat("\nquarters with <3 months:", paste(mq$quarter[mq$n<3], collapse=", "), " (n=",sum(mq$n<3),")\n", sep="")
cat("max recon diffs: gas",max(abs(chk$gas-chk$new_gas_mw)), "solar",max(abs(chk$solar-chk$new_solar_mw)),
    "bat",max(abs(chk$bat-chk$new_battery_mw)),"wind",max(abs(chk$wind-chk$new_wind_mw)),
    "price",max(abs(chk$price-chk$avg_dam_price)),"hr",max(abs(chk$hr-chk$firm_headroom_gw)),"\n")

cat("\n--- top 6 monthly gas queue months ---\n")
print(m[order(-m$new_gas_mw), c("month","new_gas_mw","new_major_queue_mw","avg_dam_price","henry_hub_price","firm_headroom_gw")][1:6,])
cat("\n--- top 6 quarterly gas ---\n")
print(q[order(-q$new_gas_mw), c("quarter","new_gas_mw","new_major_queue_mw","avg_dam_price","henry_hub_price","firm_headroom_gw")][1:6,])

cat("\n--- last 8 monthly rows (check for partial-year truncation) ---\n")
print(m[(nrow(m)-7):nrow(m), c("month","new_gas_mw","new_solar_mw","new_battery_mw","new_wind_mw","new_major_queue_mw","avg_dam_price","firm_headroom_gw")])
cat("\n--- last 6 quarterly rows ---\n")
print(q[(nrow(q)-5):nrow(q), c("quarter","new_gas_mw","new_solar_mw","new_battery_mw","new_wind_mw","new_major_queue_mw")])
