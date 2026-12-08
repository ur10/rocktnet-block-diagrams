| metric | P | R | F1 |
|---|---|---|---|
| blocks | 1.000 | 1.000 | 1.000 |
| ports | 0.993 | 0.996 | 0.994 |
| subsystems | 1.000 | 1.000 | 1.000 |
| rails | 1.000 | 0.956 | 0.978 |
| edges_undirected | 0.986 | 0.966 | 0.976 |
| edges_directed | 0.939 | 0.920 | 0.929 (95% CI 0.912–0.944) |

| accuracy | value |
|---|---|
| shape_acc | 1.000 |
| orientation_acc | 1.000 |
| block_label_acc | 0.998 |
| block_label_cer | 0.002 |
| port_kind_acc | 0.913 |
| parent_acc | 1.000 |
| direction_acc | 0.952 |
| graph_exact_rate | 0.727 |
| topology_isomorphic_rate | 0.727 |
| graph_edit_distance_norm | 0.067 |
| loop_recall | 0.709 |

| direction source (pred) | n | correct | acc |
|---|---|---|---|
| arrowhead | 1685 | 1685 | 1.000 |
| port_label | 74 | 74 | 1.000 |
| side_consistency | 14 | 13 | 0.929 |
| symbol | 148 | 147 | 0.993 |
| unresolved | 333 | 228 | 0.685 |

| GT direction evidence | n | correct | acc |
|---|---|---|---|
| explicit | 1690 | 1688 | 0.999 |
| implicit | 564 | 459 | 0.814 |

FN edge errors: {'path_tracing': 46, 'direction': 107, 'port_association': 31, 'detection': 3}
FP edge errors: {'direction': 107, 'port_association': 28, 'spurious_node': 5}
