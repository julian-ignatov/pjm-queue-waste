# Stage 2.5 -- 04_decisive.R : decisive tests on the battery/solar-share price candidate
suppressWarnings(suppressMessages({library(sandwich); library(lmtest)}))
options(width=170, scipen=6)
D <- readRDS(here::here("research/ercot/Stage 2.5/analysis/output/data_shares.rds")); m <- D$m; q <- D$q
HAC <- function(fit,L) tryCatch(NeweyWest(fit,lag=L,prewhite=FALSE,adjust=TRUE),error=function(e) vcov(fit))
rep1 <- function(fit,x,L=4,lab=""){
  ct <- coeftest(fit,vcov.=HAC(fit,L)); i <- match(x,rownames(ct)); if(is.na(i)) i<-2
  data.frame(spec=lab,coef=ct[i,1],se_hac=ct[i,2],p_hac=ct[i,4],
             p_ols=summary(fit)$coefficients[i,4],adjR2=summary(fit)$adj.r.squared,n=nobs(fit))
}
lagit <- function(x,k) if(k>=0) c(rep(NA,k),head(x,length(x)-k)) else c(tail(x,length(x)+k),rep(NA,-k))
dl <- function(x) c(NA,diff(x))

cat("############ (1) FIRST-DIFFERENCE LEAD/LAG PROFILE (monthly) ############\n")
cat("If the association is a developer RESPONSE, positive lags should dominate leads.\n\n")
prof <- list()
for(k in c(-6,-4,-3,-2,-1,0,1,2,3,4,6,9,12)){
  x <- dl(lagit(m$lprice,k))
  for(dep in c("sh_battery","sh_solar")){
    d <- data.frame(dy=dl(m[[dep]]), dx=x, s1=m$s1,c1=m$c1,s2=m$s2,c2=m$c2)
    prof[[length(prof)+1]] <- rep1(lm(dy ~ dx + s1+c1+s2+c2, d),"dx",4,sprintf("%s  FD lag %+d",dep,k))
  }
}
P <- do.call(rbind,prof); P$stars <- ifelse(P$p_hac<.05,"**",ifelse(P$p_hac<.10,"*",""))
print(P[order(P$spec),],row.names=FALSE,digits=3)

cat("\n############ (2) FD SUBSAMPLE STABILITY (monthly, lag 3) ############\n")
d <- data.frame(dy_b=dl(m$sh_battery), dy_s=dl(m$sh_solar), dx=dl(m$lpr_l3),
                s1=m$s1,c1=m$c1,s2=m$s2,c2=m$c2, yr=substr(m$month,1,4), mn=m$month)
S <- rbind(
 rep1(lm(dy_b ~ dx + s1+c1+s2+c2, d),"dx",4,"battery FD full"),
 rep1(lm(dy_b ~ dx + s1+c1+s2+c2, d[1:42,]),"dx",4,"battery FD 2019-22"),
 rep1(lm(dy_b ~ dx + s1+c1+s2+c2, d[43:84,]),"dx",4,"battery FD 2022-25"),
 rep1(lm(dy_b ~ dx + s1+c1+s2+c2, d[substr(d$yr,1,4)!="2021",]),"dx",4,"battery FD excl 2021"),
 rep1(lm(dy_s ~ dx + s1+c1+s2+c2, d),"dx",4,"solar FD full"),
 rep1(lm(dy_s ~ dx + s1+c1+s2+c2, d[1:42,]),"dx",4,"solar FD 2019-22"),
 rep1(lm(dy_s ~ dx + s1+c1+s2+c2, d[43:84,]),"dx",4,"solar FD 2022-25"),
 rep1(lm(dy_s ~ dx + s1+c1+s2+c2, d[substr(d$yr,1,4)!="2021",]),"dx",4,"solar FD excl 2021"))
S$stars <- ifelse(S$p_hac<.05,"**",ifelse(S$p_hac<.10,"*",""))
print(S,row.names=FALSE,digits=3)

cat("\n############ (3) DYNAMIC SPEC: lagged dependent variable ############\n")
m$sh_b_l1 <- lagit(m$sh_battery,1); m$sh_s_l1 <- lagit(m$sh_solar,1)
q$sh_b_l1 <- lagit(q$sh_battery,1); q$sh_s_l1 <- lagit(q$sh_solar,1)
Z <- rbind(
 rep1(lm(sh_battery ~ lpr_l3 + sh_b_l1 + t + s1+c1+s2+c2, m),"lpr_l3",4,"M battery: +lagged dep"),
 rep1(lm(sh_solar   ~ lpr_l3 + sh_s_l1 + t + s1+c1+s2+c2, m),"lpr_l3",4,"M solar: +lagged dep"),
 rep1(lm(sh_battery ~ lpr_l1 + sh_b_l1 + t + qf, q),"lpr_l1",2,"Q battery: +lagged dep"),
 rep1(lm(sh_solar   ~ lpr_l1 + sh_s_l1 + t + qf, q),"lpr_l1",2,"Q solar: +lagged dep"))
Z$stars <- ifelse(Z$p_hac<.05,"**",ifelse(Z$p_hac<.10,"*",""))
print(Z,row.names=FALSE,digits=3)

