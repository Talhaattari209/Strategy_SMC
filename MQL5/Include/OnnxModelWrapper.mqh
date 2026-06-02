//+------------------------------------------------------------------+
//|                                            OnnxModelWrapper.mqh  |
//|                                  Copyright 2026, Antigravity AI  |
//|                                             https://google.com   |
//+------------------------------------------------------------------+
#property copyright "Copyright 2026, Antigravity AI"
#property link      "https://google.com"
#property version   "1.00"

//+------------------------------------------------------------------+
//| Class COnnxModelWrapper                                          |
//| Wraps native MT5 ONNX API calls with shape checking and guards   |
//+------------------------------------------------------------------+
class COnnxModelWrapper
  {
private:
   long              m_onnx_handle;       // Native ONNX handle
   ulong             m_input_shape[3];    // [batch_size, sequence_length, feature_count]
   ulong             m_output_shape[2];   // [batch_size, prediction_horizon]
   
   uint              m_seq_len;           // 60 sequences
   uint              m_feat_count;        // 74 features
   uint              m_horizon;           // 12 outputs

public:
                     COnnxModelWrapper(void);
                    ~COnnxModelWrapper(void);
                    
   bool              Init(string model_path, uint seq_len=60, uint feat_count=74, uint horizon=12);
   bool              Predict(const float &input_data[], float &output_data[]);
   void              Deinit(void);
   
   long              GetHandle(void) const { return(m_onnx_handle); }
  };

//+------------------------------------------------------------------+
//| Constructor                                                      |
//+------------------------------------------------------------------+
COnnxModelWrapper::COnnxModelWrapper(void)
  : m_onnx_handle(INVALID_HANDLE),
    m_seq_len(60),
    m_feat_count(74),
    m_horizon(12)
  {
   ArrayInitialize(m_input_shape, 0);
   ArrayInitialize(m_output_shape, 0);
  }

//+------------------------------------------------------------------+
//| Destructor                                                       |
//+------------------------------------------------------------------+
COnnxModelWrapper::~COnnxModelWrapper(void)
  {
   Deinit();
  }

//+------------------------------------------------------------------+
//| Initialize ONNX session and configure tensor dimensions          |
//+------------------------------------------------------------------+
bool COnnxModelWrapper::Init(string model_path, uint seq_len=60, uint feat_count=74, uint horizon=12)
  {
   m_seq_len = seq_len;
   m_feat_count = feat_count;
   m_horizon = horizon;
   
   // 1. Create native ONNX session handle
   m_onnx_handle = OnnxCreate(model_path, ONNX_DEFAULT);
   if(m_onnx_handle == INVALID_HANDLE)
     {
      PrintFormat("[ONNX Wrapper] Error: Failed to create ONNX session from path '%s'. Error code: %d", model_path, GetLastError());
      return(false);
     }
     
   // 2. Define input tensor shape parameters: [1, sequence_length, feature_count]
   m_input_shape[0] = 1;
   m_input_shape[1] = m_seq_len;
   m_input_shape[2] = m_feat_count;
   
   if(!OnnxSetInputShape(m_onnx_handle, 0, m_input_shape))
     {
      PrintFormat("[ONNX Wrapper] Error: Failed to set input shape [%d, %d, %d]. Error code: %d", 1, m_seq_len, m_feat_count, GetLastError());
      Deinit();
      return(false);
     }
     
   // 3. Define output tensor shape parameters: [1, prediction_horizon]
   m_output_shape[0] = 1;
   m_output_shape[1] = m_horizon;
   
   if(!OnnxSetOutputShape(m_onnx_handle, 0, m_output_shape))
     {
      PrintFormat("[ONNX Wrapper] Error: Failed to set output shape [%d, %d]. Error code: %d", 1, m_horizon, GetLastError());
      Deinit();
      return(false);
     }
     
   PrintFormat("[ONNX Wrapper] Success: Model loaded successfully. Input: [1, %d, %d], Output: [1, %d].", m_seq_len, m_feat_count, m_horizon);
   return(true);
  }

//+------------------------------------------------------------------+
//| Release ONNX handles safely                                      |
//+------------------------------------------------------------------+
void COnnxModelWrapper::Deinit(void)
  {
   if(m_onnx_handle != INVALID_HANDLE)
     {
      OnnxRelease(m_onnx_handle);
      m_onnx_handle = INVALID_HANDLE;
      Print("[ONNX Wrapper] Info: ONNX session successfully released.");
     }
  }

//+------------------------------------------------------------------+
//| Execute inference and populate output values                      |
//+------------------------------------------------------------------+
bool COnnxModelWrapper::Predict(const float &input_data[], float &output_data[])
  {
   if(m_onnx_handle == INVALID_HANDLE)
     {
      Print("[ONNX Wrapper] Error: Predict called but session is not initialized.");
      return(false);
     }
     
   // 1. Verify size of input array matches expected feature mapping: seq_len * feat_count
   uint expected_size = m_seq_len * m_feat_count;
   if(ArraySize(input_data) != (int)expected_size)
     {
      PrintFormat("[ONNX Wrapper] Error: Input array size (%d) does not match expected size (%d).", ArraySize(input_data), expected_size);
      return(false);
     }
     
   // 2. Allocate output size if not done
   if(ArraySize(output_data) != (int)m_horizon)
     {
      ArrayResize(output_data, m_horizon);
     }
     
   // 3. Start timing
   ulong start_time = GetMicrosecondCount();
   
   // 4. Run ONNX Inference Session
   // Note: MT5 OnnxRun signature: OnnxRun(handle, flags, input, output)
   if(!OnnxRun(m_onnx_handle, ONNX_NO_CONVERSION, input_data, output_data))
     {
      PrintFormat("[ONNX Wrapper] Error: OnnxRun inference failed. Error code: %d", GetLastError());
      return(false);
     }
     
   ulong elapsed_time = GetMicrosecondCount() - start_time;
   
   // 5. Apply guards against NaN / Infinite values in prediction outputs
   for(int i=0; i<(int)m_horizon; i++)
     {
      if(!MathIsValidNumber(output_data[i]))
       {
        PrintFormat("[ONNX Wrapper] Warning: Invalid prediction number (NaN/Inf) detected at output index %d. Resetting to 0.0.", i);
        output_data[i] = 0.0f;
       }
     }
     
   // Log prediction latency in debug configurations
   #ifdef ONNX_DEBUG
   PrintFormat("[ONNX Wrapper] Debug: Inference complete. Latency: %.2f ms.", (double)elapsed_time / 1000.0);
   #endif
   
   return(true);
  }
//+------------------------------------------------------------------+
