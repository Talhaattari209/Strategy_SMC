import yaml
from typing import Any, Dict
from pydantic import BaseModel

class SessionConfig(BaseModel):
    name: str
    start: str  # HH:MM
    end: str    # HH:MM
    timezone: str = "UTC"

class RiskConfig(BaseModel):
    max_exposure: float = 0.02
    max_open_trades: int = 5
    cooldown_period_bars: int = 10

class StrategyConfig(BaseModel):
    min_rr: float = 2.0
    displacement_threshold: float = 1.5
    sweep_threshold_pips: float = 5.0

class AppConfig(BaseModel):
    sessions: Dict[str, SessionConfig]
    risk: RiskConfig
    strategy: StrategyConfig
    ml_enabled: bool = False
    rl_enabled: bool = False

def load_config(path: str) -> AppConfig:
    with open(path, 'r') as f:
        data = yaml.safe_load(f)
    return AppConfig(**data)
