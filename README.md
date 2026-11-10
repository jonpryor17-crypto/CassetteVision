# Toyota Cassette Inspector — repaired master upload

## Run (Windows / VS Code)

Open the extracted `toyota-cassette-fixed` folder in VS Code, then use **Terminal → New Terminal**:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

Open **http://127.0.0.1:8000/** (do **not** use Live Server or port 8001 for this version).
To test backend connection, open **http://127.0.0.1:8000/api/health** — it should return `{"status":"ok",...}`.

## Workflow

1. **Master Library** → name, part number, choose `examples/master_cassette.stl`, **Upload & Save Master**.
2. **Inspection Dashboard** → choose your saved master, select **Upload Scanned STL** (`examples/test_cassette_pass.stl` or `examples/test_cassette_fail.stl`), **Run Inspection**.
3. Inspect results and 3D heatmap.

The master files are saved in `masters/`, with their names/part numbers in `masters/catalog.json`. Browser localStorage still stores local inspection history; the master catalog is maintained by the backend. Previous browser-only masters are not automatically imported: upload their actual STL files again. The supplied STL example geometry is for testing, not production QA.

## Why the old version failed

The old UI used a separate frontend port (8001/Live Server) and called a backend on 8000. The uploaded backend filename `CassetteComparison(1).py` did not match the `CassetteComparison:app` module path referenced by `run.py`. If the backend did not start, the browser displayed `Failed to fetch`. This version serves UI and API together on port 8000 and includes a health check and actionable errors.

**Note**: Python 3.11 is recommended for the Open3D dependency. Downloaded JavaScript dependencies (Three.js) still need an internet connection. Results depend on fixed Z-thresholds and sampling; validate alignment and metrology before relying on inspection decisions.
