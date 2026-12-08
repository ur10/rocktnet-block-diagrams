| metric | P | R | F1 |
|---|---|---|---|
| blocks | 1.000 | 1.000 | 1.000 |
| ports | 0.988 | 0.911 | 0.948 |
| subsystems | 1.000 | 1.000 | 1.000 |
| rails | 1.000 | 0.733 | 0.846 |
| edges_undirected | 0.997 | 0.961 | 0.979 |
| edges_directed | 0.980 | 0.945 | 0.962 (95% CI 0.940–0.982) |

| accuracy | value |
|---|---|
| shape_acc | 1.000 |
| orientation_acc | 1.000 |
| block_label_acc | 0.774 |
| block_label_cer | 0.143 |
| port_kind_acc | 1.000 |
| parent_acc | 1.000 |
| direction_acc | 0.983 |
| graph_exact_rate | 0.650 |
| topology_isomorphic_rate | 0.650 |
| graph_edit_distance_norm | 0.050 |
| loop_recall | 0.839 |

| direction source (pred) | n | correct | acc |
|---|---|---|---|
| arrowhead | 227 | 227 | 1.000 |
| layout | 45 | 41 | 0.911 |
| port_label | 10 | 10 | 1.000 |
| side_consistency | 4 | 4 | 1.000 |
| symbol | 13 | 12 | 0.923 |

| GT direction evidence | n | correct | acc |
|---|---|---|---|
| explicit | 228 | 227 | 0.996 |
| implicit | 71 | 67 | 0.944 |

FN edge errors: {'detection': 8, 'direction': 5, 'path_tracing': 2, 'port_association': 2}
FP edge errors: {'direction': 5, 'port_association': 1}
