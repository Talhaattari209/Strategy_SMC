import os
import sys
import subprocess
import getpass

def main():
    print("==================================================================")
    print("      METATRADER 5 & METAEDITOR CLI AUTOMATION DISCOVERY")
    print("==================================================================")

    # 1. Resolve paths to search
    user_name = getpass.getuser()
    search_dirs = [
        r"C:\Program Files\MetaTrader 5",
        rf"C:\Users\{user_name}\AppData\Roaming\MetaQuotes\Terminal",
        r"C:\Program Files\MetaTrader 5 IC Markets",
        r"C:\Program Files\MetaTrader 5 OANDA",
        r"C:\Program Files\FTMO Global Markets MT5 Terminal"
    ]
    
    metaeditor_path = None
    terminal_path = None

    for directory in search_dirs:
        if not os.path.exists(directory):
            continue
            
        print(f"Scanning directory: {directory}")
        for root, dirs, files in os.walk(directory):
            for file in files:
                f_upper = file.upper()
                if "METAEDITOR64.EXE" in f_upper or "METAEDITOR.EXE" in f_upper:
                    metaeditor_path = os.path.join(root, file)
                    print(f"  FOUND MetaEditor: {metaeditor_path}")
                elif "TERMINAL64.EXE" in f_upper or "TERMINAL.EXE" in f_upper:
                    terminal_path = os.path.join(root, file)
                    print(f"  FOUND Terminal: {terminal_path}")
                    
            if metaeditor_path and terminal_path:
                break
        if metaeditor_path and terminal_path:
            break

    if not metaeditor_path:
        print("[FAIL] MetaEditor executable not found in searched directories.")
        sys.exit(1)

    print(f"\n[OK] MetaEditor verified: {metaeditor_path}")
    if terminal_path:
        print(f"[OK] Terminal verified: {terminal_path}")

    # Create logs and sandbox directories if not exist
    os.makedirs("logs", exist_ok=True)
    os.makedirs("sandbox", exist_ok=True)

    # 2. Verify command-line execution (metaeditor64.exe /?)
    print("\nExecuting help command verification (metaeditor /?)...")
    probe_log_path = os.path.abspath(os.path.join("logs", "metaeditor_probe.log"))
    
    try:
        # Note: MetaEditor command line may open a window or exit immediately.
        # Run help option with timeout.
        process = subprocess.run(
            [metaeditor_path, "/?"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=5
        )
        stdout_txt = process.stdout
        stderr_txt = process.stderr
        return_code = process.returncode
    except subprocess.TimeoutExpired as e:
        stdout_txt = e.stdout if e.stdout else ""
        stderr_txt = e.stderr if e.stderr else ""
        return_code = 0  # Timeout is common for GUI apps that don't auto-close

    with open(probe_log_path, "w", encoding="utf-8") as f:
        f.write(f"MetaEditor Executable: {metaeditor_path}\n")
        f.write(f"Return Code: {return_code}\n")
        f.write("--- STDOUT ---\n")
        f.write(stdout_txt + "\n")
        f.write("--- STDERR ---\n")
        f.write(stderr_txt + "\n")

    print(f"[OK] Help probe logs saved to: {probe_log_path}")

    # 3. Test compilation
    ea_path = os.path.abspath(os.path.join("sandbox", "TestCompileEA.mq5"))
    ex5_path = os.path.abspath(os.path.join("sandbox", "TestCompileEA.ex5"))
    compile_log_path = os.path.abspath(os.path.join("logs", "compile_test.log"))

    # Cleanup old EX5 if exists
    if os.path.exists(ex5_path):
        os.remove(ex5_path)

    # Write dummy EA if it doesn't exist
    if not os.path.exists(ea_path):
        print(f"Creating dummy EA at: {ea_path}")
        ea_code = """//+------------------------------------------------------------------+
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
"""
        with open(ea_path, "w", encoding="utf-8") as f:
            f.write(ea_code)

    print(f"\nCompiling Test EA: {ea_path}...")
    # MetaEditor CLI uses /compile:<file_path> /log:<log_path> /inc:<include_path>
    # Note: we need to use absolute paths since MetaEditor is launched from its location
    cmd = [
        metaeditor_path,
        f"/compile:{ea_path}",
        f"/log:{compile_log_path}"
    ]
    
    print(f"Running command: {' '.join(cmd)}")
    try:
        # Run compiler
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=15)
        print(f"Compiler process completed. Return Code: {res.returncode}")
    except Exception as e:
        print(f"[FAIL] Compiler launch exception: {e}")
        sys.exit(1)

    # Check compile output log
    compile_logs_txt = ""
    if os.path.exists(compile_log_path):
        with open(compile_log_path, "r", encoding="utf-16" if os.path.getsize(compile_log_path) > 0 else "utf-8") as f:
            try:
                compile_logs_txt = f.read()
            except Exception:
                # Fallback to standard utf-8
                f.seek(0)
                compile_logs_txt = f.read()
                
        print("\n--- MetaEditor Compiler Logs ---")
        print(compile_logs_txt)
        print("--------------------------------")
    else:
        print(f"[FAIL] Compiler log file not created at: {compile_log_path}")

    # Check for generated EX5
    if os.path.exists(ex5_path):
        print(f"\n[OK] EX5 compilation file successfully generated: {ex5_path}")
        print("\n==================================================================")
        print("                  METAEDITOR AUTOMATION VERIFIED")
        print("==================================================================")
        sys.exit(0)
    else:
        print(f"\n[FAIL] EX5 file not generated. Compilation failed.")
        sys.exit(1)

if __name__ == "__main__":
    main()
