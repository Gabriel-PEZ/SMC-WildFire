# %%
# exemple de 3 trajectoires
import torch
import random
random.seed(42)
x_filt = torch.tensor([[1, 2, 3,4],
                    [0,0,0,0],
                    [-1,-2,-3,-4]], dtype = torch.float)
x_true = torch.tensor([1,0,-1,2], dtype=torch.float)
#randn renvoie du flottant
def farsite(x):
    return 2*x

# eq 5
def pred(x_filt, dt, sigma_sde = 1, farsite = farsite):
    w = torch.randn_like(x_filt)
    return x_filt + farsite(x_filt)*dt + (dt**(1/2))*sigma_sde*w

for i in range(4):
    period = i+1
    print("period ", period)
    x_filt = pred(x_filt, 0.05, 0.5)
    eta = torch.randn_like(x_true)
    y_obs = 0.25*x_true 
pred(x_filt, 0.05, 0.5)
# %%

# %% Chargement des observations reelles : feu 1819
from pathlib import Path
import geopandas as gpd
import numpy as np

fire_dir = Path(r"C:\Users\juliu\OneDrive\Bureau\MVA\SMS\ENSF") / "1819"

periods = [i for i in range(14)]
obs = {}
for i in range(len(periods)):
    obs_k =  gpd.read_file(fire_dir/str(periods[i])/"fire_boundary.shp")
    polygon_k = obs_k["geometry"][0]
    obs_k_coords = np.asarray(polygon_k.exterior.coords)
    obs[i] = obs_k_coords

# chargement des états initiaux

x_0 = torch.as_tensor(obs[0].reshape(1,-1), dtype=torch.float64)
x_0 = x_0.repeat(30,1)
epsilon = torch.randn(x_0.shape)
sigma_epsilon = 0.1
x_0 = x_0 + sigma_epsilon*epsilon
x_filt = x_0
from shapely.geometry import Polygon
polygons = []
for i in range(x_filt.shape[0]):
    member = x_filt[i]
    member_np = member.numpy().reshape(103, 2)
    member_polygon = Polygon(member_np)
    mb_geo = gpd.GeoDataFrame(geometry=[member_polygon])
    member_dir = fire_dir / "0" / "ensemble" / str(i)
    member_dir.mkdir(parents=True, exist_ok=True)
    mb_geo.to_file(member_dir / "state.shp")
    polygons.append(member_polygon)

#%%
member_dir = (fire_dir / "0" / "ensemble" / "0").resolve()

landscape = (fire_dir / "1819.lcp").resolve()
parameters = (fire_dir / "0" / "para.input").resolve()
ignition = member_dir / "state.shp"

out_dir = member_dir / "out"
out_dir.mkdir(parents=True, exist_ok=True)
output_prefix = out_dir / "output"
command = f"{landscape} {parameters} {ignition} 0 {output_prefix} 0\n"
run_file = member_dir / "run.txt"
run_file.write_text(command, encoding="utf-8")

# %%
import subprocess

exe = fire_dir.parent / "src" / "TestFARSITE.exe" #éxécutable

result = subprocess.run(
    [str(exe), str(run_file)], # on donne le fichier de param du membre 0
    capture_output=True,
    text=True,
    errors="replace",
)
# %%
perim_out_file = out_dir / "output_Perimeters.shp"
perim_out = gpd.read_file(perim_out_file)
poly_perim_out = perim_out.iloc[perim_out["Elapsed_Mi"].argmax(),:]["geometry"]
coords_poly_perim_out = poly_perim_out.coords
x_out = np.asarray(coords_poly_perim_out)
x_out.shape
# %%
predictions = {}
for i in range(30):
    member_dir = (fire_dir / "0" / "ensemble" / str(i)).resolve()

    landscape = (fire_dir / "1819.lcp").resolve()
    parameters = (fire_dir / "0" / "para.input").resolve()
    ignition = member_dir / "state.shp"

    out_dir = member_dir / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    output_prefix = out_dir / "output"
    command = f"{landscape} {parameters} {ignition} 0 {output_prefix} 0\n"
    run_file = member_dir / "run.txt"
    run_file.write_text(command, encoding="utf-8")
    exe = fire_dir.parent / "src" / "TestFARSITE.exe" #éxécutable

    result = subprocess.run(
        [str(exe), str(run_file)], # on donne le fichier de param du membre 0
        capture_output=True,
        text=True,
        errors="replace",
    )
    perim_out_file = out_dir / "output_Perimeters.shp"
    perim_out = gpd.read_file(perim_out_file)
    poly_perim_out = perim_out.iloc[perim_out["Elapsed_Mi"].argmax(),:]["geometry"]
    coords_poly_perim_out = poly_perim_out.coords
    x_out = np.asarray(coords_poly_perim_out)
    predictions[i] = x_out
# %%
#reinterpolation
n_max = max([contour.shape[0] for contour in predictions.values()]+[obs[1].shape[0]])
pred_0 = predictions[0] # contient déjà le point de départ
pred_0_shift = pred_0[1:]
dist = pred_0[:-1] - pred_0_shift

