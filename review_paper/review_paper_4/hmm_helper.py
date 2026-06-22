import numpy as np
from scipy.stats import multivariate_normal

class GaussianHMM:
    """
    A pure Python/NumPy implementation of a Gaussian Hidden Markov Model
    with full covariance support, mimicking hmmlearn's interface.
    """
    def __init__(self, n_components=3, covariance_type='full', n_iter=20, tol=1e-3, random_state=None):
        self.n_components = n_components
        self.covariance_type = covariance_type
        self.n_iter = n_iter
        self.tol = tol
        self.random_state = random_state
        
        self.pi_ = None  # Initial state distribution (n_components,)
        self.transmat_ = None  # Transition probability matrix (n_components, n_components)
        self.means_ = None  # Means of each state (n_components, n_features)
        self.covars_ = None  # Covariances of each state (n_components, n_features, n_features)
        
    def _init_params(self, X):
        n_samples, n_features = X.shape
        rng = np.random.default_rng(self.random_state)
        
        # Initialize pi uniformly
        self.pi_ = np.ones(self.n_components) / self.n_components
        
        # Initialize transmat as almost identity (high self-transition probability)
        self.transmat_ = np.full((self.n_components, self.n_components), 0.1 / (self.n_components - 1))
        np.fill_diagonal(self.transmat_, 0.9)
        
        # Initialize means using random samples from X
        indices = rng.choice(n_samples, self.n_components, replace=False)
        self.means_ = X[indices].copy()
        
        # Initialize covars to overall covariance of X
        overall_cov = np.cov(X.T)
        if n_features == 1:
            overall_cov = np.atleast_2d(overall_cov)
        self.covars_ = np.array([overall_cov.copy() for _ in range(self.n_components)])
        
    def _pdf(self, X, state):
        n_samples, n_features = X.shape
        mean = self.means_[state]
        cov = self.covars_[state]
        
        # Add regularization to avoid singularity
        reg_cov = cov + np.eye(n_features) * 1e-5
        
        try:
            return multivariate_normal.pdf(X, mean=mean, cov=reg_cov)
        except Exception:
            # Fallback if covariance matrix is still singular
            reg_cov = cov + np.eye(n_features) * 1e-3
            return multivariate_normal.pdf(X, mean=mean, cov=reg_cov)

    def _forward(self, X):
        n_samples, n_features = X.shape
        obs_lik = np.zeros((n_samples, self.n_components))
        for k in range(self.n_components):
            obs_lik[:, k] = self._pdf(X, k)
            
        # Clip observation likelihoods to avoid zeros
        obs_lik = np.clip(obs_lik, 1e-100, None)
        
        alpha = np.zeros((n_samples, self.n_components))
        scale = np.zeros(n_samples)
        
        # Initialization
        alpha[0] = self.pi_ * obs_lik[0]
        scale[0] = np.sum(alpha[0])
        alpha[0] /= scale[0]
        
        # Recursion
        for t in range(1, n_samples):
            alpha[t] = obs_lik[t] * (alpha[t-1] @ self.transmat_)
            scale[t] = np.sum(alpha[t])
            if scale[t] < 1e-100:
                scale[t] = 1e-100
            alpha[t] /= scale[t]
            
        return alpha, scale, obs_lik

    def _backward(self, X, scale, obs_lik):
        n_samples, n_features = X.shape
        beta = np.zeros((n_samples, self.n_components))
        
        # Initialization
        beta[-1] = 1.0 / scale[-1]
        
        # Recursion
        for t in range(n_samples - 2, -1, -1):
            beta[t] = (self.transmat_ @ (obs_lik[t+1] * beta[t+1])) / scale[t]
            
        return beta

    def fit(self, X):
        if X.ndim == 1:
            X = X.reshape(-1, 1)
        n_samples, n_features = X.shape
        
        self._init_params(X)
        
        prev_log_lik = -np.inf
        
        for iteration in range(self.n_iter):
            # E-step
            alpha, scale, obs_lik = self._forward(X)
            beta = self._backward(X, scale, obs_lik)
            
            # Posteriors
            gamma = alpha * beta * scale[:, np.newaxis]
            # Normalize gamma to ensure sum to 1 along states
            gamma = gamma / np.sum(gamma, axis=1, keepdims=True)
            
            # Xi (transitions)
            xi = np.zeros((n_samples - 1, self.n_components, self.n_components))
            for t in range(n_samples - 1):
                numerator = alpha[t][:, np.newaxis] * self.transmat_ * obs_lik[t+1] * beta[t+1]
                denom = np.sum(numerator)
                xi[t] = numerator / (denom + 1e-100)
                
            # M-step
            # Update pi
            self.pi_ = gamma[0] / np.sum(gamma[0])
            
            # Update transmat
            self.transmat_ = np.sum(xi, axis=0) / (np.sum(gamma[:-1], axis=0)[:, np.newaxis] + 1e-100)
            self.transmat_ = self.transmat_ / np.sum(self.transmat_, axis=1, keepdims=True)
            
            # Update means
            for k in range(self.n_components):
                denom = np.sum(gamma[:, k])
                if denom > 1e-5:
                    self.means_[k] = np.sum(gamma[:, k, np.newaxis] * X, axis=0) / denom
                
            # Update covars
            for k in range(self.n_components):
                denom = np.sum(gamma[:, k])
                if denom > 1e-5:
                    diff = X - self.means_[k]
                    cov = (gamma[:, k, np.newaxis, np.newaxis] * (diff[:, :, np.newaxis] @ diff[:, np.newaxis, :])).sum(axis=0) / denom
                    self.covars_[k] = cov
                    
            log_lik = np.sum(np.log(scale))
            if np.abs(log_lik - prev_log_lik) < self.tol:
                break
            prev_log_lik = log_lik
            
        return self

    def predict_proba(self, X):
        """Compute ex-post smoothed probabilities (smoothed algorithm)"""
        if X.ndim == 1:
            X = X.reshape(-1, 1)
        alpha, scale, obs_lik = self._forward(X)
        beta = self._backward(X, scale, obs_lik)
        gamma = alpha * beta * scale[:, np.newaxis]
        gamma = gamma / np.sum(gamma, axis=1, keepdims=True)
        return gamma

    def predict_forward_proba(self, X):
        """Compute ex-ante forward probabilities (forward algorithm)"""
        if X.ndim == 1:
            X = X.reshape(-1, 1)
        alpha, scale, obs_lik = self._forward(X)
        # alpha is normalized forward probabilities alpha_t(i) / sum_j alpha_t(j)
        return alpha

    def predict(self, X):
        """Viterbi algorithm to predict the most likely state sequence"""
        if X.ndim == 1:
            X = X.reshape(-1, 1)
        n_samples, n_features = X.shape
        
        obs_lik = np.zeros((n_samples, self.n_components))
        for k in range(self.n_components):
            obs_lik[:, k] = self._pdf(X, k)
        obs_lik = np.clip(obs_lik, 1e-100, None)
        
        # Viterbi DP
        viterbi = np.zeros((n_samples, self.n_components))
        backpointer = np.zeros((n_samples, self.n_components), dtype=int)
        
        # Log space to prevent underflow
        log_pi = np.log(self.pi_ + 1e-100)
        log_trans = np.log(self.transmat_ + 1e-100)
        log_obs = np.log(obs_lik)
        
        viterbi[0] = log_pi + log_obs[0]
        
        for t in range(1, n_samples):
            for s in range(self.n_components):
                temp = viterbi[t-1] + log_trans[:, s]
                backpointer[t, s] = np.argmax(temp)
                viterbi[t, s] = temp[backpointer[t, s]] + log_obs[t, s]
                
        # Backtracking
        states = np.zeros(n_samples, dtype=int)
        states[-1] = np.argmax(viterbi[-1])
        for t in range(n_samples - 2, -1, -1):
            states[t] = backpointer[t+1, states[t+1]]
            
        return states
