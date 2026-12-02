"""Natural gas Phase 3: annual operating cash flow for a typical new combined-cycle (CC) plant (research only).

  operating cash flow ($/kW-yr) = energy contribution margin + capacity revenue - fixed O&M

* Energy contribution margin: the frozen, validated M1+M3 dispatch spec (reference/dispatch_spec_v1.json) run on
  historical PJM zonal day-ahead LMPs and delivered gas prices: revenue - fuel - variable O&M.
* Capacity revenue: PJM Base Residual Auction clearing prices (observed) x gas-CC ELCC accreditation.
* Fixed O&M: an explicit engineering assumption (EIA AEO2025 / Sargent & Lundy).
Three components are always reported separately. Historical price years are scenarios, not forecasts.
No engine, simulation, website, solar or wind code is touched; outputs go to outputs/gas_cashflow/ (git-ignored).
"""
