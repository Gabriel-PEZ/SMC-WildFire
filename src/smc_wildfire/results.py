import pickle

import numpy as np

from .data import get_project_root


def get_results_dir(idx_wildfire, backend):
    return get_project_root() / "results" / backend / str(idx_wildfire)


def farsite_result_path(dossier, idx_wildfire):
    return dossier / f"FARSITE_fire{idx_wildfire}.pkl"


def filter_result_path(dossier, nom, idx_wildfire, num_particles, seed):
    return dossier / f"{nom}_fire{idx_wildfire}_N={num_particles}_seed{seed}.pkl"


def ablation_result_path(dossier, job):
    nom, N, s_obs, s_state, seed = job
    return dossier / f"{nom}_N={N}_std_obs={s_obs}_std_state={s_state:.3f}_seed{seed}.pkl"


def seeds_trouves(dossier, nom, idx_wildfire, num_particles):
    # Une seed où FARSITE s'est bloqué peut être remplacée par seed + 100.
    motif = filter_result_path(dossier, nom, idx_wildfire, num_particles, "*").name
    fichiers = dossier.glob(motif)
    return sorted(int(f.stem.split("seed")[-1]) for f in fichiers)


def load_result(file):
    with open(file, "rb") as f:
        return pickle.load(f)


def load_ess(file):
    with np.load(file) as r:
        return r["ess"]
