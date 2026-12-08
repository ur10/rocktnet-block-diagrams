| metric | P | R | F1 |
|---|---|---|---|
| blocks | 1.000 | 1.000 | 1.000 |
| ports | 0.993 | 0.996 | 0.994 |
| subsystems | 1.000 | 1.000 | 1.000 |
| rails | 1.000 | 0.956 | 0.978 |
| edges_undirected | 0.996 | 0.991 | 0.993 |
| edges_directed | 0.986 | 0.981 | 0.984 (95% CI 0.976–0.990) |

| accuracy | value |
|---|---|
| shape_acc | 1.000 |
| orientation_acc | 1.000 |
| block_label_acc | 0.998 |
| block_label_cer | 0.002 |
| port_kind_acc | 0.997 |
| parent_acc | 1.000 |
| direction_acc | 0.991 |
| graph_exact_rate | 0.893 |
| topology_isomorphic_rate | 0.893 |
| graph_edit_distance_norm | 0.017 |
| loop_recall | 0.955 |

| direction source (pred) | n | correct | acc |
|---|---|---|---|
| arrowhead | 1696 | 1696 | 1.000 |
| layout | 344 | 324 | 0.942 |
| port_label | 95 | 95 | 1.000 |
| side_consistency | 27 | 25 | 0.926 |
| symbol | 150 | 149 | 0.993 |

| GT direction evidence | n | correct | acc |
|---|---|---|---|
| explicit | 1701 | 1699 | 0.999 |
| implicit | 611 | 590 | 0.966 |

FN edge errors: {'direction': 23, 'path_tracing': 13, 'port_association': 6, 'detection': 3}
FP edge errors: {'direction': 23, 'spurious_node': 5, 'port_association': 4}
