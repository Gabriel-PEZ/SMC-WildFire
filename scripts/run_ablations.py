import os
import pickle
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from functools import partial

import numpy as np

import smc_wildfire.farsite as farsite
from smc_wildfire.data import get_project_root
from smc_wildfire.ensf import run_ensf
from smc_wildfire.results import ablation_result_path
from smc_wildfire.smc_filters import run_bootstrap_pf, run_guided_pf


# Parameters of the original ablation study
idx_wildfire = 1819
num_particles = 30
num_steps = 200
eps_a = 0.96
eps_b = 0.03
C = 1
std_obs = 0.5
std_state = np.sqrt(0.5)
std_init = 0.1
seeds = [0, 1, 2]
filtres = {"Bootstrap": run_bootstrap_pf, "Guided": run_guided_pf}

# experiment 1: values of sigma_o given to EnSF, values of sigma_s given to the guided filter
liste_std_obs = [1.0, 0.5, 0.3, 0.2, 0.145, 0.1]
liste_std_state = [0.167, 0.261, 0.408, np.sqrt(0.5), 1.5]

# experiment 2: number of particles
liste_N = [10, 20, 30, 50, 80, 100, 150]


def run_one(dossier, job):
    nom, N, s_obs, s_state, seed = job
    fichier = ablation_result_path(dossier, job)
    if fichier.exists():
        return
    rng = np.random.default_rng(seed)
    try:
        if nom == "EnSF":
            res = run_ensf(idx_wildfire, N, num_steps, eps_a, eps_b, C, s_obs, s_state, std_init, rng)
        else:
            res = filtres[nom](idx_wildfire, N, C, s_obs, s_state, std_init, rng)
    except (subprocess.SubprocessError, AssertionError) as erreur:
        # FARSITE stuck or unusable for all the particles of a period
        print(fichier.name, "failed:", type(erreur).__name__)
        return

    # Create the pickle exclusively, including if another run saved it in the meantime.
    try:
        f = fichier.open("xb")
    except FileExistsError:
        return
    try:
        with f:
            pickle.dump(res, f)
    except BaseException:
        fichier.unlink()
        raise
    print(fichier.name, "done")


def lancer(dossier, jobs):
    manquants = [job for job in jobs if not ablation_result_path(dossier, job).exists()]
    print(len(jobs), "runs,", len(manquants), "left to compute", flush=True)
    if not manquants:
        return

    dossier.mkdir(parents=True, exist_ok=True)
    # on fire 1819 a FARSITE call takes a few seconds: after 5 min we consider it stuck
    farsite.farsite_timeout = 300
    with open(os.devnull, "w") as silence:
        ecran = os.dup(1)
        try:
            os.dup2(silence.fileno(), 1)
            with ThreadPoolExecutor(max_workers=os.cpu_count()) as pool:
                list(pool.map(partial(run_one, dossier), manquants))
        finally:
            sys.stdout.flush()
            os.dup2(ecran, 1)
            os.close(ecran)
    encore_manquants = sum(not ablation_result_path(dossier, job).is_file() for job in manquants)
    print(encore_manquants, "runs still missing")


def main():
    # Même sélection que dans smc_wildfire.farsite.
    backend = "windows_farsite" if sys.platform == "win32" else "open_farsite"
    dossier = get_project_root() / "results" / "ablations" / backend / str(idx_wildfire)

    # job = (filter, N, std_obs, std_state, seed)
    jobs_gain = []
    for seed in seeds:
        for s in liste_std_obs:
            jobs_gain.append(("EnSF", num_particles, s, std_state, seed))
        for s in liste_std_state:
            jobs_gain.append(("Guided", num_particles, std_obs, s, seed))
    lancer(dossier, jobs_gain)

    jobs_N = []
    for seed in seeds:
        for N in sorted(liste_N, reverse=True): # the longest runs first
            for nom in ["EnSF", "Guided", "Bootstrap"]:
                jobs_N.append((nom, N, std_obs, std_state, seed))
    lancer(dossier, jobs_N)


if __name__ == "__main__":
    main()
