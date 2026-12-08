import copy

from bdp.eval.metrics import aggregate, score


def gt_doc():
    return {
        "image_id": "t", "image_size": [400, 200],
        "blocks": [
            {"id": "B1", "label": "Differential amplifier", "shape": "rect", "bbox": [40, 40, 100, 80], "parent": "S1"},
            {"id": "B2", "label": "Voltage amplifier", "shape": "rect", "bbox": [140, 40, 200, 80], "parent": "S1"},
            {"id": "B3", "label": "Output amplifier", "shape": "triangle", "orientation": "r",
             "bbox": [240, 40, 300, 80], "parent": "S1"},
        ],
        "subsystems": [{"id": "S1", "label": "Op Amp", "bbox": [30, 20, 310, 100]}],
        "ports": [{"id": "IN_MINUS", "label_raw": "Inverting input", "kind": "input", "bbox": [5, 45, 13, 53]},
                  {"id": "IN_PLUS", "label_raw": "IN+", "kind": "input", "bbox": [5, 65, 13, 73]},
                  {"id": "OUT", "label_raw": "Output", "kind": "output", "bbox": [380, 55, 388, 63]}],
        "signal_edges": [
            {"id": "E1", "from": "IN_MINUS", "to": "B1", "direction_evidence": "explicit"},
            {"id": "E2", "from": "IN_PLUS", "to": "B1", "direction_evidence": "explicit"},
            {"id": "E3", "from": "B1", "to": "B2", "direction_evidence": "implicit"},
            {"id": "E4", "from": "B2", "to": "B3", "direction_evidence": "explicit"},
            {"id": "E5", "from": "B3", "to": "OUT", "direction_evidence": "explicit"},
            {"id": "E6", "from": "B3", "to": "B2", "direction_evidence": "explicit"},
        ],
        "power_rails": [{"name": "VCC"}, {"name": "VEE"}],
        "feedback_loops": [["B2", "B3"]],
    }


def as_pred(gt):
    p = copy.deepcopy(gt)
    for k, b in enumerate(p["blocks"]):          # renamed ids, jittered boxes
        b["id"] = f"P{k}"
        b["bbox"] = [v + 2 for v in b["bbox"]]
        if b.get("parent"):
            b["parent"] = "SP"
    p["subsystems"][0]["id"] = "SP"
    ren = {f"B{k + 1}": f"P{k}" for k in range(3)}
    for e in p["signal_edges"]:
        e["from"], e["to"] = ren.get(e["from"], e["from"]), ren.get(e["to"], e["to"])
        e["direction_source"] = "arrowhead"
    return p


def test_identity_is_perfect():
    r = score(gt_doc(), as_pred(gt_doc()))
    for k in ("blocks", "ports", "edges_directed", "edges_undirected", "rails", "subsystems"):
        assert r[k]["f1"] == 1.0, k
    assert r["graph_exact"] and r["topology_isomorphic"]
    assert r["block_label_acc"] == 1.0 and r["parent_acc"] == 1.0
    assert r["loops"] == {"n": 1, "recovered": 1}
    assert r["fn_edge_errors"] == {} and r["fp_edge_errors"] == {}


def test_reversed_edge_is_a_direction_error():
    p = as_pred(gt_doc())
    p["signal_edges"][2]["from"], p["signal_edges"][2]["to"] = "P1", "P0"   # B2 -> B1 instead of B1 -> B2
    r = score(gt_doc(), p)
    assert r["edges_undirected"]["f1"] == 1.0
    assert r["edges_directed"]["tp"] == 5 and r["edges_directed"]["fn"] == 1
    assert r["fn_edge_errors"] == {"direction": 1} and r["fp_edge_errors"] == {"direction": 1}
    assert r["direction_acc"] == round(5 / 6, 4)
    assert not r["graph_exact"]


def test_missing_block_makes_detection_errors():
    p = as_pred(gt_doc())
    p["blocks"] = [b for b in p["blocks"] if b["id"] != "P0"]
    p["signal_edges"] = [e for e in p["signal_edges"] if "P0" not in (e["from"], e["to"])]
    r = score(gt_doc(), p)
    assert r["blocks"]["fn"] == 1
    assert r["fn_edge_errors"] == {"detection": 3}


def test_wrong_endpoint_is_port_association():
    p = as_pred(gt_doc())
    p["signal_edges"][3]["to"] = "OUT"            # B2 -> OUT instead of B2 -> B3
    r = score(gt_doc(), p)
    assert r["fn_edge_errors"] == {"port_association": 1}
    assert r["fp_edge_errors"] == {"port_association": 1}


def test_parallel_edges_count_separately():
    g = gt_doc()
    g["signal_edges"].append({"id": "E7", "from": "B1", "to": "B2"})   # differential pair
    r = score(g, as_pred(gt_doc()))
    assert r["edges_directed"]["fn"] == 1 and r["edges_directed"]["tp"] == 6


def test_port_matched_by_raw_label_and_position():
    p = as_pred(gt_doc())
    p["ports"][0]["id"] = "INVERTING_INPUT"      # different canonical id, same raw label
    for e in p["signal_edges"]:
        if e["from"] == "IN_MINUS":
            e["from"] = "INVERTING_INPUT"
    p["ports"][2]["id"], p["ports"][2]["label_raw"] = "PX", "??"   # unreadable name: matched by position
    for e in p["signal_edges"]:
        if e["to"] == "OUT":
            e["to"] = "PX"
    r = score(gt_doc(), p)
    assert r["ports"]["f1"] == 1.0 and r["edges_directed"]["f1"] == 1.0


def test_aggregate_runs():
    agg = aggregate([score(gt_doc(), as_pred(gt_doc()))] * 3, n_boot=50)
    assert agg["edges_directed"]["f1"] == 1.0 and agg["edges_directed"]["f1_ci95"] == [1.0, 1.0]
