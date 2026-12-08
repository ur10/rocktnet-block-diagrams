| metric | P | R | F1 |
|---|---|---|---|
| blocks | 0.961 | 0.991 | 0.976 |
| ports | 0.886 | 0.867 | 0.876 |
| subsystems | 1.000 | 0.476 | 0.645 |
| rails | 1.000 | 0.733 | 0.846 |
| edges_undirected | 0.912 | 0.797 | 0.851 |
| edges_directed | 0.882 | 0.772 | 0.823 (95% CI 0.734–0.901) |

| accuracy | value |
|---|---|
| shape_acc | 1.000 |
| orientation_acc | 1.000 |
| block_label_acc | 0.764 |
| block_label_cer | 0.150 |
| port_kind_acc | 0.988 |
| parent_acc | 0.863 |
| direction_acc | 0.963 |
| graph_exact_rate | 0.450 |
| topology_isomorphic_rate | 0.450 |
| graph_edit_distance_norm | 0.207 |
| loop_recall | 0.613 |

| direction source (pred) | n | correct | acc |
|---|---|---|---|
| arrowhead | 159 | 158 | 0.994 |
| layout | 52 | 47 | 0.904 |
| port_label | 11 | 11 | 1.000 |
| side_consistency | 2 | 2 | 1.000 |
| symbol | 24 | 22 | 0.917 |

| GT direction evidence | n | correct | acc |
|---|---|---|---|
| explicit | 188 | 188 | 1.000 |
| implicit | 60 | 52 | 0.867 |

FN edge errors: {'detection': 16, 'path_tracing': 32, 'direction': 8, 'port_association': 15}
FP edge errors: {'direction': 8, 'spurious_node': 22, 'port_association': 2}
