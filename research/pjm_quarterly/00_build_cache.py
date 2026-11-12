import sys, pickle, pandas as pd
from _paths import OUT, HERE, lbnl_xlsx  # noqa: E402,F401  (adds model/ to sys.path)
from pjmq import final_model
from pjmq.build_panel import add_project_key, build_panel, sanity_checks
from pjmq.lbnl import load_lbnl
lbnl = add_project_key(load_lbnl(lbnl_xlsx()))
panel, projects = build_panel(lbnl, final_model.IA_MODE)
print(sanity_checks(panel, projects).all())
panel["cal_q"] = panel["cal_q"].astype(str)
fits = final_model.fit_final(panel)
pjm = lbnl[lbnl.region=="PJM"]
pickle.dump(dict(panel=panel, projects=projects, fits=fits, pjm=pjm), open(OUT / "cache.pkl","wb"))
print(panel.shape, projects.shape, panel.outcome_label.value_counts().to_dict())
