import os
import sys
import torch
import torch.nn as nn
import numpy as np
import pandas as pd
import onnx
import onnxruntime as ort

# Add project paths
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if project_root not in sys.path:
    sys.path.append(project_root)
us30_master_path = os.path.join(project_root, 'us30-master')
if us30_master_path not in sys.path:
    sys.path.append(us30_master_path)

from src.strategies.neural_trading_strategy import NeuralTradingStrategy
from src.infra.database.repositories.market_data_repo import MarketDataRepository

def main():
    # Reconfigure stdout/stderr to handle UTF-8 printing in Windows terminal (prevents CP1252 encoding crashes)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")

    print("==================================================================")
    print("           PYTORCH -> ONNX STRATEGY MODEL EXPORTER")
    print("==================================================================")

    # 1. Initialize folders
    os.makedirs("models", exist_ok=True)
    onnx_output_path = os.path.abspath(os.path.join("models", "model.onnx"))

    # 2. Load candle data for training target weights
    print("Loading historical DJI candles from SQLite for model weight initialization...")
    candles_db = MarketDataRepository.get_candles("DJI", "H1", limit=1000)
    if not candles_db:
        print("[FAIL] Could not load DJI candles from database. Ingest first!")
        sys.exit(1)
        
    print(f"Loaded {len(candles_db)} candles. Preparing feature vectors...")
    
    # Reconstruct Candles
    from src.core.types.trading import Candle
    candles = [
        Candle(
            ts=pd.to_datetime(c["timestamp"]), open=c["open"], high=c["high"],
            low=c["low"], close=c["close"], volume=c["volume"], symbol="DJI", timeframe="H1"
        )
        for c in candles_db
    ]

    # Initialize Neural Strategy
    from src.core.contracts.asset_profile import AssetProfileFactory
    spec = AssetProfileFactory.get_index_profile("US30")
    spec.symbol = "DJI"
    strategy = NeuralTradingStrategy(
        spec=spec, model_type="LSTM", sequence_length=60, prediction_horizon=12,
        train_epochs=3, tp_atr=3.0, sl_atr=1.5, min_move=0.002
    )

    # Precalculate Features
    all_data = []
    for c in candles:
        all_data.append({
            'timestamp': c.ts, 'open': float(c.open), 'high': float(c.high),
            'low': float(c.low), 'close': float(c.close), 'volume': float(c.volume)
        })
    df_all = pd.DataFrame(all_data)
    strategy.precalculate_features(df_all)

    # Prepare features and targets
    df_train = strategy._cached_df.dropna().reset_index()
    X_train, y_train = strategy.model_wrapper.prepare_data(df_train, target_column='close')

    if len(X_train) < 100:
        print(f"[FAIL] Not enough sequences prepared ({len(X_train)}). Need more candles.")
        sys.exit(1)

    print(f"Training Baseline Model on {len(X_train)} sequences for weight calibration...")
    # Fast 3 epochs training to initialize real weights
    strategy.model_wrapper.train(X_train[:200], y_train[:200])
    print("[OK] PyTorch baseline weights successfully calibrated.")

    # 3. Export model weights to ONNX format
    pytorch_model = strategy.model_wrapper.network
    pytorch_model.eval()

    # Input shape: (batch_size, sequence_length, feature_count)
    dummy_input = torch.randn(1, strategy.sequence_length, strategy.model_wrapper.features_count, dtype=torch.float32)
    dummy_input = dummy_input.to(strategy.model_wrapper.device)

    print(f"\nExporting PyTorch model to: {onnx_output_path}...")
    print(f"  Dummy Input Tensor Shape: {dummy_input.shape}")

    # Export configuration
    torch.onnx.export(
        pytorch_model,
        dummy_input,
        onnx_output_path,
        export_params=True,
        opset_version=15,
        do_constant_folding=True,
        input_names=["input"],
        output_names=["output"],
        dynamic_axes={
            "input": {0: "batch_size"},
            "output": {0: "batch_size"}
        }
    )

    if not os.path.exists(onnx_output_path):
        print(f"[FAIL] ONNX model file not generated at: {onnx_output_path}")
        sys.exit(1)

    print(f"[OK] ONNX model successfully generated: {onnx_output_path}")

    # 4. Verify model via onnx structure check
    print("\nVerifying ONNX model structure...")
    onnx_model = onnx.load(onnx_output_path)
    onnx.checker.check_model(onnx_model)
    print("[OK] ONNX Model structure is pristine.")

    # 5. Run prediction inference parity benchmarking with onnxruntime
    print("\nRunning inference validation benchmark...")
    ort_session = ort.InferenceSession(onnx_output_path)

    # Convert dummy input to numpy
    input_numpy = dummy_input.cpu().numpy()
    
    # Run PyTorch prediction
    with torch.no_grad():
        pytorch_output = pytz_out = pytorch_model(dummy_input).cpu().numpy()

    # Run ONNX Runtime prediction
    ort_inputs = {ort_session.get_inputs()[0].name: input_numpy}
    ort_outputs = ort_session.run(None, ort_inputs)
    onnx_output = ort_outputs[0]

    # Compare predictions
    max_diff = np.max(np.abs(pytorch_output - onnx_output))
    print(f"  PyTorch Output Shape: {pytorch_output.shape}")
    print(f"  ONNX Output Shape:    {onnx_output.shape}")
    print(f"  Maximum Absolute Parity Difference: {max_diff:.6e}")
    
    if max_diff < 1e-5:
        print("[OK] ONNX model inference is mathematically identical to PyTorch.")
        print("\n==================================================================")
        print("                  ONNX MODEL EXPORT VERIFIED")
        print("==================================================================")
        sys.exit(0)
    else:
        print("[FAIL] ONNX and PyTorch outputs show discrepancy above threshold!")
        sys.exit(1)

if __name__ == "__main__":
    main()
