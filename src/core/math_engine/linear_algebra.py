"""
Linear Algebra Utilities: PCA, OLS, and safe matrix operations.

Provides:
  - PCAReducer  : dimensionality reduction for the 17-feature SMC vector → top components
  - OLSRegression: ordinary least-squares predictor used by TechnicalFamaFrench
  - MatrixOps   : numerically stable matrix inverse and Gram-Schmidt orthogonalisation

Integration:
  - Feature extractor calls `PCAReducer.fit(train_features).transform(features)`
    to produce the compressed 10-component vector fed to the RandomForest meta-model.
  - `OLSRegression` is the backbone of `TechnicalFamaFrench.estimate_factors()`.
"""
import numpy as np
from typing import Optional


class PCAReducer:
    """
    Numerically stable PCA via eigen-decomposition of the covariance matrix.

    Usage:
        pca = PCAReducer(variance_threshold=0.95)
        pca.fit(X_train)           # Determine number of components on training data
        X_reduced = pca.transform(X_test)
    """
    def __init__(self, variance_threshold: float = 0.95):
        self.threshold = variance_threshold
        self.components: Optional[np.ndarray] = None
        self.mean: Optional[np.ndarray] = None
        self.n_components_: int = 0
        self.explained_variance_ratio_: Optional[np.ndarray] = None

    def fit(self, X: np.ndarray) -> "PCAReducer":
        """
        Fit PCA on training data X of shape (n_samples, n_features).
        """
        X = np.asarray(X, dtype=float)
        self.mean = np.mean(X, axis=0)
        X_centered = X - self.mean

        cov = np.cov(X_centered, rowvar=False)
        eigenvalues, eigenvectors = np.linalg.eigh(cov)

        # Sort descending
        idx = np.argsort(eigenvalues)[::-1]
        eigenvalues = eigenvalues[idx]
        eigenvectors = eigenvectors[:, idx]

        # Retain components that explain >= threshold of variance
        total_var = np.sum(eigenvalues)
        cumulative = np.cumsum(eigenvalues) / (total_var + 1e-12)
        k = int(np.argmax(cumulative >= self.threshold)) + 1
        k = max(1, min(k, X.shape[1]))

        self.components = eigenvectors[:, :k]
        self.n_components_ = k
        self.explained_variance_ratio_ = (eigenvalues[:k] / (total_var + 1e-12)).tolist()
        return self

    def transform(self, X: np.ndarray) -> np.ndarray:
        """Project X onto the fitted principal components."""
        if self.components is None or self.mean is None:
            raise RuntimeError("Call fit() before transform().")
        return (np.asarray(X, dtype=float) - self.mean) @ self.components

    def fit_transform(self, X: np.ndarray) -> np.ndarray:
        return self.fit(X).transform(X)


class OLSRegression:
    """
    Ordinary Least Squares regression using the Moore-Penrose pseudo-inverse.
    Includes an intercept term automatically.
    """
    def __init__(self):
        self.beta: Optional[np.ndarray] = None  # [intercept, beta_1, ..., beta_p]

    def fit(self, X: np.ndarray, y: np.ndarray) -> "OLSRegression":
        """
        Fit model on (n_samples, n_features) design matrix X and target y.
        """
        X = np.asarray(X, dtype=float)
        y = np.asarray(y, dtype=float)
        X_design = np.column_stack([np.ones(X.shape[0]), X])
        self.beta = np.linalg.pinv(X_design.T @ X_design) @ X_design.T @ y
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        if self.beta is None:
            raise RuntimeError("Call fit() before predict().")
        X = np.asarray(X, dtype=float)
        X_design = np.column_stack([np.ones(X.shape[0]), X])
        return X_design @ self.beta

    @property
    def intercept_(self) -> float:
        return float(self.beta[0]) if self.beta is not None else 0.0

    @property
    def coef_(self) -> np.ndarray:
        return self.beta[1:] if self.beta is not None else np.array([])


class MatrixOps:
    """
    Numerically stable matrix operations for quant modelling.
    """
    @staticmethod
    def safe_inverse(A: np.ndarray) -> np.ndarray:
        """
        Attempt Cholesky-based inverse (fast, stable for PD matrices).
        Falls back to Moore-Penrose pseudo-inverse for near-singular inputs.
        """
        try:
            L = np.linalg.cholesky(A)
            L_inv = np.linalg.inv(L)
            return L_inv.T @ L_inv
        except np.linalg.LinAlgError:
            return np.linalg.pinv(A)

    @staticmethod
    def orthogonalize(A: np.ndarray) -> np.ndarray:
        """QR-based orthogonalisation (Gram-Schmidt)."""
        Q, _ = np.linalg.qr(A)
        return Q

    @staticmethod
    def correlation_matrix(X: np.ndarray) -> np.ndarray:
        """Return the correlation matrix of a feature matrix X."""
        X = np.asarray(X, dtype=float)
        std = np.std(X, axis=0)
        std[std == 0] = 1.0
        X_norm = (X - np.mean(X, axis=0)) / std
        return (X_norm.T @ X_norm) / max(X.shape[0] - 1, 1)
