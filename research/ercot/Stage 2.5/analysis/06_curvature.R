suppressWarnings(suppressMessages({library(sandwich); library(lmtest)}))
options(width=170, scipen=6)
D <- readRDS(here::here("research/ercot/Stage 2.5/analysis/output/data_shares.rds")); m <- D$m; q <- D$q
HAC <- function(fit,L) tryCatch(NeweyWest(fit,lag=L,prewhite=FALSE,adjust=TRUE),error=function(e) vcov(fit))
rep1 <- function(fit,x,L,lab){ ct <- coeftest(fit,vcov.=HAC(fit,L)); i <- match(x,rownames(ct))
  data.frame(spec=lab,coef=ct[i,1],se=ct[i,2],p_hac=ct[i,4],p_ols=summary(fit)$coefficients[i,4],
             adjR2=summary(fit)$adj.r.squared,n=nobs(fit)) }
cat("### Both series are hump-shaped over 2019-2025 ###\n")
cat("corr(log price, battery share) raw =", round(cor(m$lprice,m$sh_battery),3),
    "| after removing linear trend =", round(cor(resid(lm(lprice~t,m)),resid(lm(sh_battery~t,m))),3),
    "| after removing quadratic trend =", round(cor(resid(lm(lprice~t+I(t^2),m)),resid(lm(sh_battery~t+I(t^2),m))),3), "\n")
cat("quadratic-trend fit to log price: adjR2 =", round(summary(lm(lprice~t+I(t^2),m))$adj.r.squared,3),
    "| to battery share: adjR2 =", round(summary(lm(sh_battery~t+I(t^2),m))$adj.r.squared,3), "\n\n")
T <- rbind(
 rep1(lm(sh_battery ~ lpr_l3 + t + s1+c1+s2+c2, m),"lpr_l3",4,"M battery: linear trend"),
 rep1(lm(sh_battery ~ lpr_l3 + t + I(t^2) + s1+c1+s2+c2, m),"lpr_l3",4,"M battery: quadratic trend"),
 rep1(lm(sh_battery ~ lpr_l3 + t + I(t^2) + I(t^3) + s1+c1+s2+c2, m),"lpr_l3",4,"M battery: cubic trend"),
 rep1(lm(sh_solar ~ lpr_l3 + t + s1+c1+s2+c2, m),"lpr_l3",4,"M solar: linear trend"),
 rep1(lm(sh_solar ~ lpr_l3 + t + I(t^2) + s1+c1+s2+c2, m),"lpr_l3",4,"M solar: quadratic trend"),
 rep1(lm(sh_solar ~ lpr_l3 + t + I(t^2) + I(t^3) + s1+c1+s2+c2, m),"lpr_l3",4,"M solar: cubic trend"),
 rep1(lm(sh_battery ~ lpr_l1 + t + qf, q),"lpr_l1",2,"Q battery: linear trend"),
 rep1(lm(sh_battery ~ lpr_l1 + t + I(t^2) + qf, q),"lpr_l1",2,"Q battery: quadratic trend"),
 rep1(lm(sh_solar ~ lpr_l1 + t + qf, q),"lpr_l1",2,"Q solar: linear trend"),
 rep1(lm(sh_solar ~ lpr_l1 + t + I(t^2) + qf, q),"lpr_l1",2,"Q solar: quadratic trend"),
 rep1(lm(y_gas ~ lpr_l1 + t + qf, q),"lpr_l1",2,"Q gas MW: linear trend"),
 rep1(lm(y_gas ~ lpr_l1 + t + I(t^2) + qf, q),"lpr_l1",2,"Q gas MW: quadratic trend"))
T$stars <- ifelse(T$p_hac<.05,"**",ifelse(T$p_hac<.10,"*",""))
print(T,row.names=FALSE,digits=3)
