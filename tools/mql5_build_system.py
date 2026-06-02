import os
import sys
import json
import subprocess
import time

def parse_compiler_log(log_path: str) -> list:
    """Parses MetaEditor UTF-16 compiler logs into structured JSON records."""
    errors = []
    if not os.path.exists(log_path):
        return errors
        
    with open(log_path, "r", encoding="utf-16" if os.path.getsize(log_path) > 0 else "utf-8") as f:
        try:
            lines = f.readlines()
        except Exception:
            f.seek(0)
            lines = f.readlines()
            
    for line in lines:
        line = line.strip()
        if not line:
            continue
            
        # MetaEditor log format examples:
        # C:\path\to\file.mq5(45,12) : error 396: undeclared identifier 'foo'
        # C:\path\to\file.mq5(67,8) : warning 112: type conversion loss
        if " : " in line and ("error" in line or "warning" in line):
            parts = line.split(" : ", 1)
            file_and_coords = parts[0].strip()
            msg_part = parts[1].strip()
            
            # Extract line and column if present
            line_num = 0
            col_num = 0
            file_path = file_and_coords
            
            if "(" in file_and_coords and ")" in file_and_coords:
                f_parts = file_and_coords.split("(", 1)
                file_path = f_parts[0].strip()
                coords = f_parts[1].split(")", 1)[0]
                if "," in coords:
                    c_parts = coords.split(",")
                    try:
                        line_num = int(c_parts[0].strip())
                        col_num = int(c_parts[1].strip())
                    except ValueError:
                        pass
                else:
                    try:
                        line_num = int(coords.strip())
                    except ValueError:
                        pass
                        
            severity = "error" if "error" in msg_part.lower() else "warning"
            errors.append({
                "file": file_path,
                "line": line_num,
                "column": col_num,
                "severity": severity,
                "message": msg_part
            })
            
    return errors

def compile_file(metaeditor_path: str, source_path: str, build_log_path: str) -> bool:
    """Executes MetaEditor compilation on a specific MQL5 file."""
    if os.path.exists(build_log_path):
        os.remove(build_log_path)
        
    cmd = [
        metaeditor_path,
        f"/compile:{os.path.abspath(source_path)}",
        f"/log:{os.path.abspath(build_log_path)}"
    ]
    
    print(f"\nCompiling source file: {source_path}")
    try:
        process = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=30)
        # Note: MetaEditor usually returns non-zero codes even for successful compilation, 
        # so we determine success by parsing logs and checking for binary generation.
        return True
    except Exception as e:
        print(f"Compilation execution failed: {e}")
        return False

def main():
    metaeditor_path = r"C:\Program Files\MetaTrader 5\MetaEditor64.exe"
    if not os.path.exists(metaeditor_path):
        print(f"[FAIL] MetaEditor not found at default path: {metaeditor_path}")
        sys.exit(1)
        
    os.makedirs("logs", exist_ok=True)
    build_log = os.path.abspath(os.path.join("logs", "build_system.log"))
    errors_json_path = os.path.abspath(os.path.join("logs", "structured_compile_errors.json"))

    if len(sys.argv) < 2:
        print("Usage: python mql5_build_system.py <path_to_mq5_or_mqh>")
        sys.exit(1)
        
    target_file = sys.argv[1]
    if not os.path.exists(target_file):
        print(f"[FAIL] Target source file does not exist: {target_file}")
        sys.exit(1)
        
    success = compile_file(metaeditor_path, target_file, build_log)
    if not success:
        sys.exit(1)
        
    # Parse results
    errors = parse_compiler_log(build_log)
    
    # Save structured errors
    with open(errors_json_path, "w", encoding="utf-8") as f:
        json.dump(errors, f, indent=2)
        
    error_count = sum(1 for e in errors if e["severity"] == "error")
    warning_count = sum(1 for e in errors if e["severity"] == "warning")
    
    print(f"\nBuild complete. Status: {error_count} errors, {warning_count} warnings.")
    print(f"Structured compile logs saved to: {errors_json_path}")
    
    # Print out errors or warnings
    if errors:
        for err in errors:
            print(f"[{err['severity'].upper()}] File: {os.path.basename(err['file'])} (Line {err['line']}): {err['message']}")
            
    if error_count > 0:
        print("\n[FAIL] Compilation failed with errors.")
        sys.exit(1)
    else:
        # Check if output EX5 was created
        target_dir = os.path.dirname(target_file)
        base_name = os.path.splitext(os.path.basename(target_file))[0]
        ex5_path = os.path.join(target_dir, f"{base_name}.ex5")
        if os.path.exists(ex5_path):
            print(f"[OK] Binary compiled successfully: {ex5_path}")
            sys.exit(0)
        else:
            print(f"[FAIL] Compiles without logs, but output binary not generated at: {ex5_path}")
            sys.exit(1)

if __name__ == "__main__":
    main()