dist_L2 = np.linalg.norm(dist, axis = 1)
dist_L2_cumul = dist_L2.cumsum(axis = 0)
dist_L2_cumul = np.concatenate(([0.0], dist_L2.cumsum()))
L = dist_L2.sum()

target_distances = np.linspace(0, L, n_max)

idx_end = np.searchsorted(
    dist_L2_cumul, target_distances[:-1], side="right"
) # indice fin du segment 
idx_start = idx_end - 1 # indice début
# donc on se situe sur #pred_0[idx_start] → pred_0[idx_end]
alpha = (
    (target_distances[:-1] - dist_L2_cumul[idx_start])
    / (dist_L2_cumul[idx_end] - dist_L2_cumul[idx_start])
)
alpha_xy = alpha[:, None]
new_pred_0 = pred_0[idx_start]*(1-alpha_xy) + pred_0[idx_end]*alpha_xy
# %%
def resample_polygon(points,n_target):
    points_shift = points[1:]
    dist = points[:-1] - points_shift
    dist_L2 = np.linalg.norm(dist, axis = 1)
    dist_L2_cumul = dist_L2.cumsum(axis = 0)
    dist_L2_cumul = np.concatenate(([0.0], dist_L2.cumsum()))
    L = dist_L2.sum()

    target_distances = np.linspace(0, L, n_target)

    idx_end = np.searchsorted(
        dist_L2_cumul, target_distances[:-1], side="right"
    ) # indice fin du segment 
    idx_start = idx_end - 1 # indice début
    # donc on se situe sur #pred_0[idx_start] → pred_0[idx_end]
    alpha = (
        (target_distances[:-1] - dist_L2_cumul[idx_start])
        / (dist_L2_cumul[idx_end] - dist_L2_cumul[idx_start])
    )
    alpha_xy = alpha[:, None]
    new_points = points[idx_start]*(1-alpha_xy) + points[idx_end]*alpha_xy
    # il manque la fermeture (le premier point)
    return np.vstack((new_points, new_points[0]))


# %%
predictions_resampled = {i:resample_polygon(contour,n_max) for i,contour in predictions.items()}
obs_resampled = resample_polygon(obs[1], n_max)

def normalize_polygon(points):
    x = points[:, 0]
    y = points[:, 1]

    produit_1 = x[:-1] * y[1:]  
    produit_2 = x[1:] * y[:-1] 
    A = 0.5 * np.sum(produit_1 - produit_2)
    if A>0:
        points = points[::-1,:]
    points_open = points[:-1] 

    angles = np.abs(np.arctan2(points_open[:, 1], points_open[:, 0]))
    atan_idx = np.argmin(angles)
    points_ordered = np.roll(points_open, shift=-atan_idx, axis=0)
    return np.vstack((points_ordered, points_ordered[0]))
normalize_polygon(obs[1])

predictions_fixed = {i:normalize_polygon(contour) for i,contour in predictions_resampled.items()}
obs_fixed = normalize_polygon(obs_resampled)

contours = np.stack([predictions_fixed[i] for i in range(30)])
x_prior = torch.as_tensor(contours,dtype = torch.float64)
x_prior = x_prior.reshape(30, -1)
y_obs = torch.as_tensor(
    obs_fixed, dtype=torch.float64
).reshape(-1)
# %%
sigma_farsite = 1
dt = 0.5

x_prior = x_prior + (dt**(1/2))*sigma_farsite*torch.randn_like(x_prior)
x_prior

eps_alpha = 0.96
eps_beta = 0.03
sigma_obs = 0.5

def alpha(tau):
    return 1 - tau * (1 - eps_alpha)

def beta2(tau):
    return eps_beta + tau * (1 - eps_beta)

def f(tau):
    return -(1 - eps_alpha) / alpha(tau)

def g2(tau):
    return (1 - eps_beta) - 2 * f(tau) * beta2(tau)

tau = 1.0
dtau = 1.0/200.0
x_tau = (
    alpha(tau) * x_prior
    + beta2(tau)**0.5 * torch.randn_like(x_prior)
)


def prior_score(x_tau, x_prior, tau):
    return -(x_tau - alpha(tau)*x_prior)/beta2(tau)

def likelihood_score(x_tau, y_obs, sigma_obs):
    return (y_obs - x_tau)/sigma_obs**2

def posterior_score(x_tau, x_prior, sigma_obs, y_obs, tau):
    return prior_score(x_tau, x_prior, tau) + (1-tau)*likelihood_score(x_tau, y_obs, sigma_obs)

def reverse_step(x_tau = x_tau, x_prior = x_prior, y_obs = y_obs, sigma_obs = sigma_obs, tau = tau, dtau = dtau):
    score_post = posterior_score(x_tau, x_prior, sigma_obs, y_obs, tau)
    psy = torch.randn_like(x_tau)
    noise_term = ((g2(tau)*dtau)**(1/2))*psy
    posterior_term = g2(tau)*score_post*dtau
    forward_term = -f(tau)*x_tau*dtau
    x_tau = x_tau + forward_term + posterior_term + noise_term
    return x_tau


for j in range(200):
    x_tau = reverse_step(
        x_tau, x_prior, y_obs, sigma_obs, tau, dtau
    )
    tau = tau - dtau

x_est = x_tau.mean(dim=0)
x_est.reshape(-1,2)