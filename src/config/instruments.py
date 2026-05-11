from src.core.contracts.spec import InstrumentSpec, AssetClass

# Phase 12: Instrument Configurations
GOLD_SPEC = InstrumentSpec(
    symbol="XAUUSD",
    asset_class=AssetClass.CFD,
    venue="Exness",
    tick_size=0.01,
    point_value=1.0,
    contract_size=100.0,
    min_lot=0.01,
    lot_step=0.01,
    base_currency="USD",
    leverage_max=500,
    commission_per_lot=7.0,
    spread_base=0.15,
    swap_long=-5.0,
    swap_short=-2.0,
    trading_hours={"mon": ["00:00-23:59"], "tue": ["00:00-23:59"], "wed": ["00:00-23:59"], "thu": ["00:00-23:59"], "fri": ["00:00-23:59"]}
)

SPX_SPEC = InstrumentSpec(
    symbol="SPX500",
    asset_class=AssetClass.CFD,
    venue="Exness",
    tick_size=0.1,
    point_value=1.0,
    contract_size=10.0,
    min_lot=0.1,
    lot_step=0.1,
    base_currency="USD",
    leverage_max=200,
    commission_per_lot=0.0,
    spread_base=0.5,
    swap_long=-3.0,
    swap_short=-1.5,
    trading_hours={"mon": ["00:00-23:59"], "tue": ["00:00-23:59"], "wed": ["00:00-23:59"], "thu": ["00:00-23:59"], "fri": ["00:00-23:59"]}
)

AAPL_SPEC = InstrumentSpec(
    symbol="AAPL",
    asset_class=AssetClass.STOCK,
    venue="Nasdaq",
    tick_size=0.01,
    point_value=1.0,
    contract_size=1.0,
    min_lot=1.0,
    lot_step=1.0,
    base_currency="USD",
    leverage_max=5,
    commission_per_lot=0.02,
    spread_base=0.05,
    swap_long=-1.0,
    swap_short=0.0,
    dividend_yield=0.005,
    trading_hours={"mon": ["14:30-21:00"], "tue": ["14:30-21:00"], "wed": ["14:30-21:00"], "thu": ["14:30-21:00"], "fri": ["14:30-21:00"]}
)
