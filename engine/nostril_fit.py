"""GNM anatomical support for the nose texture. No vertex adjustments."""
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components, dijkstra


def nasal_region(template, groups, skin):
    """Select cavities by connectivity to the GNM nose, independent of face dimensions."""
    a, b = skin.ravel(), skin[:, [1, 2, 0]].ravel()
    lengths = np.linalg.norm(template[a]-template[b], axis=1)
    graph = csr_matrix((lengths, (a, b)), shape=(len(template), len(template)))
    graph = graph.maximum(graph.T)
    nose = groups['nose_region']
    candidates = (groups['skin'] & ~groups['skin_exterior'] &
                  ~groups['mouth_sock'] & ~groups['eye_sockets'])
    ids = np.flatnonzero(candidates)
    _, labels = connected_components(graph[ids][:, ids])
    touching = (graph@nose.astype(float))[ids] > 0.
    inner = np.zeros(len(template), bool)
    inner[ids] = np.isin(labels, labels[touching])
    if not inner.any():
        return inner, np.zeros(len(template)), np.zeros(len(template))

    def distance(source):
        return dijkstra(graph, indices=np.flatnonzero(source), min_only=True)

    extent = distance(~(nose | inner))
    # Signed surface distance to each aperture. UV charts may have seams.
    wall = distance(~inner)-distance(inner)
    return inner, np.minimum(extent, 20.), np.clip(wall, -20., 20.)
