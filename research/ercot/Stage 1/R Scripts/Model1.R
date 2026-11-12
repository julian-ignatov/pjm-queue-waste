# Model 1:
# Estimate how ERCOT Day-Ahead prices relate to
# average load, total operating capacity, and Henry Hub gas prices

model1 <- lm(
  avg_dam_price ~ avg_load_mw + total_capacity_mw + henry_hub_price,
  data = stage1_data
)

# View the regression results
summary(model1)

# Save the residuals from Model 1
stage1_data$model1_residual <- residuals(model1)

# Find the observation with the largest absolute regression error
stage1_data[
  which.max(abs(stage1_data$model1_residual)),
  c(
    "month",
    "avg_dam_price",
    "avg_load_mw",
    "total_capacity_mw",
    "henry_hub_price",
    "model1_residual"
  )
]


# Calculate Cook's Distance
# This measures how strongly each observation influences the regression

model1_cooks <- cooks.distance(model1)

# Show the five most influential months
stage1_data[
  order(model1_cooks, decreasing = TRUE)[1:5],
  c(
    "month",
    "avg_dam_price",
    "avg_load_mw",
    "total_capacity_mw",
    "henry_hub_price"
  )
]




# Create a normal-conditions sample
# Here we define an extreme month as average DAM price above $200/MWh

stage1_normal <- stage1_data[
  stage1_data$avg_dam_price <= 200,
]

# Check which months were excluded
stage1_data[
  stage1_data$avg_dam_price > 200,
  c("month", "avg_dam_price")
]

# Re-run the same regression on normal conditions only
model1_normal <- lm(
  avg_dam_price ~ avg_load_mw + total_capacity_mw + henry_hub_price,
  data = stage1_normal
)

# View the normal-conditions regression
summary(model1_normal)