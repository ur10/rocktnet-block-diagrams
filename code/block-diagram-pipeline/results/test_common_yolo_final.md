| metric | P | R | F1 |
|---|---|---|---|
| blocks | 0.748 | 0.776 | 0.762 |
| ports | 0.187 | 0.513 | 0.274 |
| subsystems | 0.273 | 0.500 | 0.353 |
| rails | 1.000 | 0.571 | 0.727 |
| edges_undirected | 0.516 | 0.405 | 0.454 |
| edges_directed | 0.503 | 0.395 | 0.443 (95% CI 0.329–0.576) |

| accuracy | value |
|---|---|
| shape_acc | 0.907 |
| orientation_acc | 1.000 |
| block_label_acc | 0.565 |
| block_label_cer | 0.279 |
| port_kind_acc | 0.907 |
| parent_acc | 0.862 |
| direction_acc | 0.988 |
| graph_exact_rate | 0.056 |
| topology_isomorphic_rate | 0.056 |
| graph_edit_distance_norm | 1.015 |
| loop_recall | 0.167 |

| direction source (pred) | n | correct | acc |
|---|---|---|---|
| arrowhead | 52 | 52 | 1.000 |
| layout | 9 | 7 | 0.778 |
| port_label | 2 | 2 | 1.000 |
| side_consistency | 2 | 2 | 1.000 |
| symbol | 16 | 16 | 1.000 |

| GT direction evidence | n | correct | acc |
|---|---|---|---|
| explicit | 53 | 52 | 0.981 |
| implicit | 28 | 27 | 0.964 |

FN edge errors: {'path_tracing': 17, 'port_association': 28, 'detection': 74, 'direction': 2}
FP edge errors: {'spurious_node': 72, 'port_association': 3, 'direction': 3}
