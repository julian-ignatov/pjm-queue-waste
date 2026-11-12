suppressPackageStartupMessages({library(dplyr);library(tidyr)}); options(width=200)
d <- read.csv("reports/exhibits/E07_regional_change.csv")
w <- d %>% select(region, period, technology, share) %>%
  pivot_wider(names_from=period, values_from=share, values_fill=0)
names(w) <- c("region","technology","p1","p2")
w <- w %>% mutate(chg=round(100*(p2-p1),1), p1=round(100*p1,1), p2=round(100*p2,1))
for (t in c("Solar","Gas","Battery","Hybrid","Wind")) {
  x <- w %>% filter(technology==t) %>% arrange(chg)
  cat("\n---",t,"--- fell:",sum(x$chg<0),"rose:",sum(x$chg>0),"\n"); print(as.data.frame(x))
}
