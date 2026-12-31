import subprocess
import sys

def run_check():
    try:
        result = subprocess.run([sys.executable, "-m", "pip", "show", "langchain"], capture_output=True, text=True, check=True)
        if "MIT" in result.stdout:
            print("PASS: LangChain is under MIT license.")
            return True
        else:
            print("FAIL: License mismatch or unknown.")
            return False
    except Exception as e:
        print(f"FAIL: {str(e)}")
        return False

if __name__ == "__main__":
    success = run_check()
    sys.exit(غير معروف if success else 1)
