# %%
from pathlib import Path
from datetime import datetime
import subprocess
import os
import torch
import geopandas as gpd
import numpy as np
from shapely.geometry import Polygon


# dossier pour les observations
# 14 périodes
project_root = Path(__file__).resolve().parents[1]
fire_dir = project_root / "data" / "1819"


# executable firesite pour la prédiction
farsite_dir = project_root / "external" / "firebehavior" / "dist"
exe = farsite_dir / "bin" / "runfarsite.exe"
# 30 trajectoires
n_members = 30

# 200 steps de diffusion inverse
n_steps = 200
# tau - dtau * 200
dtau = 1.0 / n_steps

#
sigma_epsilon = 0.1

# bruit de farsite (paramètres + ne prend pas tout en compte)
sigma_farsite = 1.0

# bruit du satellite
sigma_obs = 0.5

# pas de temps physique
dt = 0.5

# paramètres scheduling
eps_alpha = 0.96
eps_beta = 0.03

# set la seed
torch.manual_seed(42)

# dossier de run pour enregistrer vu que ça prend longtemps
run_root = (
    project_root / "sandbox_jules" / "runs"
    / datetime.now().strftime("%Y%m%d_%H%M%S_%f")
)

# on crée le dossier s'il n'existe pas
run_root.mkdir(parents=True, exist_ok=True)

# 14 périodes dans 1819
periods = [i for i in range(14)]

# les observations de 1819
obs = {}

# on boucle sur les périodes et on récupère, pour chaque période, le shp et on le transforme en array
for i in range(len(periods)):
    obs_k = gpd.read_file(fire_dir / str(periods[i]) / "fire_boundary.shp")
    polygon_k = obs_k["geometry"].iloc[0]
    obs_k_coords = np.asarray(polygon_k.exterior.coords)
    obs[periods[i]] = obs_k_coords # dict : {periode : coordonnées [2, n]}

# repère géographique pour vizualizations
crs = gpd.read_file(fire_dir / "0" / "fire_boundary.shp").crs


def resample_polygon(points, n_target):
    # fonction qui ajoute les points manquants pour arriver au max

    # décalé
    points_shift = points[1:]
    dist = points[:-1] - points_shift # distance de sommet en sommet

    dist_L2 = np.linalg.norm(dist, axis=1) # distance de sommet en sommet
    dist_L2_cumul = np.concatenate(([0.0], dist_L2.cumsum())) # commence à 0 et on cumsum pour avoir la distance cumulée
    L = dist_L2.sum() # longueur totale (même chose que dist_L2_cumul[-1,:])

    # on a une distance de L et on veut resampler en n_target points équidistants
    target_distances = np.linspace(0, L, n_target)

    # où insérer ces nouveaux points (en distance) dans les anciennes distances
    # search sorted conserve l'ordre
    # right désigne l'indice du sommet de fermeture dans les anciennes distances
    idx_end = np.searchsorted(
        dist_L2_cumul,target_distances[:-1],side="right",)
    # sommet d'ouverture
    idx_start = idx_end - 1

    # on sait quelles sont les bornes
    # donc on calcule juste à quel distance sur le segment cela se trouve
    alpha = (
        (target_distances[:-1] - dist_L2_cumul[idx_start]) / (dist_L2_cumul[idx_end] - dist_L2_cumul[idx_start]))
    alpha_xy = alpha[:, None] # pour broadcast
    # formule interpolation segment
    new_points = (
        points[idx_start] * (1 - alpha_xy)
        + points[idx_end] * alpha_xy
    )
    # on ferme le polygone
    return np.vstack((new_points, new_points[0]))


# on resampler le polygone, maintenant il faut assurer l'ordre et le premier sommet
def normalize_polygon(points):
    # divise en coordonnées
    x = points[:, 0]
    y = points[:, 1]
    # pour calcul de l'aire signée
    produit_1 = x[:-1] * y[1:]
    produit_2 = x[1:] * y[:-1]
    # aire signée
    A = 0.5 * np.sum(produit_1 - produit_2)
    # clockwise
    if A > 0:
        points = points[::-1, :] # anti clockwise
    # ouvre le polygone pour ne pas pousser le faux sommet
    points_open = points[:-1]

    # angles vs origine
    angles = np.abs(np.arctan2(points_open[:, 1], points_open[:, 0]))
    # plus petit est le premier sommet
    atan_idx = np.argmin(angles)

    # le premier sommet est atan_idx trop loin
    # on le roll de -atan_idx pour qu'il soit en 0
    points_ordered = np.roll(points_open,shift=-atan_idx,axis=0)

    # ferme le polygone
    return np.vstack((points_ordered, points_ordered[0]))

