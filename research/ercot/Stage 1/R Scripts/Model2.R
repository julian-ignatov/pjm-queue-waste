# Create month-to-month changes in price, demand, capacity, and gas price

stage1_diff <- stage1_data

stage1_diff$d_price <- c(NA, diff(stage1_diff$avg_dam_price))
stage1_diff$d_load <- c(NA, diff(stage1_diff$avg_load_mw))
stage1_diff$d_gas_mw <- c(NA, diff(stage1_diff$gas_mw))
stage1_diff$d_wind_mw <- c(NA, diff(stage1_diff$wind_mw))
stage1_diff$d_solar_mw <- c(NA, diff(stage1_diff$solar_mw))
stage1_diff$d_storage_mw <- c(NA, diff(stage1_diff$storage_mw))
stage1_diff$d_coal_mw <- c(NA, diff(stage1_diff$coal_mw))
stage1_diff$d_henry_hub <- c(NA, diff(stage1_diff$henry_hub_price))

# Remove the first row because differences create one NA
stage1_diff <- na.omit(stage1_diff)

# Exclude extreme scarcity months for the normal-conditions model
stage1_diff_normal <- stage1_diff[
  stage1_diff$avg_dam_price <= 200,
]

# Estimate how changes in fundamentals relate to changes in DAM price
model4_diff <- lm(
  d_price ~
    d_load +
    d_gas_mw +
    d_wind_mw +
    d_solar_mw +
    d_storage_mw +
    d_coal_mw +
    d_henry_hub,
  data = stage1_diff_normal
)

# View regression results
summary(model4_diff)

# Check multicollinearity again
vif(model4_diff)


# Start again from the original Stage 1 monthly dataset
stage1_diff2 <- stage1_data

# Flag extreme-price months
stage1_diff2$extreme_month <- stage1_diff2$avg_dam_price > 200

# Flag whether the PREVIOUS month was also an extreme-price month
# This matters because a normal month immediately after an extreme month
# will have an extreme month-to-month price change
stage1_diff2$previous_extreme <- c(
  FALSE,
  head(stage1_diff2$extreme_month, -1)
)

# Create month-to-month changes
stage1_diff2$d_price <- c(
  NA,
  diff(stage1_diff2$avg_dam_price)
)

stage1_diff2$d_load <- c(
  NA,
  diff(stage1_diff2$avg_load_mw)
)

stage1_diff2$d_gas_mw <- c(
  NA,
  diff(stage1_diff2$gas_mw)
)

stage1_diff2$d_wind_mw <- c(
  NA,
  diff(stage1_diff2$wind_mw)
)

stage1_diff2$d_solar_mw <- c(
  NA,
  diff(stage1_diff2$solar_mw)
)

stage1_diff2$d_storage_mw <- c(
  NA,
  diff(stage1_diff2$storage_mw)
)

stage1_diff2$d_coal_mw <- c(
  NA,
  diff(stage1_diff2$coal_mw)
)

stage1_diff2$d_henry_hub <- c(
  NA,
  diff(stage1_diff2$henry_hub_price)
)


# Keep only observations where BOTH:
# 1. the current month is a normal-price month
# 2. the previous month was also a normal-price month
#
# This prevents an extreme month from contaminating the following month's change

stage1_diff_normal2 <- stage1_diff2[
  !stage1_diff2$extreme_month &
    !stage1_diff2$previous_extreme &
    !is.na(stage1_diff2$d_price),
]


# Run the corrected first-difference model

model4_diff_corrected <- lm(
  d_price ~
    d_load +
    d_gas_mw +
    d_wind_mw +
    d_solar_mw +
    d_storage_mw +
    d_coal_mw +
    d_henry_hub,
  data = stage1_diff_normal2
)


# View the corrected regression results

summary(model4_diff_corrected)


# Check multicollinearity again

vif(model4_diff_corrected)


# Identify the five largest remaining residuals
# so we can see whether another unusual market event dominates the model

stage1_diff_normal2$model4_residual <- residuals(
  model4_diff_corrected
)

stage1_diff_normal2[
  order(
    abs(stage1_diff_normal2$model4_residual),
    decreasing = TRUE
  )[1:5],
  c(
    "month",
    "avg_dam_price",
    "d_price",
    "d_load",
    "d_henry_hub",
    "model4_residual"
  )
]


# Show the corrected first-difference regression results

summary(model4_diff_corrected)