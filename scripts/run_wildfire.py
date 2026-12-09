import argparse
import pickle
import subprocess
import sys
from functools import partial
from multiprocessing import Pool

import numpy as np
from shapely.geometry import Polygon

from smc_wildfire.data import get_project_root
from smc_wildfire.ensf import run_ensf
from smc_wildfire.farsite import run_farsite
from smc_wildfire.smc_filters import run_bootstrap_pf, run_guided_pf


DEFAULT_SEEDS = {1819: 30, 2286: 30, 3128: 1, 3173: 1}
RETRY_OFFSET = 100

# Paramètres des expériences originales
C = 1
std_obs = 0.5
std_state = np.sqrt(0.5)
std_init = 0.1
num_steps = 200
eps_a = 0.96
eps_b = 0.03
filtres = {"Bootstrap": run_bootstrap_pf, "Guided": run_guided_pf}


def area_polygon(x):
    return Polygon(x.reshape(-1, 2)).area / 10000 # area en ha


def save_result(file, result, summary=None):
    # Création exclusive, avec nettoyage des fichiers créés si l'écriture échoue.
    created = []
    try:
        if summary is not None:
            path = file.with_suffix(".npz")
            with path.open("xb") as f:
                created.append(path)
                np.savez(f, **summary)
        with file.open("xb") as f:
            created.append(file)
            pickle.dump(result, f)
    except BaseException:
        for path in created:
            path.unlink()
        raise


def run_one(idx_wildfire, num_particles, nom, seed, file):
    rng = np.random.default_rng(seed)
    summary = None
    if nom == "EnSF":
        res = run_ensf(idx_wildfire, num_particles, num_steps, eps_a, eps_b, C, std_obs, std_state, std_init, rng)
    else:
        res = filtres[nom](idx_wildfire, num_particles, C, std_obs, std_state, std_init, rng)
        _, particules, log_poids, log_ess = res
        areas = [area_polygon(x) for x in particules[-1]]
        final_area = np.average(areas, weights=np.exp(log_poids[-1]))
        summary = {"ess": np.exp(log_ess[1:]), "final_area": final_area}
    save_result(file, res, summary)
    print(nom, "seed", seed, "done")


def run(idx_wildfire, num_particles, job):
    nom, seed_initiale, essais = job
    # Si FARSITE est bloqué, on marque la seed avec .failed et on la remplace par seed+100.
    for seed, file in essais:
        failed = file.with_suffix(".failed")
        if failed.exists():
            continue
        if file.with_suffix(".npz").exists():
            raise FileExistsError(f"{file.with_suffix('.npz')} exists without {file.name}")
        try:
            run_one(idx_wildfire, num_particles, nom, seed, file)
            return
        except (subprocess.SubprocessError, AssertionError) as erreur:
            # FARSITE bloqué, ou sortie de FARSITE inutilisable (assert dans farsite.py)
            print(nom, "seed", seed, "failed:", type(erreur).__name__)
            with failed.open("x", encoding="utf-8") as f:
                f.write(f"{type(erreur).__name__}: {erreur}")
    print(nom, "seed", seed_initiale, "abandoned after 3 tries")


def positive_int(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return number


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run the wildfire experiments or reuse saved results.")
    parser.add_argument("--fire", type=int, choices=DEFAULT_SEEDS, required=True, help="wildfire ID")
    parser.add_argument("--seeds", type=positive_int, help="number of seeds, up to 100 (30 for 1819/2286, 1 for 3128/3173 by default)")
    parser.add_argument("--particles", type=positive_int, default=30, help="number of particles (default: 30)")
    parser.add_argument("--workers", type=positive_int, help="number of processes (default: multiprocessing.Pool)")
    args = parser.parse_args(argv)
    idx_wildfire = args.fire
    num_particles = args.particles
    num_seeds = DEFAULT_SEEDS[idx_wildfire] if args.seeds is None else args.seeds
    if num_seeds > RETRY_OFFSET:
        parser.error(f"--seeds must be at most {RETRY_OFFSET} to keep base and replacement seeds distinct")

    # Même sélection que dans smc_wildfire.farsite.
    backend = "windows_farsite" if sys.platform == "win32" else "open_farsite"
    dossier = get_project_root() / "results" / backend / str(idx_wildfire)
    dossier.mkdir(parents=True, exist_ok=True)

    fichier_farsite = dossier / f"FARSITE_fire{idx_wildfire}.pkl"
    if not fichier_farsite.is_file():
        save_result(fichier_farsite, run_farsite(idx_wildfire))

    if idx_wildfire in (1819, 2286):
        methodes = ("Bootstrap", "Guided", "EnSF")
    else:
        methodes = ("EnSF", "Guided", "Bootstrap")
    jobs = []
    for nom in methodes:
        for seed in range(num_seeds):
            essais = [
                (s, dossier / f"{nom}_fire{idx_wildfire}_N={num_particles}_seed{s}.pkl")
                for s in (seed, seed + RETRY_OFFSET, seed + 2 * RETRY_OFFSET)
            ]
            # Un remplacement peut avoir été sauvegardé sans marqueur .failed pour la seed précédente.
            sauvegardee = next((s for s, file in essais if file.is_file()), None)
            if sauvegardee is None:
                jobs.append((nom, seed, essais))
            else:
                print(nom, "seed", seed, "cached as seed", sauvegardee)
    if jobs:
        with Pool(processes=args.workers) as pool:
            pool.map(partial(run, idx_wildfire, num_particles), jobs, chunksize=1)


if __name__ == "__main__":
    main()
