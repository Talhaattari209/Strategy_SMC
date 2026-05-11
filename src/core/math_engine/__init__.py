# Math Engine — Quantitative foundations for the SMC platform.
# Provides stochastic processes, time-series models, Bayesian/Markov logic,
# finance models (Kelly, Merton), and linear algebra utilities.
from .stochastic_processes import MonteCarloEngine, GeometricBrownianMotion, OrnsteinUhlenbeck
from .time_series import GARCH11, FourierCycleDetector, ARIMA
from .markov_bayesian import HiddenMarkovModel, BayesianUpdater, DiscreteMarkovChain
from .finance_models import KellyCriterion, MertonJumpDiffusion, ExpectancyCalculator, TechnicalFamaFrench
from .linear_algebra import PCAReducer, OLSRegression, MatrixOps

__all__ = [
    "MonteCarloEngine", "GeometricBrownianMotion", "OrnsteinUhlenbeck",
    "GARCH11", "FourierCycleDetector", "ARIMA",
    "HiddenMarkovModel", "BayesianUpdater", "DiscreteMarkovChain",
    "KellyCriterion", "MertonJumpDiffusion", "ExpectancyCalculator", "TechnicalFamaFrench",
    "PCAReducer", "OLSRegression", "MatrixOps",
]
