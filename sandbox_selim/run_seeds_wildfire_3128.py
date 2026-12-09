# Runs fire 3128, 2 seeds per filter in parallel.
# Results in sandbox_selim/results_wildfire_3128_open_farsite
import pickle
import subprocess
from multiprocessing import Pool

import numpy as np
from shapely.geometry import Polygon

from smc_wildfire.data import get_project_root
from smc_wildfire.ensf import run_ensf
from smc_wildfire.farsite import run_farsite
from smc_wildfire.smc_filters import run_bootstrap_pf, run_guided_pf_v2

dossier = get_project_root() / "sandbox_selim" / "results_wildfire_3128_open_farsite"

#parametres
seeds = list(range(2))
idx_wildfire = 3128
num_particles = 30
C = 1
std_obs = 0.5
std_state = np.sqrt(0.5)
std_init = 0.1
filtres = {"Bootstrap": run_bootstrap_pf, "Guided_v2": run_guided_pf_v2}


def area_polygon(x):
    return Polygon(x.reshape(-1, 2)).area / 10000 # area en ha


def run_one(nom, seed, file):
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


def run(job):
    nom, seed = job
    # Si FARSITE est bloqué, on marque la seed avec .failed et on la remplace par seed+100 (3 essaies max)
    for essai in range(3):
        file = dossier / f"{nom}_fire{idx_wildfire}_N={num_particles}_seed{seed}.pkl"
        failed = file.with_suffix(".failed")
        if file.exists():
            return
        if not failed.exists():
            try:
                run_one(nom, seed, file)
                return
            except (subprocess.SubprocessError, AssertionError) as erreur:
                # FARSITE bloqué, ou sortie de FARSITE inutilisable (assert dans farsite.py)
                print(nom, "seed", seed, "failed:", type(erreur).__name__, "- replaced by seed", seed + 100)
                failed.write_text(f"{type(erreur).__name__}: {erreur}")
        seed += 100
    print(nom, "seed", job[1], "abandoned after 3 tries")


if __name__ == "__main__":
    dossier.mkdir(exist_ok=True)

    fichier_farsite = dossier / f"FARSITE_fire{idx_wildfire}.pkl"
    if not fichier_farsite.exists():
        predictions = run_farsite(idx_wildfire)
        with open(fichier_farsite, "wb") as f:
            pickle.dump(predictions, f)

    jobs = [(nom, seed) for nom in ["EnSF", "Guided_v2", "Bootstrap"] for seed in seeds]
    with Pool() as pool:
        pool.map(run, jobs, chunksize=1)
