import subprocess
import webbrowser
import time
import os
import sys

base_dir = os.path.dirname(os.path.abspath(__file__))

subprocess.Popen(
    [sys.executable, "-m", "streamlit", "run", os.path.join(base_dir, "app.py")],
    cwd=base_dir
)

time.sleep(5)
webbrowser.open("http://localhost:8501")