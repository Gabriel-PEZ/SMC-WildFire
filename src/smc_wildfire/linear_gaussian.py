"""Filters for the linear Gaussian experiments."""

import numpy as np

from .diffusion import reverse_diffusion
from .smc_filters import log_ESS, systematic_resampling


def bpf_filer(Y, num_particles, d, rng_pf, phi, std_obs, std_state, C):
    """
    Bootstrap filter with systematic resampling based on ESS
    """
    T = Y.shape[0]
    log_W = np.zeros((T, num_particles))
    particles = np.zeros((T, num_particles, d))
    log_ESS_hist = np.zeros(T)
    # particle initialization
    particles_0 = rng_pf.standard_normal((num_particles, d))
    # avoid recomputing multiple times
    log_N = np.log(num_particles)

    # propagation i.e. X_1 | X_0
    particles[0] = phi*particles_0 + rng_pf.standard_normal((num_particles, d)) * std_state
    log_w = (-1/(2 * std_obs**2)*(Y[0] - C * particles[0])**2).sum(axis=1)
    max_log_w = np.max(log_w)
    # log-sum-exp with max trick to avoid underflow/overflow and normalize directly in log space
    log_W[0] = log_w - max_log_w - np.log((np.exp(log_w - max_log_w)).sum())

    log_ESS_curr = log_ESS(log_W[0])
    log_ESS_hist[0] = log_ESS_curr
    # systematic resampling if ESS <= N/2
    if log_ESS_curr <= log_N - np.log(2):
        idx_resampling = systematic_resampling(np.exp(log_W[0]), rng_pf, num_particles)
        particles[0] = particles[0][idx_resampling]
        log_W[0] = -log_N

    for t in range(1,T):

        particles[t] = phi*particles[t-1] + rng_pf.standard_normal((num_particles, d)) * std_state
        log_w = log_W[t-1] + (-1/(2 * std_obs**2) * ((Y[t] - C * particles[t])**2).sum(axis=1))
        max_log_w = np.max(log_w)
        log_W[t] = log_w - max_log_w - np.log((np.exp(log_w - max_log_w)).sum())

        log_ESS_curr = log_ESS(log_W[t])
        log_ESS_hist[t] = log_ESS_curr

        # systematic resampling if ESS <= N/2
        if log_ESS_curr <= log_N - np.log(2):
            idx_resampling = systematic_resampling(np.exp(log_W[t]), rng_pf, num_particles)
            particles[t] = particles[t][idx_resampling]
            log_W[t] = -log_N

    return log_W, particles, log_ESS_hist


# add guided filter for the linear model


