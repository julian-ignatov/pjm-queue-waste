import beta_generator as bg
bg.SHOW_NEXTQ_WITHDRAW = False
EX = [dict(region="PJM", technology="Solar", mw=20, queue_entry="2023-01-15", stage="studies", service="NRIS", location="VA", mw_ahead=106000, n_ahead=990, queue_id_prefix="AJ1"),
      dict(region="PJM", technology="Solar", mw=200, queue_entry="2021-06-30", stage="studies", service="NRIS", location="OH", mw_ahead=60000, n_ahead=520, queue_id_prefix="AH1"),
      dict(region="PJM", technology="Battery", mw=100, queue_entry="2022-03-31", stage="studies", service="NRIS", location="NJ", mw_ahead=97000, n_ahead=880),
      dict(region="PJM", technology="Gas", mw=300, queue_entry="2022-06-30", stage="studies", service="NRIS", location="PA", mw_ahead=150000, n_ahead=1400),
      dict(region="PJM", technology="Solar", mw=100, queue_entry="2019-03-31", stage="ia", ia_date="2024-03-15", service="NRIS", location="IN")]
for e in EX:
    print(bg.render(bg.forecast(**e))); print("\n" + "=" * 110 + "\n")
