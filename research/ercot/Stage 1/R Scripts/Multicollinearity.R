# Re-run Model 2 without nuclear capacity
# Nuclear capacity barely changes over time, so R could not estimate
# a separate coefficient for it.

model2_normal_vif <- lm(
  avg_dam_price ~
    avg_load_mw +
    gas_mw +
    wind_mw +
    solar_mw +
    storage_mw +
    coal_mw +
    henry_hub_price,
  data = stage1_normal
)

# Check the regression
summary(model2_normal_vif)

# Check multicollinearity
vif(model2_normal_vif)