def gpf_filer(Y, num_particles, d, rng_pf, phi, std_obs, std_state, C):
    """
    Guided particle filter with systematic resampling based on ESS
    """
    T = Y.shape[0]
    log_W = np.zeros((T, num_particles))
    particles = np.zeros((T, num_particles, d))
    log_ESS_hist = np.zeros(T)
    # particle initialization
    particles_0 = rng_pf.standard_normal((num_particles, d))
    # avoid recomputing multiple times
    log_N = np.log(num_particles)

    # propagation i.e. X_1 | X_0
    K = C * std_state**2 / (C**2 * std_state**2 + std_obs**2)
    Sigma_prop = std_state**2 * std_obs**2 / (C**2 * std_state**2 + std_obs**2)
    mu_pred = phi * particles_0
    log_w = (-1/(2 * (std_obs**2 + C**2 * std_state**2)) * (Y[0] - C * mu_pred)**2).sum(axis=1)
    max_log_w = np.max(log_w)
    # log-sum-exp with max trick to avoid underflow/overflow and normalize directly in log space
    log_W[0] = log_w - max_log_w - np.log((np.exp(log_w - max_log_w)).sum())

    log_ESS_curr = log_ESS(log_W[0])
    log_ESS_hist[0] = log_ESS_curr
    # systematic resampling if ESS <= N/2
    if log_ESS_curr <= log_N - np.log(2):
        idx_resampling = systematic_resampling(np.exp(log_W[0]), rng_pf, num_particles)
        mu_pred = mu_pred[idx_resampling]          # resample parents
        log_W[0] = -log_N
    # sample after resampling
    particles[0] = mu_pred + K * (Y[0] - C * mu_pred) + rng_pf.standard_normal((num_particles, d)) * np.sqrt(Sigma_prop)

    for t in range(1,T):

        mu_pred = phi * particles[t-1]
        log_w = log_W[t-1] + (-1/(2 * (std_obs**2 + C**2 * std_state**2)) * ((Y[t] - C * mu_pred)**2).sum(axis=1))
        max_log_w = np.max(log_w)
        log_W[t] = log_w - max_log_w - np.log((np.exp(log_w - max_log_w)).sum())

        log_ESS_curr = log_ESS(log_W[t])
        log_ESS_hist[t] = log_ESS_curr

        # systematic resampling if ESS <= N/2
        if log_ESS_curr <= log_N - np.log(2):
            idx_resampling = systematic_resampling(np.exp(log_W[t]), rng_pf, num_particles)
            mu_pred = mu_pred[idx_resampling]          # resample parents
            log_W[t] = -log_N
        # sample after resampling
        particles[t] = mu_pred + K * (Y[t] - C * mu_pred) + rng_pf.standard_normal((num_particles, d)) * np.sqrt(Sigma_prop)

    return log_W, particles, log_ESS_hist


# add EnSF for the linear model and align with the bpf_filer interface
def ensf_filer(Y, num_particles, d, rng, phi, std_obs, std_state, C,
               num_steps=100, eps_a=0.96, eps_b=0.03):
    T = Y.shape[0]
    particles = np.zeros((T, num_particles, d))
    # X_{1|0} then correction via diffusion
    particles[0] = phi*rng.standard_normal((num_particles, d)) + rng.standard_normal((num_particles, d)) * std_state
    particles[0] = reverse_diffusion(num_steps, Y[0], particles[0], C, std_obs, eps_a, eps_b, rng)
    for t in range(1, T):
        particles[t] = phi*particles[t-1] + rng.standard_normal((num_particles, d)) * std_state
        particles[t] = reverse_diffusion(num_steps, Y[t], particles[t], C, std_obs, eps_a, eps_b, rng)
    # no weights: uniform, ESS = N (returned to keep the same interface)
    log_W = np.full((T, num_particles), -np.log(num_particles))
    log_ESS_hist = np.full(T, np.log(num_particles))
    return log_W, particles, log_ESS_hist


## Kalman
# we only need the mean and variance to describe the Gaussian posterior
# we use Kalman to update the mean and variance


def kalman(Y, phi, C, std_state, std_obs):
    # std_state is the std of X_t
    # std_obs is the std of Y_t
    T, d = Y.shape # time x coords, i.e. 100 x d
    # prior N(0, I)
    m = np.zeros(d)
    P = 1.0
    m_kalman = np.empty_like(Y)
    for t in range(T):
        # mean / var predictions via linear Gaussian model
        # adding two independent Gaussians
        m_pred = phi*m # since noise mean = 0
        P_pred = phi**2 * P + std_state**2 # since they are independent

        # we expect C*m_pred since Y_t = C*X_t + noise
        # and we adjust with the observation
        # K is the correction coefficient from the observation
        # cov(X_t, Y_t) = Var(phi*X_{t-1} + epsilon) + 0 since measurement noise is indep of state and process noise
        # cov(X_t, Y_t) = C*P_pred
        cov = P_pred * C

        # var(Y_t) = Var(C*X_t) + var(eta_t)
        var = C**2 * P_pred + std_obs**2
        K = cov/var # covariance / variance
        m = m_pred + K * (Y[t] - C * m_pred)   # mean update = prediction + correction based on observation
        P = (1 - K * C) * P_pred # variance update = variance - fraction explained by innovation
        m_kalman[t] = m
    return m_kalman # optimal estimate

# Kalman is the target
