# How outputs are scored

`evaluate.py` compares a folder of predicted graphs with the ground truth. The code is in
`code/block-diagram-pipeline/bdp/eval/metrics.py`. It is the same evaluator for synthetic and real diagrams, and it
was not changed after the first test-set run.

## Matching

- **Blocks:** Hungarian assignment on box overlap. A pair counts only if IoU ≥ 0.5, whatever the shape.
- **Ports:** first by name, ignoring case, spaces and underscores (`In_plus`, `in plus` and `IN_PLUS` match);
  the rest by position.
- **Subsystems:** by IoU, like blocks.
- **Edges:** each predicted edge is rewritten with its matched GT node ids, then the two edge lists are compared as
  multisets, so parallel edges count separately. A predicted edge whose endpoint matched no GT node can never be
  correct.

## Metrics

| metric | meaning |
|---|---|
| blocks / ports / subsystems / rails P, R, F1 | precision, recall and F1 of the matched items |
| directed-edge F1 | an edge counts only if both endpoints match and its direction is right |
| undirected-edge F1 | the same, ignoring direction |
| 95% CI | bootstrap over diagrams (1,000 resamples) of directed-edge F1 |
| direction accuracy | on edges whose two endpoints were found: the share pointing the right way. Broken down by the rule that decided it (`direction_source`) and by whether the drawing shows the direction (`direction_evidence`: explicit or implicit) |
| block-label accuracy, CER | on matched blocks that have a GT label: exact match ignoring case, spaces and underscores, and character error rate |
| exact graph | the diagram's nodes and directed edges all match, with nothing extra |
| graph edit distance | extra + missing nodes + extra + missing edges; the normalized form divides by the GT node and edge count |
| feedback-loop recall | a GT loop counts as recovered if all its nodes lie in one strongly connected component of the prediction |

F1 over a set of diagrams is micro-averaged: the counts are summed first.

## Error attribution

Every missed and every extra edge gets one cause, tested in this order:

| missed edge (in GT, not predicted) | |
|---|---|
| `detection` | one of its endpoints was not found |
| `direction` | the prediction has the same edge reversed |
| `port_association` | a leftover predicted edge shares exactly one endpoint: the wire was traced but attached to the wrong node |
| `path_tracing` | both endpoints were found and nothing related was predicted: the wire was lost |

| extra edge (predicted, not in GT) | |
|---|---|
| `spurious_node` | one of its endpoints is not in the GT, for example a port made from annotation text |
| `direction` | the reverse of a missed GT edge |
| `port_association` | shares exactly one endpoint with a missed GT edge |
| `spurious_edge` | anything else |

Per-diagram counts for the real test set are in [outputs/errors.csv](../outputs/errors.csv).

## Detection

`eval_detections.py` scores Stage 1 alone: per-class precision, recall and F1 at IoU ≥ 0.5 (and 0.3), with the
same Hungarian matching.
