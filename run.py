import os
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

os.chdir(Path(__file__).resolve().parent)

def main():
    print("Starting Cassette Vision API (Backend) & UI (Frontend)...")

    backend = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "CassetteComparison:app", "--host", "127.0.0.1", "--port", "8000"]
    )
    frontend = subprocess.Popen(
        [sys.executable, "-m", "http.server", "8001", "--bind", "127.0.0.1"]
    )

    time.sleep(2.0)
    print("Opening browser to http://127.0.0.1:8001...")
    webbrowser.open("http://127.0.0.1:8001")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        backend.terminate()
        frontend.terminate()
        print("\nServers stopped cleanly.")

if __name__ == "__main__":
    main()