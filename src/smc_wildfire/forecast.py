# %%

import subprocess

import numpy as np

from .data import get_parameters_path, load_observation
from .farsite import farsite_step
from .geometry import get_max_vertices, normalize_perimeter

# %%

def forecast_particles(X_prev, k, idx_wildfire, landscape, crs, rng, std_state):
    """
    Boucle commune entre EnSF et BPF pour la transition X_k = FARSITE(X_{k-1}) + bruit
    """

    # on stacke les particules dans une liste après FARSITE car ils n'ont pas les mêmes dimensions
    list_X = []

    # paramètre k-1 pour FARSITE
    parameters = get_parameters_path(idx_wildfire, k - 1)

    for i in range(len(X_prev)):

        if i > 0 and np.array_equal(X_prev[i], X_prev[i-1]):
            # même particule que la précédente (copie après resampling), donc même sortie de FARSITE
            coords_particle = list_X[-1]
        else:
            try:
                coords_particle = farsite_step(
                    landscape_path=landscape,
                    parameters_path=parameters,
                    initial_perimeter=X_prev[i].reshape(-1,2),
                    crs=crs
                )
            except (subprocess.SubprocessError, AssertionError):
                # FARSITE bloqué ou sortie inutilisable pour cette particule
                print("FARSITE failed, period", k, "particle", i)
                coords_particle = None
        list_X.append(coords_particle)

    # une particule sans sortie de FARSITE reprend celle d'une autre particule
    reussies = [x for x in list_X if x is not None]
    assert len(reussies) > 0, "FARSITE failed for all particles"
    list_X = [x if x is not None else reussies[0] for x in list_X]

    Y = load_observation(idx_wildfire, k)
    num_vertices = get_max_vertices(Y, list_X)

    X_pred = np.zeros((len(X_prev), 2 * num_vertices))
    Y = normalize_perimeter(Y, num_vertices)

    for i, part in enumerate(list_X): 
        X_pred[i] = normalize_perimeter(part, num_vertices).ravel() # équivalent à reshape(-1,1).squeeze(axis=1)
        X_pred[i] += rng.standard_normal(2 * num_vertices) * std_state

    return Y, X_pred