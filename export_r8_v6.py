# -*- coding: utf-8 -*-
"""TK-7Q4M-R10b: write the v6 models (after 品丞's decision: shallow stone arch + 1.10 rail end to end).

    .venv/bin/python export_r8_v6.py

  liushang_qushui_v2_detailed.3dm                      root model (= v6 main)
  _out/liushang_qushui_v2_detailed_jian_v6.3dm         v6 main: bamboo under pavilion 1, shallow stone arch,
                                                       1.10 rail including both stairs, 2 boards
  _out/liushang_qushui_v2_detailed_jian_v6_opt_beam.3dm           option (trace-back): stone beam bridge
  _out/liushang_qushui_v2_detailed_jian_v6_opt_low_span.3dm       option (trace-back): R8 low span
  _out/liushang_qushui_v2_detailed_jian_v6_opt_straight.3dm        option: straight banks
  _out/liushang_qushui_v2_detailed_jian_v6_opt_bamboo_double.3dm  option: + bamboo in front of lectern S1

Each option swaps one switch of the main model.
"""

import os

from detailed_3d_model import export_detailed_3dm, verify_3dm_model
from r8_metrics import default_params

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "_out")
JOBS = (
    (os.path.join(HERE, "liushang_qushui_v2_detailed.3dm"), {}),
    (os.path.join(OUT, "liushang_qushui_v2_detailed_jian_v6.3dm"), {}),
    (os.path.join(OUT, "liushang_qushui_v2_detailed_jian_v6_opt_beam.3dm"), {"east_bridge_style": "beam"}),
    (os.path.join(OUT, "liushang_qushui_v2_detailed_jian_v6_opt_low_span.3dm"), {"east_bridge_rail": "low_span"}),
    (os.path.join(OUT, "liushang_qushui_v2_detailed_jian_v6_opt_straight.3dm"), {"curved_banks": False}),
    (os.path.join(OUT, "liushang_qushui_v2_detailed_jian_v6_opt_bamboo_double.3dm"),
     {"bamboo_paving_sites": ("pavilion_1", "lectern_south_1")}),
)


def main():
    for path, kw in JOBS:
        p = default_params(**kw)
        rep = verify_3dm_model(export_detailed_3dm(out_path=path, params=p))
        print("%s [%s / %s]: %d/%d valid, %d layers, %d named views"
              % (os.path.relpath(path, HERE), p.east_bridge_style, p.east_bridge_rail, rep["valid_object_count"],
                 rep["object_count"], rep["layer_count"], rep["named_view_count"]))
        assert not rep["invalid_objects"]


if __name__ == "__main__":
    main()
