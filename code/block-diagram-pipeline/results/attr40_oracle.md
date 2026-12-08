| metric | P | R | F1 |
|---|---|---|---|
| blocks | 1.000 | 1.000 | 1.000 |
| ports | 0.978 | 1.000 | 0.989 |
| subsystems | 1.000 | 1.000 | 1.000 |
| rails | 1.000 | 0.867 | 0.929 |
| edges_undirected | 0.990 | 0.990 | 0.990 |
| edges_directed | 0.974 | 0.974 | 0.974 (95% CI 0.954–0.992) |

| accuracy | value |
|---|---|
| shape_acc | 1.000 |
| orientation_acc | 1.000 |
| block_label_acc | 0.997 |
| block_label_cer | 0.001 |
| port_kind_acc | 1.000 |
| parent_acc | 1.000 |
| direction_acc | 0.983 |
| graph_exact_rate | 0.800 |
| topology_isomorphic_rate | 0.800 |
| graph_edit_distance_norm | 0.030 |
| loop_recall | 0.871 |

| direction source (pred) | n | correct | acc |
|---|---|---|---|
| arrowhead | 234 | 234 | 1.000 |
| layout | 44 | 40 | 0.909 |
| port_label | 14 | 14 | 1.000 |
| side_consistency | 3 | 3 | 1.000 |
| symbol | 13 | 12 | 0.923 |

| GT direction evidence | n | correct | acc |
|---|---|---|---|
| explicit | 235 | 234 | 0.996 |
| implicit | 73 | 69 | 0.945 |

FN edge errors: {'direction': 5, 'path_tracing': 1, 'port_association': 2}
FP edge errors: {'direction': 5, 'spurious_node': 2, 'port_association': 1}
