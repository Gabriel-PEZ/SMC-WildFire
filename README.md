# SMC-WildFire

Project for the Hidden Markov Models and Sequential Monte Carlo course at ENSAE Paris (third year).

Python implementation of Sequential Monte Carlo methods for wildfire spread prediction and data assimilation, based on the paper [Fire-EnSF : Wildfire Spread Data Assimilation using Ensemble Score Filter](https://arxiv.org/abs/2510.15954).

We implement and compare three filtering methods :

- Bootstrap Particle Filter (BPF)
- Guided Particle Filter (GPF)
- Ensemble Score Filter (EnSF)

The methods are evaluated on four real wildfires using the FARSITE fire spread simulator. Additional experiments on a synthetic linear Gaussian model use the Kalman filter as an exact reference to study the effect of state dimension and number of particles.

<p align="center">
  <img src="assets/figures/wildfire_1819_overview.gif" alt="Wildfire spread prediction and data assimilation" width="70%">
</p>

<p align="center"><em>Wildfire 1819 over 13 assimilation periods of 12 hours, with 30 particles per filter (seed 0). Aerial imagery : USGS The National Map.</em></p>

## Methodology

The hidden state is the perimeter of a wildfire. FARSITE propagates the perimeter 12 hours forward, and a perimeter observed by satellite is assimilated every 12 hours.

We compare three approaches to data assimilation :

- **Bootstrap Particle Filter (BPF) :** samples particles from the transition model and weights them according to the observation likelihood.
- **Guided Particle Filter (GPF) :** uses a proposal distribution conditioned on the current observation.
- **Ensemble Score Filter (EnSF) :** updates the predicted ensemble through a score-based reverse diffusion process, without importance weights.

FARSITE without data assimilation is used as a baseline.

## Results

### Wildfire experiments

We evaluate the three filters on four wildfires (1819, 2286, 3128 and 3173) using 30 particles and open-source FARSITE.

![Results at the last period for the four wildfires](assets/figures/results_tables.png)

*Last period of each wildfire. Area and IoU show the mean ± population standard deviation over the available runs. Gap is the root mean square distance between the estimated and observed perimeters.*

The high-dimensional nature of the state, ranging from 200 to 18,000 coordinates, leads to severe weight degeneracy in both particle filters.

The bootstrap filter remains close to FARSITE without assimilation. The guided filter benefits from its proposal distribution, whose mean moves each predicted particle two thirds of the way toward the observation. EnSF, which does not rely on importance weights, provides an intermediate correction.

![Final perimeters on the four wildfires](assets/figures/results_perimeters.png)

*Estimated and observed perimeters at the last period of each wildfire, using seed 0 for all three filters.*

![Burned area and IoU at each period](assets/figures/results_metrics.png)

*Burned area and IoU at each period. For wildfires 1819, 2286 and 3128, the thin lines represent individual runs and the thick lines their means. Wildfire 3128 has two runs per method, and wildfire 3173 has one.*

<p align="center">
  <img src="assets/figures/results_variability.png" alt="Burned area at the last period, one dot per run" width="55%">
</p>

*Burned area at the last period, one dot per run. The numbers are the sample standard deviation over the runs, in ha and relative to the mean.*

Additional ablation studies investigate the effect of the number of particles and noise parameters on the filtering performance.

### Linear Gaussian experiments

We also compare the three filters on a synthetic linear Gaussian state-space model, using the Kalman filter as an exact reference.

These experiments investigate the curse of dimensionality, the bias and Monte Carlo variability of the estimators, and their convergence as the number of particles increases.

In low dimension, Bootstrap and Guided PF eventually outperform EnSF as the number of particles increases. In high dimension, particle filters suffer from weight degeneracy for a fixed number of particles, while EnSF avoids weight degeneracy at the cost of a persistent bias in our experiments.

See the [linear Gaussian notebook](notebooks/04_kalman_dimension.ipynb) for the detailed experiments.

## Repository structure

| Directory | Description |
|---|---|
| `src/smc_wildfire/` | Filtering algorithms, diffusion, FARSITE interface, perimeter geometry and evaluation metrics. |
| `data/` | Wildfire data from the original [Fire-EnSF repository](https://github.com/Song-Platelet/Fire-EnSF). The files are described in `data/explications_data.txt`. |
| `notebooks/` | Scientific experiments, visualizations and analysis. |
| `scripts/` | Scripts for running wildfire simulations and ablation studies. |
| `results/` | Saved simulation results. |
| `assets/figures/` | Figures and animations. |

### Notebooks

| Notebook | Description |
|---|---|
| [01 - Wildfire overview](notebooks/01_wildfire_overview.ipynb) | Comparison of the estimated perimeters for a selected wildfire and seed. |
| [02 - Wildfire seeds](notebooks/02_wildfire_seeds.ipynb) | Filtering performance and variability across seeds. |
| [03 - Wildfire ablations](notebooks/03_wildfire_ablations.ipynb) | Sensitivity to experimental parameters. |
| [04 - Kalman dimension](notebooks/04_kalman_dimension.ipynb) | Linear Gaussian experiments and curse of dimensionality. |

## Installation and usage

The project uses Python 3.13 and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/Gabriel-PEZ/SMC-WildFire.git
cd SMC-WildFire
uv sync
```

The four notebooks can be executed directly without installing FARSITE. All wildfire and ablation results required by the notebooks are provided in the repository.

### Installing FARSITE

The following build instructions for [open-source FARSITE](https://github.com/mbedward/farsite) apply to Linux and WSL on Windows. FARSITE is required to run new wildfire simulations.

On Ubuntu, install the build tools :

```bash
sudo apt update
sudo apt install build-essential git
```

Clone FARSITE in a separate directory and check out the following commit :

```bash
git clone https://github.com/mbedward/farsite.git
cd farsite
git checkout --detach 4537d60ab013fa91d0b49d8efb385ffb1b3ddd13
```

For compatibility with recent GCC versions, replace the following condition in `src/Farsite5.cpp` :

```cpp
if (perimeter1[NumFire] && perimeter1[NumFire] > 0)
```

with :

```cpp
if (perimeter1[NumFire] != nullptr)
```

Compile FARSITE and configure the executable :

```bash
cd src
make
export SMC_WILDFIRE_FARSITE="$PWD/TestFARSITE"
```

When working under WSL with a shared Windows checkout, use a separate Linux virtual environment. From the root of SMC-WildFire, set the following variable before running `uv sync` and keep it set when using `uv run` :

```bash
export UV_PROJECT_ENVIRONMENT="$HOME/.venvs/smc-wildfire"
uv sync
```

### Running experiments

From the root of SMC-WildFire :

```bash
uv run python scripts/run_wildfire.py --fire 1819 --seeds 30
uv run python scripts/run_wildfire.py --fire 3173 --seeds 1
uv run python scripts/run_ablations.py
```

The default number of particles is 30. The default number of seeds is 30 for wildfires 1819 and 2286, 2 for wildfire 3128, and 1 for wildfire 3173.

Use `--particles` to change the number of particles and `--workers` to control parallel execution.

The reference wildfire experiments use the following parameters :

| Parameter | Value |
|---|---:|
| Observation coefficient (`C`) | 1 |
| Observation noise standard deviation (`std_obs`) | 0.5 |
| State noise standard deviation (`std_state`) | sqrt(0.5) |
| Initial noise standard deviation (`std_init`) | 0.1 |
| EnSF diffusion steps (`num_steps`) | 200 |
| EnSF epsilon alpha (`eps_a`) | 0.96 |
| EnSF epsilon beta (`eps_b`) | 0.03 |

Wildfire results are stored in `results/<fire>/`, and ablation results in `results/ablations/1819/`.

Existing results are reused by the scripts, including successful runs obtained with replacement seeds. Failed wildfire simulations are retried using seed offsets of 100 and 200, with a maximum of 100 base seeds.

Cache lookup assumes the saved files use the documented settings. To run experiments with different model parameters, input data or FARSITE builds, use a separate checkout with a fresh results directory.

The simulations are computationally expensive. On a laptop with 8 cores, 30 seeds of the three filters take approximately 3.5 hours for wildfire 1819. A single seed takes between 6.5 and 7 hours for wildfires 3128 and 3173.
