# Stage 2.5 -- 05_event.R : is the price/mix result an Uri-episode effect? + figures
suppressWarnings(suppressMessages({library(sandwich); library(lmtest)}))
options(width=170, scipen=6)
D <- readRDS(here::here("research/ercot/Stage 2.5/analysis/output/data_shares.rds")); m <- D$m; q <- D$q
HAC <- function(fit,L) tryCatch(NeweyWest(fit,lag=L,prewhite=FALSE,adjust=TRUE),error=function(e) vcov(fit))
rep1 <- function(fit,x,L=4,lab=""){
  ct <- coeftest(fit,vcov.=HAC(fit,L)); i <- match(x,rownames(ct)); if(is.na(i)) i<-2
  data.frame(spec=lab,term=x,coef=ct[i,1],se_hac=ct[i,2],p_hac=ct[i,4],
             p_ols=summary(fit)$coefficients[i,4],adjR2=summary(fit)$adj.r.squared,n=nobs(fit))
}
FIG <- here::here("research/ercot/Stage 2.5/analysis/output/figures")

cat("############ (A) 2021 EPISODE HORSE RACE (monthly) ############\n")
# post-Uri dummy: months Mar-2021 .. Feb-2022 (12 months following the Feb-2021 price spike)
idx <- which(m$month=="2021-02")
m$D_uri <- 0; m$D_uri[(idx+1):(idx+12)] <- 1
R <- rbind(
 rep1(lm(sh_battery ~ lpr_l3 + t + s1+c1+s2+c2, m),"lpr_l3",4,"battery share: price only"),
 rep1(lm(sh_battery ~ D_uri + t + s1+c1+s2+c2, m),"D_uri",4,"battery share: Uri dummy only"),
 rep1(lm(sh_battery ~ lpr_l3 + D_uri + t + s1+c1+s2+c2, m),"lpr_l3",4,"battery share: both -> price coef"),
 rep1(lm(sh_battery ~ lpr_l3 + D_uri + t + s1+c1+s2+c2, m),"D_uri",4,"battery share: both -> Uri coef"),
 rep1(lm(sh_solar ~ lpr_l3 + t + s1+c1+s2+c2, m),"lpr_l3",4,"solar share: price only"),
 rep1(lm(sh_solar ~ D_uri + t + s1+c1+s2+c2, m),"D_uri",4,"solar share: Uri dummy only"),
 rep1(lm(sh_solar ~ lpr_l3 + D_uri + t + s1+c1+s2+c2, m),"lpr_l3",4,"solar share: both -> price coef"),
 rep1(lm(sh_solar ~ lpr_l3 + D_uri + t + s1+c1+s2+c2, m),"D_uri",4,"solar share: both -> Uri coef"))
R$stars <- ifelse(R$p_hac<.05,"**",ifelse(R$p_hac<.10,"*",""))
print(R,row.names=FALSE,digits=3)

cat("\n############ (B) price variation WITHOUT the Uri spike: does the mix still move? ############\n")
m2 <- m[!(m$month %in% c("2021-02")),]
m2$lpr_l3b <- c(rep(NA,3), head(m2$lprice,-3))
cat("sd(log price) full =",round(sd(m$lprice),3)," excl Feb-2021 =",round(sd(m2$lprice),3),"\n")
R2 <- rbind(
 rep1(lm(sh_battery ~ lpr_l3b + t + s1+c1+s2+c2, m2),"lpr_l3b",4,"battery share excl Feb-2021 obs"),
 rep1(lm(sh_solar ~ lpr_l3b + t + s1+c1+s2+c2, m2),"lpr_l3b",4,"solar share excl Feb-2021 obs"))
print(R2,row.names=FALSE,digits=3)

cat("\n############ (C) annual picture: prices vs mix ############\n")
m$yr <- substr(m$month,1,4)
a <- aggregate(cbind(avg_dam_price, henry_hub_price, firm_headroom_gw, sh_gas, sh_solar, sh_battery, sh_wind,
                     new_major_queue_mw, new_gas_mw, new_battery_mw) ~ yr, m, mean)
a[,-1] <- round(a[,-1],3); print(a)

cat("\n############ (D) GAS SHARE STRUCTURAL BREAK (2024-25 surge) ############\n")
m$D_2024 <- as.integer(m$yr >= "2024")
G <- rbind(
 rep1(lm(sh_gas ~ t + s1+c1+s2+c2, m),"t",4,"gas share ~ trend"),
 rep1(lm(sh_gas ~ D_2024 + t + s1+c1+s2+c2, m),"D_2024",4,"gas share ~ 2024+ dummy"),
 rep1(lm(sh_gas ~ D_2024 + lpr_l3 + hh_l3 + hr_l3 + t + s1+c1+s2+c2, m),"D_2024",4,"gas share ~ 2024+ dummy w/ macro"),
 rep1(lm(sh_gas ~ D_2024 + lpr_l3 + hh_l3 + hr_l3 + t + s1+c1+s2+c2, m),"lpr_l3",4," ... price coef"),
 rep1(lm(sh_gas ~ D_2024 + lpr_l3 + hh_l3 + hr_l3 + t + s1+c1+s2+c2, m),"hh_l3",4," ... henry hub coef"),
 rep1(lm(sh_gas ~ D_2024 + lpr_l3 + hh_l3 + hr_l3 + t + s1+c1+s2+c2, m),"hr_l3",4," ... headroom coef"))
