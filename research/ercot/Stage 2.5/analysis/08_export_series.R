suppressWarnings(suppressMessages({library(sandwich); library(lmtest)}))
D <- readRDS(here::here("research/ercot/Stage 2.5/analysis/output/data_shares.rds")); m <- D$m; q <- D$q
HAC <- function(f,L) tryCatch(NeweyWest(f,lag=L,prewhite=FALSE,adjust=TRUE),error=function(e) vcov(f))
cat("QUARTERLY quarter,price,sh_gas,sh_solar,sh_battery,sh_wind,gas_gw,total_gw,headroom\n")
for(i in 1:nrow(q)) cat(sprintf("%s,%.1f,%.3f,%.3f,%.3f,%.3f,%.2f,%.2f,%.1f\n", q$quarter[i], q$avg_dam_price[i],
  q$sh_gas[i],q$sh_solar[i],q$sh_battery[i],q$sh_wind[i],q$new_gas_mw[i]/1000,q$new_major_queue_mw[i]/1000,q$firm_headroom_gw[i]))
cat("\nHEADROOM_BY_MONTH ")
cat(paste(round(tapply(m$firm_headroom_gw,m$mo,mean),1),collapse=","),"\n")
cat("PEAKLOAD_BY_MONTH ")
cat(paste(round(tapply(m$peak_load_mw,m$mo,mean)/1000,1),collapse=","),"\n")
lagit <- function(x,k) if(k>=0) c(rep(NA,k),head(x,length(x)-k)) else c(tail(x,length(x)+k),rep(NA,-k))
cat("\nLEADLAG k,coef,se\n")
for(k in c(-6,-4,-3,-2,-1,0,1,2,3,4,6,9,12)){ m$xx <- lagit(m$lprice,k)
  f <- lm(sh_battery ~ xx + t + s1+c1+s2+c2, m); ct <- coeftest(f,vcov.=HAC(f,4))
  cat(sprintf("%d,%.4f,%.4f\n",k,ct["xx",1],ct["xx",2])) }
