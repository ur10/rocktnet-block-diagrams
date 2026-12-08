| metric | P | R | F1 |
|---|---|---|---|
| blocks | 0.961 | 0.996 | 0.978 |
| ports | 0.925 | 0.956 | 0.940 |
| subsystems | 1.000 | 0.476 | 0.645 |
| rails | 1.000 | 0.867 | 0.929 |
| edges_undirected | 0.921 | 0.820 | 0.867 |
| edges_directed | 0.892 | 0.794 | 0.840 (95% CI 0.757–0.911) |

| accuracy | value |
|---|---|
| shape_acc | 1.000 |
| orientation_acc | 1.000 |
| block_label_acc | 0.985 |
| block_label_cer | 0.013 |
| port_kind_acc | 0.988 |
| parent_acc | 0.861 |
| direction_acc | 0.968 |
| graph_exact_rate | 0.525 |
| topology_isomorphic_rate | 0.525 |
| graph_edit_distance_norm | 0.176 |
| loop_recall | 0.613 |

| direction source (pred) | n | correct | acc |
|---|---|---|---|
| arrowhead | 165 | 164 | 0.994 |
| layout | 50 | 45 | 0.900 |
| port_label | 15 | 15 | 1.000 |
| side_consistency | 1 | 1 | 1.000 |
| symbol | 24 | 22 | 0.917 |

| GT direction evidence | n | correct | acc |
|---|---|---|---|
| explicit | 193 | 193 | 1.000 |
| implicit | 62 | 54 | 0.871 |

FN edge errors: {'detection': 6, 'path_tracing': 34, 'direction': 8, 'port_association': 16}
FP edge errors: {'direction': 8, 'spurious_node': 20, 'port_association': 2}
