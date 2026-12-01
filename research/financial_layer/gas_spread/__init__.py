"""Natural gas Phase 1: regional gas prices and historical PJM combined-cycle spark spreads (research only).

Nothing here touches the pjm_beta_v1 engine, the Monte Carlo simulation or the website. Every price record and
plant-level output is written to git-ignored locations (data/raw/gas_prices/, research/financial_layer/outputs/gas/).

Spark spreads here describe *dispatch opportunity* at a zonal day-ahead price. They are not observed plant
operation, realized revenue or settled margin.
"""
