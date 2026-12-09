# SMC-WildFire

Project for the Hidden Markov Models and Sequential Monte Carlo course at ENSAE Paris (third year).

Python implementation of Sequential Monte Carlo methods for wildfire propagation tracking and data assimilation, including particle filtering and diffusion-based ensemble filtering (EnSF).

It is based on the paper [Fire-EnSF: Wildfire Spread Data Assimilation using Ensemble Score Filter](https://arxiv.org/abs/2510.15954). The hidden state is the perimeter of a wildfire: the simulator FARSITE moves it 12 hours forward, and a perimeter observed by satellite comes in every 12 hours. We implemented the filter of the paper (EnSF) and compared it with a bootstrap particle filter and a guided particle filter, on four real wildfires and on a linear Gaussian model where the exact filter is known.

<p align="center">
  <img src="figures/observed_perimeters_1819.png" alt="The 14 observed perimeters of wildfire 1819" width="45%">
</p>

<p align="center"><em>The 14 observed perimeters of wildfire 1819, one every 12 hours, lighter for the earlier ones.</em></p>

![Wildfire 1819 at four periods: observation, FARSITE alone and the three filters](figures/wildfire_1819_periods.png)

*Wildfire 1819 at four periods (one period is 12 hours): observation, FARSITE alone and the three filters. BPF is the bootstrap particle filter, GPF the guided one.*

## Contents

| Folder | Content |
|---|---|
| `src/smc_wildfire/` | EnSF (`ensf.py`, `diffusion.py`), the two particle filters (`smc_filters.py`), the calls to FARSITE (`farsite.py`, `forecast.py`) and the handling of the perimeters (`geometry.py`, `data.py`). |
| `data/` | The four wildfires of the paper (1819, 2286, 3128, 3173), copied from [its repository](https://github.com/Song-Platelet/Fire-EnSF). The files are described in `data/explications_data.txt`. |
| `notebooks/` | Reference notebooks for [wildfire overviews](notebooks/01_wildfire_overview.ipynb), [seed comparisons](notebooks/02_wildfire_seeds.ipynb), [ablations](notebooks/03_wildfire_ablations.ipynb), and the [linear Gaussian model](notebooks/04_kalman_dimension.ipynb). The wildfire analyses read saved results for the selected backend. |
| `external/firebehavior/` | FARSITE for Windows. |
| `scripts/run_wildfire.py` | Runs the filters for the four wildfires with the FARSITE backend for the current platform. |
| `scripts/run_ablations.py` | Runs the wildfire 1819 ablations and saves the results in `results/ablations/<backend>/1819/`. |
| `sandbox_jules/`, `sandbox_gabriel/` | Experimental scripts and notebooks. |


## Running the code

The project uses Python 3.13 and [uv](https://docs.astral.sh/uv/):

```bash
uv sync
```

`pip install -e .` works too.

The filters call FARSITE once per particle and per period:

- on Windows, the program in `external/firebehavior/` is used and there is nothing to install;
- on macOS or Linux, build the open-source FARSITE that the paper uses ([mbedward/farsite](https://github.com/mbedward/farsite), folder `src`) and give the path of its binary:

```bash
export SMC_WILDFIRE_FARSITE=/path/to/TestFARSITE
```

Run an experiment with one of these commands.

```bash
uv run python scripts/run_wildfire.py --fire 1819 --seeds 30
uv run python scripts/run_wildfire.py --fire 3173 --seeds 1
```

The default seed counts are 30 for fires 1819 and 2286 and 1 for fires 3128 and 3173. Use `--particles` to change the default of 30 and `--workers` to set the pool size. The maximum is 100 base seeds because retries use offsets of 100 and 200.

The historical filter settings are `C = 1`, `std_obs = 0.5`, `std_state = sqrt(0.5)`, and `std_init = 0.1`. EnSF uses 200 diffusion steps, `eps_a = 0.96`, and `eps_b = 0.03`.

The script reads and writes `results/windows_farsite/<fire>/` on Windows and `results/open_farsite/<fire>/` on Linux/macOS. It reuses the saved result for the requested method and particle count if the base seed or either replacement seed has a pickle. Notebook-only seed 2003 is outside this CLI.

Cache lookup assumes the saved files in each directory use the documented settings and backend. The exact FARSITE builds used for the historical runs are undocumented, and different builds can produce different perimeters. Run changed settings, input data, or FARSITE builds in a separate checkout with a fresh results directory.

The runs are long. On a laptop with 8 cores, 30 seeds of the three filters take about 3.5 hours on wildfire 1819, and a single seed takes between 6.5 and 7 hours on wildfire 3128 or 3173. The saved runs are in the repository, so the wildfire and ablation notebooks can be re-executed without FARSITE.

## Results

IoU between the estimated and the observed burned area at the last observation, with the settings of the paper (30 particles) and the open-source FARSITE. Mean over the runs for 1819 and 2286, one run for 3128 and 3173.

![Results at the last period for the four wildfires](figures/results_tables.png)

*Last period of each wildfire, mean ± standard deviation over the runs. Gap is the root mean square distance between the estimated and the observed perimeters.*

The effective sample size of the two particle filters is 1 at every update: with 30 particles all the weight goes to one of them. The state has between 200 and 18,000 coordinates. The bootstrap filter stays with FARSITE alone. The guided filter is corrected by its proposal, which moves each particle two thirds of the way to the observation. EnSF has no weights and ends in between.

![Final perimeters on the four wildfires](figures/results_perimeters.png)

*Estimates at the last period on the four wildfires.*

![Burned area and IoU at each period](figures/results_metrics.png)

*Burned area and IoU at each period. For 1819 and 2286 the thin lines are the runs and the thick line is their mean; 3128 and 3173 have one run.*

<img src="figures/results_variability.png" alt="Burned area at the last period, one dot per run" width="55%">

*Burned area at the last period, one dot per run. The numbers are the standard deviation over the runs, in ha and relative to the mean.*