G$stars <- ifelse(G$p_hac<.05,"**",ifelse(G$p_hac<.10,"*",""))
print(G,row.names=FALSE,digits=3)

########################### FIGURES ###########################
png(file.path(FIG,"f1_headroom_seasonal.png"), width=1500, height=620, res=140)
par(mfrow=c(1,2), mar=c(4,4,3,1))
plot(m$t, m$firm_headroom_gw, type="l", lwd=2, col="#1f4e79", xaxt="n",
     xlab="", ylab="firm headroom (GW)", main="Firm headroom is a seasonal peak-load index")
ax <- which(m$mo==1); axis(1, at=m$t[ax], labels=substr(m$month[ax],1,4), cex.axis=.8)
lines(m$t, as.numeric(stats::filter(m$firm_headroom_gw, rep(1/12,12), sides=2)), col="#c00000", lwd=2, lty=2)
legend("topright", c("monthly headroom","12-mo moving average"), col=c("#1f4e79","#c00000"), lty=c(1,2), lwd=2, bty="n", cex=.8)
boxplot(firm_headroom_gw ~ mo, m, col="#9dc3e6", border="#1f4e79", xlab="calendar month",
        ylab="firm headroom (GW)", main="67% of its variance is month-of-year")
dev.off()

png(file.path(FIG,"f2_mix_vs_price.png"), width=1500, height=650, res=140)
par(mar=c(4,4,3,4))
plot(m$t, m$sh_battery, type="l", lwd=2, col="#c00000", ylim=c(0,0.9), xaxt="n",
     xlab="", ylab="share of new major queue MW", main="Queue technology mix vs ERCOT day-ahead price")
lines(m$t, m$sh_solar, lwd=2, col="#e8a33d"); lines(m$t, m$sh_gas, lwd=2, col="#4472c4")
ax <- which(m$mo==1); axis(1, at=m$t[ax], labels=substr(m$month[ax],1,4), cex.axis=.8)
par(new=TRUE)
plot(m$t, log(m$avg_dam_price), type="l", col="grey45", lty=3, lwd=1.6, axes=FALSE, xlab="", ylab="")
axis(4, col="grey45", col.axis="grey35"); mtext("log avg DAM price", side=4, line=2.4, col="grey35", cex=.9)
abline(v=m$t[which(m$month=="2021-02")], col="grey60", lty=2)
text(m$t[which(m$month=="2021-02")], max(log(m$avg_dam_price))*0.98, " Uri", pos=4, cex=.8, col="grey35")
legend("topleft", c("battery share","solar share","gas share","log DAM price (right)"),
       col=c("#c00000","#e8a33d","#4472c4","grey45"), lty=c(1,1,1,3), lwd=2, bty="n", cex=.75, ncol=2)
dev.off()

png(file.path(FIG,"f3_gas_trend.png"), width=1500, height=620, res=140)
par(mfrow=c(1,2), mar=c(4,4,3,1))
plot(q$t, q$new_gas_mw/1000, type="h", lwd=8, col="#4472c4", xaxt="n",
     xlab="", ylab="new gas queue capacity (GW)", main="Gas queue entries: a level shift, not a cycle")
axis(1, at=q$t[q$qn==1], labels=substr(q$quarter[q$qn==1],1,4), cex.axis=.8)
plot(q$headroom_lag1, q$y_gas, pch=19, col="#4472c4", xlab="firm headroom, prior quarter (GW)",
     ylab="log(1 + gas queue MW)", main="Headroom vs gas queue: coloured by year")
yr <- as.integer(substr(q$quarter,1,4)); pal <- colorRampPalette(c("#9dc3e6","#1f4e79"))(7)
points(q$headroom_lag1, q$y_gas, pch=19, col=pal[yr-2018])
ok <- !is.na(q$headroom_lag1); abline(lm(y_gas~headroom_lag1, q[ok,]), col="#c00000", lwd=2, lty=2)
legend("bottomleft", legend=2019:2025, pch=19, col=pal, bty="n", cex=.7, ncol=2)
dev.off()

png(file.path(FIG,"f4_lag_profile.png"), width=1400, height=620, res=140)
lagit <- function(x,k) if(k>=0) c(rep(NA,k),head(x,length(x)-k)) else c(tail(x,length(x)+k),rep(NA,-k))
ks <- c(-6,-4,-3,-2,-1,0,1,2,3,4,6,9,12); co <- se <- numeric(length(ks))
for(j in seq_along(ks)){ m$xx <- lagit(m$lprice,ks[j])
  f <- lm(sh_battery ~ xx + t + s1+c1+s2+c2, m); ct <- coeftest(f, vcov.=HAC(f,4))
  co[j] <- ct["xx",1]; se[j] <- ct["xx",2] }
par(mar=c(4.5,4.5,3,1))
plot(ks, co, type="b", pch=19, col="#c00000", ylim=range(c(co-2*se,co+2*se)),
     xlab="lag of log DAM price (months; negative = LEAD)", ylab="coefficient on battery share",
     main="Lead/lag profile: leads are as strong as lags")
arrows(ks, co-2*se, ks, co+2*se, angle=90, code=3, length=.04, col="#c00000")
abline(h=0, col="grey50"); abline(v=0, col="grey70", lty=2)
dev.off()
cat("\nfigures written to", FIG, "\n")
