stage1_data <- merge(
  monthly_demand,
  monthly_capacity,
  by = "month"
)

head(stage1_data)

write.csv(
  stage1_data,
  "stage1_supply_demand.csv",
  row.names = FALSE
)

