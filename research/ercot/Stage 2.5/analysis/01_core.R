# Stage 2.5 -- 01_core.R : Q1 technology-specific response, monthly & quarterly
suppressWarnings(suppressMessages({library(dplyr); library(sandwich); library(lmtest)}))
options(width=170, scipen=6)
CSV <- here::here("research/ercot/Stage 1/CSV")
m <- read.csv(file.path(CSV,"ERCOT_stage1_queue_merged_monthly.csv"), stringsAsFactors=FALSE)
q <- read.csv(file.path(CSV,"ERCOT_stage1_queue_merged_quarterly.csv"), stringsAsFactors=FALSE)

## ---- build variables from scratch (do not trust pre-baked lags) ----
m <- m[order(m$month),]
m$t <- seq_len(nrow(m))
m$mo <- as.integer(substr(m$month,6,7))
m$s1 <- sin(2*pi*m$mo/12); m$c1 <- cos(2*pi*m$mo/12)
m$s2 <- sin(4*pi*m$mo/12); m$c2 <- cos(4*pi*m$mo/12)
for(v in c("gas","solar","battery","wind")) m[[paste0("y_",v)]] <- log1p(m[[paste0("new_",v,"_mw")]])
m$y_total <- log1p(m$new_major_queue_mw)
m$lprice <- log(m$avg_dam_price)
lagit <- function(x,k) c(rep(NA,k), head(x,-k))
for(k in c(3,6,12)){
  m[[paste0("hr_l",k)]]  <- lagit(m$firm_headroom_gw,k)
  m[[paste0("pr_l",k)]]  <- lagit(m$avg_dam_price,k)
  m[[paste0("lpr_l",k)]] <- lagit(m$lprice,k)
  m[[paste0("hh_l",k)]]  <- lagit(m$henry_hub_price,k)
  m[[paste0("pk_l",k)]]  <- lagit(m$peak_load_mw/1000,k)
}
q <- q[order(q$quarter),]
q$t <- seq_len(nrow(q))
q$qn <- as.integer(substr(q$quarter,7,7))
q$qf <- factor(q$qn)
for(v in c("gas","solar","battery","wind")) q[[paste0("y_",v)]] <- log1p(q[[paste0("new_",v,"_mw")]])
q$y_total <- log1p(q$new_major_queue_mw)
q$lprice <- log(q$avg_dam_price)
for(k in c(1,2,4)){
  q[[paste0("hr_l",k)]]  <- lagit(q$firm_headroom_gw,k)
  q[[paste0("pr_l",k)]]  <- lagit(q$avg_dam_price,k)
  q[[paste0("lpr_l",k)]] <- lagit(q$lprice,k)
  q[[paste0("hh_l",k)]]  <- lagit(q$henry_hub_price,k)
  q[[paste0("pk_l",k)]]  <- lagit(q$peak_load_mw/1000,k)
}
saveRDS(list(m=m,q=q), here::here("research/ercot/Stage 2.5/analysis/output/data.rds"))

## ---- helper: fit one spec, return HAC inference on the focal regressor ----
fitrow <- function(dat, y, x, extra="", lab="", freq=""){
  f <- as.formula(paste0(y," ~ ",x, extra))
  d <- model.frame(f, data=dat, na.action=na.omit)
  fit <- lm(f, data=dat)
  L <- if(freq=="M") 4 else 2
  V <- tryCatch(NeweyWest(fit, lag=L, prewhite=FALSE, adjust=TRUE), error=function(e) vcov(fit))
  ct <- coeftest(fit, vcov.=V)
  i <- match(x, rownames(ct)); if(is.na(i)) i <- 2
  data.frame(freq=freq, tech=y, xvar=x, spec=lab, coef=unname(ct[i,1]), se_hac=unname(ct[i,2]),
             t_hac=unname(ct[i,3]), p_hac=unname(ct[i,4]), p_ols=unname(summary(fit)$coefficients[i,4]),
             adjR2=summary(fit)$adj.r.squared, n=nobs(fit), stringsAsFactors=FALSE)
}

cat("\n############ Q1: SEASONALITY OF THE HEADROOM VARIABLE ############\n")
cat("firm_headroom_gw by calendar month (mean, monthly data):\n")
print(round(tapply(m$firm_headroom_gw, m$mo, mean),2))
cat("\ncor(firm_headroom_gw, peak_load_mw) =", round(cor(m$firm_headroom_gw,m$peak_load_mw),3), "\n")
cat("R2 of headroom on month-of-year dummies only:",
    round(summary(lm(firm_headroom_gw ~ factor(mo), data=m))$r.squared,3), "\n")
cat("R2 of headroom on trend only:", round(summary(lm(firm_headroom_gw ~ t, data=m))$r.squared,3), "\n")
cat("\nmean log gas queue by calendar month:\n"); print(round(tapply(m$y_gas, m$mo, mean),2))
cat("\nmean log gas queue by quarter-of-year (quarterly data):\n"); print(round(tapply(q$y_gas,q$qn,mean),2))
cat("mean gas queue MW by quarter-of-year:\n"); print(round(tapply(q$new_gas_mw,q$qn,mean),0))

