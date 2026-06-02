//+------------------------------------------------------------------+
//|                                               TestCompileEA.mq5  |
//|                                  Copyright 2026, Antigravity AI  |
//|                                             https://google.com   |
//+------------------------------------------------------------------+
#property copyright "Copyright 2026, Antigravity AI"
#property link      "https://google.com"
#property version   "1.00"

int OnInit()
  {
   Print("OnInit: Test Compile Expert Advisor initialized.");
   return(INIT_SUCCEEDED);
  }

void OnDeinit(const int reason)
  {
   Print("OnDeinit: Test Compile Expert Advisor deinitialized.");
  }

void OnTick()
  {
   Print("OnTick: tick event received.");
  }
//+------------------------------------------------------------------+
