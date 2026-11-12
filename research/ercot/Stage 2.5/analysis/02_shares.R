# Stage 2.5 -- 02_shares.R : Q2 technology MIX
suppressWarnings(suppressMessages({library(sandwich); library(lmtest)}))
options(width=170, scipen=6)
D <- readRDS(here::here("research/ercot/Stage 2.5/analysis/output/data.rds")); m <- D$m; q <- D$q

mk <- function(d){
  for(v in c("gas","solar","battery","wind")){
    s <- d[[paste0("new_",v,"_mw")]]/d$new_major_queue_mw
    d[[paste0("sh_",v)]] <- s
    sc <- pmin(pmax(s, 0.001), 0.999)
    d[[paste0("lg_",v)]] <- log(sc/(1-sc))
  }
  d
}
m <- mk(m); q <- mk(q)

cat("############ Q2: SHARE DESCRIPTIVES ############\n")
cat("\nQuarterly shares (of new_major_queue_mw):\n")
print(summary(q[,c("sh_gas","sh_solar","sh_battery","sh_wind")]), digits=3)
cat("\nAnnual mean quarterly shares:\n")
yr <- substr(q$quarter,1,4)
a<-aggregate(q[,c("sh_gas","sh_solar","sh_battery","sh_wind")], list(year=yr), mean); a[,-1]<-round(a[,-1],3); print(a)
cat("\nShare by quarter-of-year (seasonality):\n")
b<-aggregate(q[,c("sh_gas","sh_solar","sh_battery","sh_wind")], list(qtr=q$qn), mean); b[,-1]<-round(b[,-1],3); print(b)

fitrow <- function(dat,y,x,extra="",lab="",freq=""){
  f <- as.formula(paste0(y," ~ ",x,extra)); fit <- lm(f,data=dat)
  L <- if(freq=="M") 4 else 2
  V <- tryCatch(NeweyWest(fit,lag=L,prewhite=FALSE,adjust=TRUE),error=function(e) vcov(fit))
  ct <- coeftest(fit,vcov.=V); i <- match(x,rownames(ct)); if(is.na(i)) i <- 2
  data.frame(freq=freq,dep=y,xvar=x,spec=lab,coef=unname(ct[i,1]),se=unname(ct[i,2]),
    p_hac=unname(ct[i,4]),p_ols=unname(summary(fit)$coefficients[i,4]),
    adjR2=summary(fit)$adj.r.squared,n=nobs(fit),stringsAsFactors=FALSE)
}

cat("\n############ Q2: SHARE REGRESSIONS (dep = raw share, HAC SEs) ############\n")
res <- list()
for(y in paste0("sh_",c("gas","solar","battery","wind"))){
  for(x in c("hr_l1","lpr_l1","hh_l1","pk_l1")){
    res[[length(res)+1]] <- fitrow(q,y,x,"","S1 bivariate","Q")
    res[[length(res)+1]] <- fitrow(q,y,x," + t","S2 +trend","Q")
    res[[length(res)+1]] <- fitrow(q,y,x," + t + qf","S3 +trend+seas","Q")
  }
  for(x in c("hr_l3","lpr_l3","hh_l3","pk_l3")){
    res[[length(res)+1]] <- fitrow(m,y,x,"","S1 bivariate","M")
    res[[length(res)+1]] <- fitrow(m,y,x," + t","S2 +trend","M")
    res[[length(res)+1]] <- fitrow(m,y,x," + t + s1 + c1 + s2 + c2","S3 +trend+seas","M")
  }
}
R <- do.call(rbind,res)
R$stars <- ifelse(R$p_hac<.01,"***",ifelse(R$p_hac<.05,"**",ifelse(R$p_hac<.10,"*","")))
print(R[R$freq=="Q",c("dep","xvar","spec","coef","se","p_hac","p_ols","adjR2","n","stars")],row.names=FALSE,digits=3)
cat("\n--- MONTHLY ---\n")
print(R[R$freq=="M",c("dep","xvar","spec","coef","se","p_hac","p_ols","adjR2","n","stars")],row.names=FALSE,digits=3)
write.csv(R,here::here("research/ercot/Stage 2.5/analysis/output/tables/q2_shares.csv"),row.names=FALSE)

cat("\n############ Q2: BH ADJUSTMENT on fully-controlled share spec ############\n")
S3 <- R[R$spec=="S3 +trend+seas",]; S3$p_BH <- p.adjust(S3$p_hac,"BH"); S3 <- S3[order(S3$p_hac),]
print(head(S3[,c("freq","dep","xvar","coef","p_hac","p_BH","adjR2","n")],12),row.names=FALSE,digits=3)
cat("tests:",nrow(S3),"| p_hac<.05:",sum(S3$p_hac<.05),"| p_BH<.10:",sum(S3$p_BH<.10),"\n")

cat("\n############ Q2: LOGIT-SHARE ROBUSTNESS (same S3 spec) ############\n")
res2 <- list()
for(y in paste0("lg_",c("gas","solar","battery","wind"))){
  for(x in c("hr_l1","lpr_l1","hh_l1","pk_l1")) res2[[length(res2)+1]] <- fitrow(q,y,x," + t + qf","S3 logit","Q")
  for(x in c("hr_l3","lpr_l3","hh_l3","pk_l3")) res2[[length(res2)+1]] <- fitrow(m,y,x," + t + s1 + c1 + s2 + c2","S3 logit","M")
}
R2 <- do.call(rbind,res2); R2$stars <- ifelse(R2$p_hac<.05,"**",ifelse(R2$p_hac<.10,"*",""))
print(R2[,c("freq","dep","xvar","coef","se","p_hac","adjR2","n","stars")],row.names=FALSE,digits=3)

cat("\n############ Q2: FIRST-DIFFERENCED SHARES (quarterly) ############\n")
dl <- function(x) c(NA,diff(x))
res3 <- list()
for(v in c("gas","solar","battery","wind")) for(x in c("hr_l1","lpr_l1","hh_l1","pk_l1")){
  dd <- data.frame(dy=dl(q[[paste0("sh_",v)]]), dx=dl(q[[x]]), qf=q$qf)
  res3[[length(res3)+1]] <- fitrow(dd,"dy","dx"," + qf",paste0("FD ",v,"~",x),"Q")
}
R3 <- do.call(rbind,res3); R3$stars <- ifelse(R3$p_hac<.05,"**",ifelse(R3$p_hac<.10,"*",""))
print(R3[,c("spec","coef","se","p_hac","adjR2","n","stars")],row.names=FALSE,digits=3)

cat("\n############ Q2: MONTHLY FD SHARES ############\n")
res4 <- list()
for(v in c("gas","solar","battery","wind")) for(x in c("hr_l3","lpr_l3","hh_l3","pk_l3")){
  dd <- data.frame(dy=dl(m[[paste0("sh_",v)]]), dx=dl(m[[x]]), s1=m$s1,c1=m$c1,s2=m$s2,c2=m$c2)
  res4[[length(res4)+1]] <- fitrow(dd,"dy","dx"," + s1 + c1 + s2 + c2",paste0("FD ",v,"~",x),"M")
}
R4 <- do.call(rbind,res4); R4$stars <- ifelse(R4$p_hac<.05,"**",ifelse(R4$p_hac<.10,"*",""))
print(R4[,c("spec","coef","se","p_hac","adjR2","n","stars")],row.names=FALSE,digits=3)
saveRDS(list(m=m,q=q),here::here("research/ercot/Stage 2.5/analysis/output/data_shares.rds"))
