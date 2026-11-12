# Stage 2.5 -- 03_robust.R : Q3 nonlinearity, Q4 frequency, robustness of lead candidate
suppressWarnings(suppressMessages({library(sandwich); library(lmtest); library(tseries)}))
options(width=170, scipen=6)
D <- readRDS(here::here("research/ercot/Stage 2.5/analysis/output/data_shares.rds")); m <- D$m; q <- D$q
HAC <- function(fit,L) tryCatch(NeweyWest(fit,lag=L,prewhite=FALSE,adjust=TRUE),error=function(e) vcov(fit))
rep1 <- function(fit,x,L=4,lab=""){
  ct <- coeftest(fit,vcov.=HAC(fit,L)); i <- match(x,rownames(ct)); if(is.na(i)) i<-2
  data.frame(spec=lab,coef=ct[i,1],se_hac=ct[i,2],p_hac=ct[i,4],
             p_ols=summary(fit)$coefficients[i,4],adjR2=summary(fit)$adj.r.squared,n=nobs(fit))
}

cat("############ STATIONARITY (ADF, informal; short samples) ############\n")
for(v in c("firm_headroom_gw","lprice","henry_hub_price","y_gas","y_solar","y_battery","sh_battery","sh_solar")){
  a <- suppressWarnings(adf.test(m[[v]]))
  cat(sprintf("monthly %-18s ADF p=%.3f\n", v, a$p.value))
}

cat("\n############ Q3: THRESHOLD / BUCKET ANALYSIS ############\n")
cat("\n-- Quarterly outcome means by tercile of lagged log price (lpr_l1) --\n")
qq <- q[!is.na(q$lpr_l1),]
qq$bkt <- cut(qq$lpr_l1, quantile(qq$lpr_l1,c(0,1/3,2/3,1)), include.lowest=TRUE, labels=c("low","mid","high"))
agg <- aggregate(cbind(new_gas_mw,new_solar_mw,new_battery_mw,new_wind_mw,new_major_queue_mw,sh_gas,sh_solar,sh_battery,sh_wind)~bkt, qq, mean)
agg[,-1] <- round(agg[,-1],3); print(agg)
cat("n per bucket:", table(qq$bkt), "\n")
cat("mean DAM price by bucket:", round(tapply(exp(qq$lpr_l1),qq$bkt,mean),1), "\n")

cat("\n-- Quarterly outcome means by tercile of lagged headroom (hr_l1) --\n")
qq$bkt2 <- cut(qq$hr_l1, quantile(qq$hr_l1,c(0,1/3,2/3,1)), include.lowest=TRUE, labels=c("tight","mid","loose"))
agg2 <- aggregate(cbind(new_gas_mw,new_battery_mw,new_major_queue_mw,sh_gas,sh_battery)~bkt2, qq, mean)
agg2[,-1] <- round(agg2[,-1],3); print(agg2)
cat("mean headroom GW by bucket:", round(tapply(qq$hr_l1,qq$bkt2,mean),1), "\n")

cat("\n-- Indicator specs (quarterly, with trend+seas) --\n")
qq$D_hiP <- as.integer(qq$lpr_l1 > quantile(qq$lpr_l1,0.75))
qq$D_loHR<- as.integer(qq$hr_l1  < quantile(qq$hr_l1,0.25))
out <- rbind(
  rep1(lm(y_gas ~ D_loHR + t + qf, qq),"D_loHR",2,"gas MW ~ low-headroom dummy"),
  rep1(lm(y_gas ~ D_hiP + t + qf, qq),"D_hiP",2,"gas MW ~ high-price dummy"),
  rep1(lm(sh_gas ~ D_loHR + t + qf, qq),"D_loHR",2,"gas share ~ low-headroom dummy"),
  rep1(lm(sh_battery ~ D_hiP + t + qf, qq),"D_hiP",2,"battery share ~ high-price dummy"),
  rep1(lm(sh_solar ~ D_hiP + t + qf, qq),"D_hiP",2,"solar share ~ high-price dummy"),
  rep1(lm(y_total ~ D_hiP + t + qf, qq),"D_hiP",2,"total MW ~ high-price dummy"))
print(out,row.names=FALSE,digits=3)

cat("\n-- Piecewise / nonlinearity test on the battery-share result (monthly) --\n")
mm <- m[!is.na(m$lpr_l3),]
f_lin <- lm(sh_battery ~ lpr_l3 + t + s1+c1+s2+c2, mm)
mm$hi <- pmax(mm$lpr_l3 - quantile(mm$lpr_l3,0.75),0)
f_spl <- lm(sh_battery ~ lpr_l3 + hi + t + s1+c1+s2+c2, mm)
f_sq  <- lm(sh_battery ~ lpr_l3 + I(lpr_l3^2) + t + s1+c1+s2+c2, mm)
cat("linear adjR2",round(summary(f_lin)$adj.r.squared,3),
    "| +knee adjR2",round(summary(f_spl)$adj.r.squared,3),"knee p=",round(summary(f_spl)$coefficients["hi",4],3),
    "| +quadratic adjR2",round(summary(f_sq)$adj.r.squared,3),"sq p=",round(summary(f_sq)$coefficients[3,4],3),"\n")

