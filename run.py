"""Launch frontend and backend together on http://127.0.0.1:8000."""
from pathlib import Path
import os
import webbrowser
import uvicorn

if __name__ == '__main__':
    os.chdir(Path(__file__).resolve().parent)
    print('Open http://127.0.0.1:8080/ in your browser')
    # Open manually if automatic browser launch is blocked.
    uvicorn.run('CassetteComparison:app', host='127.0.0.1', port=8080, reload=False)