cat("\n############ (4) SCARCITY-PERIOD PLACEBO: randomised-lag distribution ############\n")
cat("How often does a randomly chosen 3-month-lagged macro series beat the observed t-stat?\n")
set.seed(42)
obs_t <- abs(coeftest(lm(sh_battery ~ lpr_l3 + t + s1+c1+s2+c2, m), vcov.=HAC(lm(sh_battery ~ lpr_l3 + t + s1+c1+s2+c2, m),4))["lpr_l3",3])
bt <- replicate(2000, {
  # block-bootstrap the price series (12-month blocks) to preserve its own persistence, break link to queue
  n <- nrow(m); bl <- 12; nb <- ceiling(n/bl)
  st <- sample(1:(n-bl+1), nb, replace=TRUE)
  xs <- unlist(lapply(st, function(s) m$lprice[s:(s+bl-1)]))[1:n]
  xx <- lagit(xs,3)
  f <- lm(m$sh_battery ~ xx + m$t + m$s1+m$c1+m$s2+m$c2)
  ct <- try(coeftest(f, vcov.=HAC(f,4)), silent=TRUE)
  if(inherits(ct,"try-error")) NA else abs(ct["xx",3])
})
cat("observed |t| =",round(obs_t,2)," bootstrap P(|t|_placebo >= observed) =",round(mean(bt>=obs_t,na.rm=TRUE),3),"\n")

cat("\n############ (5) HEADROOM RE-EXAMINED: is it just seasonal peak load? ############\n")
cat("Decompose headroom into (a) slow structural component (12-mo moving average) and (b) seasonal deviation.\n")
ma12 <- stats::filter(m$firm_headroom_gw, rep(1/12,12), sides=2)
m$hr_slow <- as.numeric(ma12); m$hr_seas <- m$firm_headroom_gw - m$hr_slow
m$hr_slow_l3 <- lagit(m$hr_slow,3); m$hr_seas_l3 <- lagit(m$hr_seas,3)
H <- rbind(
 rep1(lm(y_gas ~ hr_slow_l3 + hr_seas_l3 + t, m),"hr_slow_l3",4,"gas MW ~ structural headroom (slow)"),
 rep1(lm(y_gas ~ hr_slow_l3 + hr_seas_l3 + t, m),"hr_seas_l3",4,"gas MW ~ seasonal headroom deviation"),
 rep1(lm(sh_gas ~ hr_slow_l3 + hr_seas_l3 + t, m),"hr_slow_l3",4,"gas share ~ structural headroom"),
 rep1(lm(sh_gas ~ hr_slow_l3 + hr_seas_l3 + t, m),"hr_seas_l3",4,"gas share ~ seasonal headroom"))
H$stars <- ifelse(H$p_hac<.05,"**",ifelse(H$p_hac<.10,"*",""))
print(H,row.names=FALSE,digits=3)
cat("\nvariance decomposition of monthly firm headroom: sd(total)=",round(sd(m$firm_headroom_gw),2),
    " sd(slow 12mo MA)=",round(sd(m$hr_slow,na.rm=TRUE),2)," sd(seasonal dev)=",round(sd(m$hr_seas,na.rm=TRUE),2),"\n")

cat("\n############ (6) WHAT ACTUALLY EXPLAINS GAS QUEUE MW? trend vs macro ############\n")
mA <- m[!is.na(m$hr_l3),]
f1 <- lm(y_gas ~ t, mA); f2 <- lm(y_gas ~ t + s1+c1+s2+c2, mA)
f3 <- lm(y_gas ~ t + s1+c1+s2+c2 + hr_l3 + lpr_l3 + hh_l3, mA)
cat("monthly: trend only adjR2",round(summary(f1)$adj.r.squared,3),
    "| +seasonality",round(summary(f2)$adj.r.squared,3),
    "| +3 macro lags",round(summary(f3)$adj.r.squared,3),"\n")
cat("F-test macro block adds nothing? p =",round(anova(f2,f3)$`Pr(>F)`[2],4),"\n")
g1 <- lm(y_gas ~ t, q); g2 <- lm(y_gas ~ t + qf, q); g3 <- lm(y_gas ~ t + qf + hr_l1 + lpr_l1 + hh_l1, q[!is.na(q$hr_l1),])
g2b <- lm(y_gas ~ t + qf, q[!is.na(q$hr_l1),])
cat("quarterly: trend only adjR2",round(summary(g1)$adj.r.squared,3),
    "| +seasonality",round(summary(g2)$adj.r.squared,3),
    "| +3 macro lags",round(summary(g3)$adj.r.squared,3),"\n")
cat("F-test macro block p =",round(anova(g2b,g3)$`Pr(>F)`[2],4),"\n")
b1 <- lm(sh_battery ~ t + s1+c1+s2+c2, mA); b2 <- lm(sh_battery ~ t + s1+c1+s2+c2 + lpr_l3, mA)
cat("monthly battery share: trend+seas adjR2",round(summary(b1)$adj.r.squared,3),
    "| +lagged log price",round(summary(b2)$adj.r.squared,3),
    "| F-test p =",round(anova(b1,b2)$`Pr(>F)`[2],5),"\n")
