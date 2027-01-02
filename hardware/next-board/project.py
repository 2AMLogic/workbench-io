"""Design rules of the next board: the .kicad_pro file with net classes and rule severities."""
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))
POWER = {"VBUS_C": .5, "VBUS_H": .5, "VBUS_ISO": .5, "+3V3_H": .3, "DVDD": .25, "5V_ISO": .5, "5V_IO": .5, "5V_PD": 1., "PD_VBUS": 1., "VPD": 1., "BUCK_SW": 1.,
         "+3V3": .3, "+1V2": .3, "VP": .25, "VN": .25, "VFP": .25, "VCLAMP": .3, "VWH": .25, "VWL": .25, "VL": .4, "VL_L1": .5, "VL_L2": .5, "VCC_IO": .5, "5V_SW": .5, "VCC_HV": .4, "HV_RAW": .4,
         "HV_SW": .5, "VP_SW": .5, "VN_SW": .5, "GND": .3, "GND_H": .3}
CLEARANCE, TRACK, VIA, DRILL = 0.127, 0.15, 0.45, 0.2


def project(name):
    base = {"clearance": CLEARANCE, "via_diameter": VIA, "via_drill": DRILL, "microvia_diameter": 0.3, "microvia_drill": 0.1, "diff_pair_gap": 0.2, "diff_pair_width": 0.2,
            "diff_pair_via_gap": 0.25, "bus_width": 12, "wire_width": 6, "line_style": 0, "pcb_color": "rgba(0, 0, 0, 0.000)", "schematic_color": "rgba(0, 0, 0, 0.000)"}
    widths = sorted(set(POWER.values()))
    return json.dumps({
        "board": {"design_settings": {
            "defaults": {"board_outline_line_width": 0.1, "silk_line_width": 0.12, "silk_text_size_h": 0.8, "silk_text_size_v": 0.8, "silk_text_thickness": 0.12},
            "drc_exclusions": [],
            "rules": {"min_clearance": CLEARANCE, "min_connection": 0.0, "min_copper_edge_clearance": 0.3, "min_hole_clearance": 0.2, "min_hole_to_hole": 0.25, "min_resolved_spokes": 1,
                      "min_silk_clearance": 0.0, "min_text_height": 0.6, "min_text_thickness": 0.08, "min_through_hole_diameter": DRILL, "min_track_width": TRACK,
                      "min_via_annular_width": 0.12, "min_via_diameter": VIA, "use_height_for_length_calcs": True},
            "rule_severities": {"lib_footprint_issues": "ignore", "lib_footprint_mismatch": "ignore", "silk_overlap": "ignore", "silk_over_copper": "ignore", "silk_edge_clearance": "ignore",
                                "courtyards_overlap": "error", "footprint_symbol_mismatch": "ignore"}}},
        "boards": [], "cvpcb": {"equivalence_files": []},
        # A switch input tied to a supply, and a negative VSS pin, are both intended here. A symbol taken through a parent differs from the library copy
        "erc": {"rule_severities": {"pin_to_pin": "error", "ground_pin_not_ground": "ignore", "lib_symbol_mismatch": "ignore", "footprint_link_issues": "warning"}},
        "libraries": {"pinned_footprint_libs": [], "pinned_symbol_libs": []}, "meta": {"filename": f"{name}.kicad_pro", "version": 3},
        "net_settings": {"classes": [dict(name="Default", track_width=TRACK, priority=2147483647, **base)] + [dict(name=f"P{round(w * 1000)}", track_width=w, priority=i, **base) for i, w in enumerate(widths)],
                         "meta": {"version": 5}, "netclass_assignments": {n: [f"P{round(w * 1000)}"] for n, w in POWER.items()},
                         "netclass_patterns": [{"netclass": f"P{round(w * 1000)}", "pattern": n} for n, w in POWER.items()]},
        "pcbnew": {"page_layout_descr_file": ""}, "schematic": {"legacy_lib_dir": "", "legacy_lib_list": []}, "sheets": [], "text_variables": {}}, indent=2) + "\n"