# helpers paramètre scheduling
def alpha(tau):
    return 1 - tau * (1 - eps_alpha)


def beta2(tau):
    return eps_beta + tau * (1 - eps_beta)


def f(tau):
    return -(1 - eps_alpha) / alpha(tau)


def g2(tau):
    return (1 - eps_beta) - 2 * f(tau) * beta2(tau)

#scores
def prior_score(x_tau, x_prior, tau):
    return -(x_tau - alpha(tau) * x_prior) / beta2(tau)


def likelihood_score(x_tau, y_obs, sigma_obs):
    return (y_obs - x_tau) / sigma_obs**2


def posterior_score(x_tau, x_prior, sigma_obs, y_obs, tau):
    return (
        prior_score(x_tau, x_prior, tau)
        + (1 - tau) * likelihood_score(x_tau, y_obs, sigma_obs)
    )

# diffusion inverse
# un seul pas
def reverse_step(x_tau, x_prior, y_obs, sigma_obs, tau, dtau):

    score_post = posterior_score(x_tau, x_prior, sigma_obs, y_obs, tau)

    psy = torch.randn_like(x_tau)

    noise_term = (g2(tau) * dtau)**0.5 * psy
    posterior_term = g2(tau) * score_post * dtau
    forward_term = -f(tau) * x_tau * dtau

    x_tau = (x_tau + forward_term + posterior_term + noise_term)

    return x_tau


def forecast_member(member, k, i):
    # member est le x_k|k sous forme [d]
    # fonction pour utiliser farsite
    # on va l'utiliser pour les n_members pour les k periods. une prédiction à chaque fois
    # crée le dossier individuel
    member_dir = (run_root / str(k) / "ensemble" / str(i)).resolve()
    member_dir.mkdir(parents=True, exist_ok=False)
    member_np = member.detach().cpu().numpy().reshape(-1, 2)

    # on retransforme en .shp pour farsite
    member_polygon = Polygon(member_np)
    mb_geo = gpd.GeoDataFrame(
        geometry=[member_polygon],
        crs=crs,
    )

    ignition = member_dir / "state.shp"
    mb_geo.to_file(ignition, index=False)

    # params pour farsite
    landscape = (fire_dir / "1819.lcp").resolve()
    parameters = (fire_dir / str(k) / "para.input").resolve()

    # outputs
    out_dir = member_dir / "out"
    out_dir.mkdir()
    output_prefix = out_dir / "output"

    # à écrire dans le run txt pour farsite
    command = (
        f"{landscape} {parameters} {ignition} "
        f"0 {output_prefix} 2\n"
    )

    run_file = member_dir / "run.txt"
    run_file.write_text(command, encoding="utf-8")
    # run le farsite pour ce shp
    env = os.environ.copy()
    env["PATH"] = str(farsite_dir / "bin") + os.pathsep + env["PATH"]
    env["GDAL_DATA"] = str(farsite_dir / "share" / "gdal")
    env["PROJ_LIB"] = str(farsite_dir / "share" / "proj")
    env["WINDNINJA_DATA"] = str(farsite_dir / "share" / "windninja")
    result = subprocess.run(
        [str(exe), str(run_file)],
        cwd=member_dir,
        env=env,
        capture_output=True,
        text=True,
        errors="replace",
        check=True,
    )

    perim_out_file = out_dir / "output_Perimeters.shp"

    # on récupère la sortie
    perim_out = gpd.read_file(perim_out_file)
    perim_out = perim_out.loc[
        perim_out["Fire_Type"] == "Expanding Fire"
    ]
    # garde que la période entière
    last_row = perim_out.iloc[
        perim_out["Elapsed_Mi"].argmax()
    ]

    # le polygon correspondant
    poly_perim_out =  last_row["geometry"]
    coords_poly_perim_out = poly_perim_out.exterior.coords
    # en numpy forme [N, 2]
    x_out = np.asarray(coords_poly_perim_out)

    # check si le polygon est fermé
    if not np.array_equal(x_out[0], x_out[-1]):
        x_out = np.vstack((x_out, x_out[0]))

    return x_out


