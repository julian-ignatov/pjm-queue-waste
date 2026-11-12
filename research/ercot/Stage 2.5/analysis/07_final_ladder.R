suppressWarnings(suppressMessages({library(sandwich); library(lmtest)}))
options(width=175, scipen=6)
D <- readRDS(here::here("research/ercot/Stage 2.5/analysis/output/data_shares.rds")); m <- D$m; q <- D$q
HAC <- function(f,L) tryCatch(NeweyWest(f,lag=L,prewhite=FALSE,adjust=TRUE),error=function(e) vcov(f))
gc1 <- function(f,x,L){ ct<-coeftest(f,vcov.=HAC(f,L)); i<-match(x,rownames(ct)); c(ct[i,1],ct[i,4]) }
m$yr <- substr(m$month,1,4); q$yr <- substr(q$quarter,1,4)
m$lprw <- pmin(m$lprice, quantile(m$lprice,.95)); m$lprw_l3 <- c(rep(NA,3),head(m$lprw,-3))

ladder <- function(dat,dep,x,freq){
  L <- if(freq=="M") 4 else 2
  ex_s <- if(freq=="M") "+ s1+c1+s2+c2" else "+ qf"
  ff <- function(rhs, d=dat) lm(as.formula(paste(dep,"~",rhs)), d)
  r  <- cor(dat[[dep]],dat[[x]],use="complete.obs")
  a  <- gc1(ff(x),x,L); b <- gc1(ff(paste(x,"+ t")),x,L); cc <- gc1(ff(paste(x,"+ t",ex_s)),x,L)
  dd <- gc1(ff(paste(x,"+ t + I(t^2)",ex_s)),x,L)
  d21 <- dat[dat$yr!="2021",]; ee <- gc1(ff(paste(x,"+ t",ex_s), d21),x,L)
  data.frame(freq=freq,dep=dep,x=x,raw_cor=r,
             b_S1=a[1],p_S1=a[2], b_trend=b[1],p_trend=b[2], b_trseas=cc[1],p_trseas=cc[2],
             b_quad=dd[1],p_quad=dd[2], b_no2021=ee[1],p_no2021=ee[2])
}
rows <- rbind(
  ladder(m,"y_gas","hr_l3","M"),      ladder(q,"y_gas","hr_l1","Q"),
  ladder(m,"y_gas","lpr_l3","M"),     ladder(q,"y_gas","lpr_l1","Q"),
  ladder(m,"y_gas","hh_l3","M"),      ladder(q,"y_gas","hh_l1","Q"),
  ladder(m,"y_solar","lpr_l3","M"),   ladder(q,"y_solar","lpr_l1","Q"),
  ladder(m,"y_battery","lpr_l3","M"), ladder(q,"y_battery","lpr_l1","Q"),
  ladder(m,"y_battery","hh_l3","M"),  ladder(q,"y_battery","hh_l1","Q"),
  ladder(m,"y_wind","lpr_l3","M"),    ladder(q,"y_wind","hr_l2","Q"),
  ladder(m,"y_total","hr_l3","M"),    ladder(q,"y_total","hr_l1","Q"),
  ladder(m,"sh_battery","lpr_l3","M"),ladder(q,"sh_battery","lpr_l1","Q"),
  ladder(m,"sh_battery","hh_l3","M"), ladder(q,"sh_battery","hh_l1","Q"),
  ladder(m,"sh_solar","lpr_l3","M"),  ladder(q,"sh_solar","lpr_l1","Q"),
  ladder(m,"sh_gas","lpr_l3","M"),    ladder(q,"sh_gas","lpr_l1","Q"),
  ladder(m,"sh_gas","hr_l3","M"),     ladder(q,"sh_gas","hr_l1","Q"),
  ladder(m,"sh_wind","lpr_l3","M"),   ladder(q,"sh_wind","lpr_l1","Q"))
cat("############ MASTER LADDER: coefficient and HAC p-value at each control level ############\n")
cat("(b_ = coefficient, p_ = HAC p-value; S1=bivariate, trend=+linear trend, trseas=+trend+seasonality,\n quad=+quadratic trend+seasonality, no2021=+trend+seas excluding calendar 2021)\n\n")
num <- sapply(rows, is.numeric); rows[num] <- lapply(rows[num], function(v) round(v,4))
print(rows, row.names=FALSE)
write.csv(rows,here::here("research/ercot/Stage 2.5/analysis/output/tables/master_ladder.csv"),row.names=FALSE)
cat("\nSurvivors at p<0.05 through the QUADRATIC-trend column:",
    paste(with(rows, paste0(freq,":",dep,"~",x))[rows$p_quad<0.05], collapse=", "), "\n")
cat("Survivors at p<0.05 through the EXCL-2021 column:",
    paste(with(rows, paste0(freq,":",dep,"~",x))[rows$p_no2021<0.05], collapse=", "), "\n")
