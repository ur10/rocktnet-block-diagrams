"""End-to-end regression test of the generator + Stages 2-5 on oracle (ground-truth) boxes and text."""
from bdp.eval.metrics import aggregate, score
from bdp.pipeline.inputs import detections_from_gt, tokens_from_gt
from bdp.pipeline.run import run_one
from bdp.schema import validate
from bdp.synth.generate import make_one


def _run(seeds):
    results = []
    for s in seeds:
        img, gt, _ = make_one(s)
        assert validate(gt) == []
        pred = run_one(img, detections_from_gt(gt), tokens_from_gt(gt), gt["image_id"])
        assert validate(pred) == []
        results.append(score(gt, pred))
    return aggregate(results, n_boot=0)


def test_oracle_pipeline_regression():
    agg = _run(range(500, 540))
    assert agg["blocks"]["f1"] == 1.0
    assert agg["edges_undirected"]["f1"] >= 0.97
    assert agg["edges_directed"]["f1"] >= 0.95
    assert agg["direction_by_source"]["arrowhead"]["acc"] >= 0.99


def test_generator_is_deterministic():
    a = make_one(7)[1]
    b = make_one(7)[1]
    assert a["signal_edges"] == b["signal_edges"] and a["blocks"] == b["blocks"]
