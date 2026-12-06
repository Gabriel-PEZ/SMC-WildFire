# Runs fire 1819, 10 seeds per filter in parallel.
# Results in sandbox_selim/results_wildfire_1819_open_farsite
import pickle
from multiprocessing import Pool

import numpy as np
from shapely.geometry import Polygon

from smc_wildfire.data import get_project_root
from smc_wildfire.ensf import run_ensf
from smc_wildfire.farsite import run_farsite
from smc_wildfire.smc_filters import run_bootstrap_pf, run_guided_pf_v2

dossier = get_project_root() / "sandbox_selim" / "results_wildfire_1819_open_farsite"

#parametres
seeds = list(range(10))
idx_wildfire = 1819
num_particles = 30
C = 1
std_obs = 0.5
std_state = np.sqrt(0.5)
std_init = 0.1
filtres = {"Bootstrap": run_bootstrap_pf, "Guided_v2": run_guided_pf_v2}


def area_polygon(x):
    return Polygon(x.reshape(-1, 2)).area / 10000 # area en ha


def run(job):
    nom, seed = job
    file = dossier / f"{nom}_fire{idx_wildfire}_N={num_particles}_seed{seed}.pkl"
    if file.exists():
        return
    rng = np.random.default_rng(seed)
    if nom == "EnSF":
        res = run_ensf(idx_wildfire, num_particles, 200, 0.96, 0.03, C, std_obs, std_state, std_init, rng)
    else:
        res = filtres[nom](idx_wildfire, num_particles, C, std_obs, std_state, std_init, rng)
        obs, particules, log_poids, log_ess = res
        areas = [area_polygon(x) for x in particules[-1]]
        final_area = np.average(areas, weights=np.exp(log_poids[-1]))
        np.savez(file.with_suffix(".npz"), ess=np.exp(log_ess[1:]), final_area=final_area)
    with open(file, "wb") as f:
        pickle.dump(res, f)
    print(nom, "seed", seed, "done")


if __name__ == "__main__":
    dossier.mkdir(exist_ok=True)

    fichier_farsite = dossier / f"FARSITE_fire{idx_wildfire}.pkl"
    if not fichier_farsite.exists():
        with open(fichier_farsite, "wb") as f:
            pickle.dump(run_farsite(idx_wildfire), f)

    jobs = [(nom, seed) for nom in ["Bootstrap", "Guided_v2", "EnSF"] for seed in seeds]
    with Pool() as pool:
        pool.map(run, jobs)