cat("\n############ CANDIDATE ROBUSTNESS: battery / solar share ~ lagged log DAM price ############\n")
cat("\n-- (a) LAG PROFILE incl. leads (monthly, trend+seas, HAC L=4) --\n")
lagit <- function(x,k) if(k>=0) c(rep(NA,k),head(x,length(x)-k)) else c(tail(x,length(x)+k),rep(NA,-k))
prof <- list()
for(k in c(-6,-3,0,1,2,3,4,6,9,12)){
  m$xx <- lagit(m$lprice,k)
  for(dep in c("sh_battery","sh_solar")){
    f <- lm(as.formula(paste(dep,"~ xx + t + s1+c1+s2+c2")), m)
    prof[[length(prof)+1]] <- rep1(f,"xx",4,paste0(dep," lag ",k))
  }
}
P <- do.call(rbind,prof); P$stars <- ifelse(P$p_hac<.05,"**",ifelse(P$p_hac<.10,"*",""))
print(P[order(P$spec),],row.names=FALSE,digits=3)

cat("\n-- (b) OUTLIER / SUBSAMPLE SENSITIVITY (monthly battery share ~ lpr_l3 + t + seas) --\n")
base <- lm(sh_battery ~ lpr_l3 + t + s1+c1+s2+c2, m)
sub <- list(rep1(base,"lpr_l3",4,"full sample"))
r <- resid(base); topr <- as.integer(names(sort(abs(r),decreasing=TRUE)[1:5]))
drops <- list("drop Feb-2021"=which(m$month=="2021-02"),
              "drop 2021 (all)"=which(substr(m$month,1,4)=="2021"),
              "drop Feb-2021 + 3mo lag window"=which(m$month %in% c("2021-02","2021-03","2021-04","2021-05")),
              "drop 2025"=which(substr(m$month,1,4)=="2025"),
              "drop top-5 abs resid"=topr)
for(nm in names(drops)){ d <- m[-drops[[nm]],]; sub[[length(sub)+1]] <- rep1(lm(sh_battery ~ lpr_l3 + t + s1+c1+s2+c2, d),"lpr_l3",4,nm) }
m$lprw <- pmin(m$lprice, quantile(m$lprice,0.95)); m$lprw_l3 <- lagit(m$lprw,3)
sub[[length(sub)+1]] <- rep1(lm(sh_battery ~ lprw_l3 + t + s1+c1+s2+c2, m),"lprw_l3",4,"winsorized log price (95th)")
m$pr_l3n <- m$pr_l3
sub[[length(sub)+1]] <- rep1(lm(sh_battery ~ pr_l3n + t + s1+c1+s2+c2, m),"pr_l3n",4,"level price (not log)")
sub[[length(sub)+1]] <- rep1(lm(sh_battery ~ lpr_l3 + t + factor(mo), m),"lpr_l3",4,"full month dummies")
sub[[length(sub)+1]] <- rep1(lm(sh_battery ~ lpr_l3 + t + I(t^2) + s1+c1+s2+c2, m),"lpr_l3",4,"quadratic trend")
m$yrf <- factor(substr(m$month,1,4))
sub[[length(sub)+1]] <- rep1(lm(sh_battery ~ lpr_l3 + yrf + s1+c1+s2+c2, m),"lpr_l3",4,"year fixed effects")
sub[[length(sub)+1]] <- rep1(lm(sh_battery ~ lpr_l3 + t + s1+c1+s2+c2, m[1:42,]),"lpr_l3",4,"first half 2019-22")
sub[[length(sub)+1]] <- rep1(lm(sh_battery ~ lpr_l3 + t + s1+c1+s2+c2, m[43:84,]),"lpr_l3",4,"second half 2022-25")
SB <- do.call(rbind,sub); SB$stars <- ifelse(SB$p_hac<.05,"**",ifelse(SB$p_hac<.10,"*",""))
print(SB,row.names=FALSE,digits=3)

cat("\n-- (c) same battery of checks for SOLAR share --\n")
sub2 <- list(rep1(lm(sh_solar ~ lpr_l3 + t + s1+c1+s2+c2, m),"lpr_l3",4,"full sample"))
for(nm in names(drops)){ d <- m[-drops[[nm]],]; sub2[[length(sub2)+1]] <- rep1(lm(sh_solar ~ lpr_l3 + t + s1+c1+s2+c2, d),"lpr_l3",4,nm) }
sub2[[length(sub2)+1]] <- rep1(lm(sh_solar ~ lprw_l3 + t + s1+c1+s2+c2, m),"lprw_l3",4,"winsorized log price")
sub2[[length(sub2)+1]] <- rep1(lm(sh_solar ~ lpr_l3 + yrf + s1+c1+s2+c2, m),"lpr_l3",4,"year fixed effects")
SS <- do.call(rbind,sub2); SS$stars <- ifelse(SS$p_hac<.05,"**",ifelse(SS$p_hac<.10,"*",""))
print(SS,row.names=FALSE,digits=3)

