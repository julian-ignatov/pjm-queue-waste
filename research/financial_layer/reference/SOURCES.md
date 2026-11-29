# Sources for the capacity reference tables

`source_doc` codes used in `pjm_bra_prices.csv` and `pjm_accreditation_solar_wind.csv`. These are public PJM documents. Each value was checked against the document, page and table cited in its row.

- BRA price tables use Base Residual Auction results only; incremental auctions are excluded.
- Prices are $/MW-day of UCAP.
- Rows with `verified = N` have no primary source online and **must not be used**.

| Code | Document |
|---|---|
| S1 | https://www.pjm.com/-/media/DotCom/markets-ops/rpm/rpm-auction-info/2014-2015-auction-results-for-bra-and-all-incremental-auctions.XLS |
| S2 | https://www.pjm.com/-/media/DotCom/markets-ops/rpm/rpm-auction-info/2016-2017-auctions-results-for-base-residual-auction-and-all-incremental-auctions.xls |
| S3 | https://www.pjm.com/-/media/DotCom/markets-ops/rpm/rpm-auction-info/2017-2018-auctions-results-for-base-residual-auction-and-all-incremental-auctions.xls |
| S4 | https://www.pjm.com/-/media/DotCom/markets-ops/rpm/rpm-auction-info/2018-2019-auctions-results-for-base-residual-auction-and-all-incremental-auctions.xlsx |
| S5 | https://www.pjm.com/-/media/DotCom/markets-ops/rpm/rpm-auction-info/2019-2020-base-residual-auction-report.pdf |
| S6 | https://www.pjm.com/-/media/DotCom/markets-ops/rpm/rpm-auction-info/2020-2021-base-residual-auction-report.pdf |
| S7 | https://www.pjm.com/-/media/DotCom/markets-ops/rpm/rpm-auction-info/2021-2022/2021-2022-base-residual-auction-report.pdf |
| S8 | https://www.pjm.com/-/media/DotCom/markets-ops/rpm/rpm-auction-info/2022-2023/2022-2023-base-residual-auction-report.pdf |
| S9 | https://www.pjm.com/-/media/DotCom/markets-ops/rpm/rpm-auction-info/2023-2024/2023-2024-base-residual-auction-report.pdf |
| S10 | https://www.pjm.com/-/media/DotCom/markets-ops/rpm/rpm-auction-info/2024-2025/2024-2025-base-residual-auction-report.pdf |
| S11 | https://www.pjm.com/-/media/DotCom/markets-ops/rpm/rpm-auction-info/2025-2026/2025-2026-base-residual-auction-report.pdf |
| S12 | https://www.pjm.com/-/media/DotCom/markets-ops/rpm/rpm-auction-info/2026-2027/2026-2027-bra-report.pdf |
| S13 | https://www.pjm.com/-/media/DotCom/markets-ops/rpm/rpm-auction-info/2027-2028/2027-2028-bra-report.pdf |
| S14 | https://www.pjm.com/-/media/DotCom/markets-ops/rpm/rpm-auction-info/2028-2029/2028-2029-bra-results-report.pdf |
| S15 | https://www.pjm.com/-/media/DotCom/markets-ops/rpm/rpm-auction-info/20110513-2014-15-base-residual-auction-report.pdf |
| E1 | https://www.pjm.com/-/media/DotCom/planning/res-adeq/elcc/elcc-class-ratings-for-2023-2024-bra.pdf |
| E2 | https://www.pjm.com/-/media/DotCom/planning/res-adeq/elcc/elcc-class-ratings-for-2024-2025.pdf |
| E3 | https://www.pjm.com/-/media/DotCom/committees-groups/committees/mc/2024/20240320/20240320-item-01---irm-fpr-and-elcc-for-25-26-bra---presentation.ashx |
| E5 | https://www.pjm.com/-/media/DotCom/planning/res-adeq/elcc/2026-27-bra-elcc-class-ratings.pdf |
| E7 | https://www.pjm.com/-/media/DotCom/planning/res-adeq/elcc/2027-28-bra-elcc-class-ratings.pdf |
| E8 | https://www.pjm.com/-/media/DotCom/planning/res-adeq/elcc/28-29-bra-elcc-class-ratings.pdf |
| M1 | https://www.pjm.com/-/media/DotCom/documents/manuals/archive/m21/m21v16-rules-and-procedures-for-determination-of-generating-capability-08-01-2021.pdf |
| M2 | https://www.pjm.com/pjmfiles/directory/etariff/FercDockets/7102/20230208-er23-1067-000.pdf |

## Rules for using these tables

These come from Manual 14H §9.4, Manual 18 §1.4 and Manual 21B §4.3.

- **Delivery year:** runs June 1 to May 31. A calendar year blends the prior delivery year for Jan–May (151 or 152 days) with the current one for Jun–Dec (214 days).
- **Energy-only (ERIS) resources:** they have no Capacity Interconnection Rights, so they cannot participate in RPM. Their capacity value is 0.
- **Accredited UCAP:** for variable resources, this is the lesser of the resource's capacity rights and (effective nameplate × ELCC class rating × performance adjustment). Unit-level values are confidential.
  - The rights cap can bind for older wind, whose rights were often set at 13% of nameplate.
- **Which price applies to solar and wind:**
  - 2014/15–2017/18: the Annual product.
  - 2018/19–2019/20: Base Capacity / Base Generation. Solar and wind cleared almost entirely as Base in 2019/20.
  - 2020/21 onward: Capacity Performance.
- **Offering into the auction:** solar and wind were exempt from the obligation to offer until 2026/27. Before that, a capacity value computed here is not evidence of capacity revenue actually received.
- **Accreditation history:**
  - Before 2023/24: mature units used unit-specific capacity factors, which are not public. The class defaults (wind 13%, solar 38%) applied only to immature units.
  - Fixed-tilt vs tracking ratings from 2023/24 need EIA-860 3_3 Solar tracking fields to assign.
- **Unresolved:** zone → LDA nesting is from the 2024/25 and 2026/27 BRA reports, but sub-LDA modeling varies by year. DOM was under FRR (an alternative to RPM) until 2025/26; the start date of its FRR period is unverified.