# initialization = pertubation de la première observations
x_0 = torch.as_tensor(
    obs[0].reshape(1, -1),
    dtype=torch.float64,
)

# tous les membres ont le même y de départ mais on pertube indépendemment
x_0 = x_0.repeat(n_members, 1)

# pertubation
epsilon = torch.randn_like(x_0)
x_0 = x_0 + sigma_epsilon * epsilon

# on considère que x_0 est un x_k|x_k
x_filt = x_0

# moyenne des contours des prédictions ENSF pour les 30 membres
estimates = {}

# period : [membres, d_k]
ensembles = {0: x_filt.clone()}



for k in periods[:-1]:
    # pour la période k, on prédit k+1 et on corrige k+1
    print(f"Période {k}")

    # run les prédictions FARSITE pour les membres
    predictions = {}

    for i in range(n_members):
        predictions[i] = forecast_member(x_filt[i], k, i)

    # n_max pour resample
    n_max = max(
        [contour.shape[0] for contour in predictions.values()]
        + [obs[k + 1].shape[0]]
    )
    # resample
    predictions_resampled = {
        i: resample_polygon(contour, n_max)
        for i, contour in predictions.items()
    }
    # resample le observé et les prédictions
    obs_resampled = resample_polygon(obs[k + 1], n_max)

    # dict membre : array
    # on a donc nos N trajectoires post FARSITE
    predictions_fixed = {
        i: normalize_polygon(contour)
        for i, contour in predictions_resampled.items()
    }

    obs_fixed = normalize_polygon(obs_resampled)
    # de dict à tenseur [membres, n_max, 2]
    contours = np.stack([
        predictions_fixed[i]
        for i in range(n_members)
    ])
    
    x_prior = torch.as_tensor(
        contours, dtype=torch.float64
    ).reshape(n_members, -1) # reshape pour la forme du papier dans l'odre
    # idem pour y
    y_obs = torch.as_tensor(obs_fixed, dtype=torch.float64).reshape(-1)
    # ajoute le bruit post farsite
    x_prior = (x_prior + dt**0.5 * sigma_farsite * torch.randn_like(x_prior))


    x_tau = (alpha(1.0) * x_prior+ beta2(1.0)**0.5 * torch.randn_like(x_prior)) # initialization de x_tau avec tau = 1

    # diffusion inverse
    for j in range(n_steps):
        tau = 1.0 - j * dtau

        x_tau = reverse_step(
            x_tau,
            x_prior,
            y_obs,
            sigma_obs,
            tau,
            dtau)

    # x_k+1|k+1
    x_filt = x_tau

    # ensemble des pred corrigés par période
    ensembles[k + 1] = x_filt.clone()

    # mean sur les lignes -> mean du contour
    # sous forme coordonnées
    x_est = x_filt.mean(dim=0).reshape(-1, 2)
    estimates[k + 1] = x_est.detach().cpu().numpy().copy()

    np.save(run_root / f"ensemble_{k + 1}.npy",x_filt.detach().cpu().numpy(),)
    np.save(run_root / f"estimate_{k + 1}.npy",estimates[k + 1],)


# %%
# x_filt pour periode 4
pred_corr_4 = np.load(run_root / "estimate_4.npy")
pred_corr_4
print(pred_corr_4)
obs_4 = obs[4]

import plotly.graph_objects as go

fig = go.Figure()

fig.add_trace(go.Scatter(x = pred_corr_4[:,0], y = pred_corr_4[:,1], name = "ENSF"))
fig.add_trace(go.Scatter(x = obs_4[:,0], y = obs_4[:,1], name = "obs"))
fig.update_traces(mode="lines") # relier les sommets
fig.update_yaxes(scaleanchor="x", scaleratio=1)
fig.update_layout(title = "période 4")