cat("\n############ Q4: MONTHLY VS QUARTERLY DIAGNOSTICS ############\n")
diag1 <- function(fit,lab){
  bg <- bgtest(fit,order=min(4,max(1,round(nobs(fit)/6))))
  sw <- shapiro.test(resid(fit)); ck <- max(cooks.distance(fit))
  data.frame(model=lab,n=nobs(fit),adjR2=summary(fit)$adj.r.squared,
             BG_p=bg$p.value, Shapiro_p=sw$p.value, maxCookD=ck, cook_thresh=4/nobs(fit))
}
dg <- rbind(
 diag1(lm(y_gas ~ hr_l3+t+s1+c1+s2+c2,m),"M: gas MW ~ headroom_l3"),
 diag1(lm(y_gas ~ hr_l1+t+qf,q),"Q: gas MW ~ headroom_l1"),
 diag1(lm(y_gas ~ lpr_l3+t+s1+c1+s2+c2,m),"M: gas MW ~ logprice_l3"),
 diag1(lm(y_gas ~ lpr_l1+t+qf,q),"Q: gas MW ~ logprice_l1"),
 diag1(lm(sh_battery ~ lpr_l3+t+s1+c1+s2+c2,m),"M: battery share ~ logprice_l3"),
 diag1(lm(sh_battery ~ lpr_l1+t+qf,q),"Q: battery share ~ logprice_l1"),
 diag1(lm(sh_solar ~ lpr_l3+t+s1+c1+s2+c2,m),"M: solar share ~ logprice_l3"),
 diag1(lm(sh_solar ~ lpr_l1+t+qf,q),"Q: solar share ~ logprice_l1"))
print(dg,row.names=FALSE,digits=3)

cat("\n-- coefficient stability: leave-one-out range of focal coef --\n")
loo <- function(dat,form,x){ cs <- sapply(1:nrow(dat), function(i){ f<-lm(form,dat[-i,]); coef(f)[[x]]})
  c(full=coef(lm(form,dat))[[x]], min=min(cs), max=max(cs), sd=sd(cs))}
z <- rbind(
 "M battery~lpr_l3"=loo(m[!is.na(m$lpr_l3),], sh_battery ~ lpr_l3+t+s1+c1+s2+c2,"lpr_l3"),
 "Q battery~lpr_l1"=loo(q[!is.na(q$lpr_l1),], sh_battery ~ lpr_l1+t+qf,"lpr_l1"),
 "M gas~lpr_l3"=loo(m[!is.na(m$lpr_l3),], y_gas ~ lpr_l3+t+s1+c1+s2+c2,"lpr_l3"),
 "Q gas~lpr_l1"=loo(q[!is.na(q$lpr_l1),], y_gas ~ lpr_l1+t+qf,"lpr_l1"),
 "Q gas~hr_l1 (no trend)"=loo(q[!is.na(q$hr_l1),], y_gas ~ hr_l1,"hr_l1"))
print(round(z,4))

cat("\n-- expanding-window 1-step-ahead pseudo-out-of-sample RMSE --\n")
cvr <- function(dat,dep,x,ctrl,start){
  e0<-c();e1<-c()
  for(i in start:nrow(dat)){ tr<-dat[1:(i-1),]; te<-dat[i,,drop=FALSE]
    f0<-lm(as.formula(paste(dep,"~",ctrl)),tr); f1<-lm(as.formula(paste(dep,"~",x,"+",ctrl)),tr)
    if(any(is.na(coef(f1)))) next
    e0<-c(e0, te[[dep]]-predict(f0,te)); e1<-c(e1, te[[dep]]-predict(f1,te)) }
  c(rmse_base=sqrt(mean(e0^2,na.rm=TRUE)), rmse_with=sqrt(mean(e1^2,na.rm=TRUE)), n_fc=length(e0))
}
mc <- m[!is.na(m$lpr_l3),]; qc <- q[!is.na(q$lpr_l1),]
cvtab <- rbind(
 "M battery share"=cvr(mc,"sh_battery","lpr_l3","t+s1+c1+s2+c2",41),
 "M solar share"  =cvr(mc,"sh_solar","lpr_l3","t+s1+c1+s2+c2",41),
 "M gas log MW"   =cvr(mc,"y_gas","lpr_l3","t+s1+c1+s2+c2",41),
 "Q battery share"=cvr(qc,"sh_battery","lpr_l1","t+qf",14),
 "Q gas log MW"   =cvr(qc,"y_gas","lpr_l1","t+qf",14))
cvtab <- cbind(round(cvtab,4), pct_improve=round(100*(cvtab[,1]-cvtab[,2])/cvtab[,1],1))
print(cvtab)