cat("\n############ Q1: RAW CORRELATIONS ############\n")
cortab <- function(dat, ys, xs, lbl){
  out <- sapply(xs, function(x) sapply(ys, function(y){
    ok <- complete.cases(dat[[y]],dat[[x]]); cor(dat[[y]][ok],dat[[x]][ok])}))
  cat("\n--",lbl,"-- Pearson cor of log1p(queue MW) with lagged macro\n"); print(round(out,3))
  cat("(Spearman)\n")
  out2 <- sapply(xs, function(x) sapply(ys, function(y){
    ok <- complete.cases(dat[[y]],dat[[x]]); cor(dat[[y]][ok],dat[[x]][ok],method="spearman")}))
  print(round(out2,3)); invisible(out)
}
ys <- c("y_gas","y_solar","y_battery","y_wind","y_total")
cortab(m, ys, c("hr_l3","hr_l6","hr_l12","pr_l3","pr_l6","pr_l12","lpr_l3","hh_l3","hh_l6","hh_l12","pk_l3"), "MONTHLY")
cortab(q, ys, c("hr_l1","hr_l2","hr_l4","pr_l1","pr_l2","pr_l4","lpr_l1","hh_l1","hh_l2","hh_l4","pk_l1"), "QUARTERLY")

cat("\n############ Q1: SPEC LADDER (HAC SEs) ############\n")
res <- list()
# quarterly, lag1 focal
for(y in ys) for(x in c("hr_l1","lpr_l1","hh_l1","pk_l1")){
  res[[length(res)+1]] <- fitrow(q,y,x,"", "S1 bivariate","Q")
  res[[length(res)+1]] <- fitrow(q,y,x," + t","S2 +trend","Q")
  res[[length(res)+1]] <- fitrow(q,y,x," + t + qf","S3 +trend+seas","Q")
}
# monthly, lag3 focal
for(y in ys) for(x in c("hr_l3","lpr_l3","hh_l3","pk_l3")){
  res[[length(res)+1]] <- fitrow(m,y,x,"", "S1 bivariate","M")
  res[[length(res)+1]] <- fitrow(m,y,x," + t","S2 +trend","M")
  res[[length(res)+1]] <- fitrow(m,y,x," + t + s1 + c1 + s2 + c2","S3 +trend+seas","M")
}
R <- do.call(rbind,res)
R$stars <- ifelse(R$p_hac<.01,"***",ifelse(R$p_hac<.05,"**",ifelse(R$p_hac<.10,"*","")))
pr <- function(d) print(d[,c("tech","xvar","spec","coef","se_hac","p_hac","p_ols","adjR2","n","stars")], row.names=FALSE, digits=3)
cat("\n===== QUARTERLY =====\n"); pr(R[R$freq=="Q",])
cat("\n===== MONTHLY =====\n");  pr(R[R$freq=="M",])
write.csv(R, here::here("research/ercot/Stage 2.5/analysis/output/tables/q1_spec_ladder.csv"), row.names=FALSE)

cat("\n############ Q1: MULTIPLE-COMPARISON ADJUSTMENT on the fully-controlled spec (S3) ############\n")
S3 <- R[R$spec=="S3 +trend+seas",]
S3$p_BH <- p.adjust(S3$p_hac, method="BH")
S3 <- S3[order(S3$p_hac),]
print(S3[,c("freq","tech","xvar","coef","p_hac","p_BH","adjR2","n")], row.names=FALSE, digits=3)
cat("\ntests run in S3 grid:", nrow(S3), "| # p_hac<.05:", sum(S3$p_hac<.05), "| # p_BH<.10:", sum(S3$p_BH<.10), "\n")

cat("\n############ Q1: FIRST-DIFFERENCE CHECK (removes common trends) ############\n")
dres <- list()
dl <- function(x) c(NA, diff(x))
for(f in c("Q","M")){
  d <- if(f=="Q") q else m
  xs <- if(f=="Q") c("hr_l1","lpr_l1","hh_l1","pk_l1") else c("hr_l3","lpr_l3","hh_l3","pk_l3")
  for(y in ys) for(x in xs){
    dd <- data.frame(dy=dl(d[[y]]), dx=dl(d[[x]]))
    if(f=="M"){dd$s1<-m$s1;dd$c1<-m$c1;dd$s2<-m$s2;dd$c2<-m$c2; ex<-" + s1 + c1 + s2 + c2"} else {dd$qf<-q$qf; ex<-" + qf"}
    dres[[length(dres)+1]] <- fitrow(dd,"dy","dx",ex,paste0("FD ",x),f)
    dres[[length(dres)-0]]$tech <- y
  }
}
D <- do.call(rbind,dres)
D$stars <- ifelse(D$p_hac<.05,"**",ifelse(D$p_hac<.10,"*",""))
print(D[,c("freq","tech","spec","coef","se_hac","p_hac","adjR2","n","stars")], row.names=FALSE, digits=3)
write.csv(D, here::here("research/ercot/Stage 2.5/analysis/output/tables/q1_first_diff.csv"), row.names=FALSE)
