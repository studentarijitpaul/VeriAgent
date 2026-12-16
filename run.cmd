@echo off
setlocal
cd /d "%~dp0" || exit /b 1
where uv >nul 2>nul || (
    echo Install uv with python -m pip install uv, then reopen Command Prompt.
    exit /b 1
)
if not "%~1"=="" if /i not "%~1"=="ai" (
    echo Run run.cmd for the offline demo or run.cmd ai for the optional local model.
    exit /b 1
)
uv sync --locked --inexact --python 3.12 --group dev || exit /b 1
if /i not "%~1"=="ai" goto start
set "VERIAGENT_BASE=models\large"
set "VERIAGENT_ADAPTER=adapters\qwen2.5-1.5b-v2"
if not exist "%VERIAGENT_ADAPTER%\adapter_model.safetensors" (
    echo Missing adapter. Check your GitHub checkout.
    exit /b 1
)
".venv\Scripts\python.exe" -c "import torch; import transformers; import peft; import accelerate; assert transformers.__version__=='4.57.6' and peft.__version__=='0.18.1' and accelerate.__version__=='1.16.0' and torch.__version__.split('+')[0]=='2.10.0'" >nul 2>&1
if errorlevel 1 (
    uv pip install --python .venv\Scripts\python.exe --torch-backend cpu torch==2.10.0 || exit /b 1
    uv pip install --python .venv\Scripts\python.exe -r training\requirements.txt || exit /b 1
)
if not exist "%VERIAGENT_BASE%\source.json" (
    if exist "%VERIAGENT_BASE%" (
        echo Incomplete model folder. Move models\large aside before retrying.
        exit /b 1
    )
    echo Downloading the matching public Qwen base model. About 3.1 GB.
    set "HF_HUB_OFFLINE="
    ".venv\Scripts\python.exe" -m veriagent.ai download --model Qwen/Qwen2.5-1.5B-Instruct --revision 989aa7980e4cf806f80c7fef2b1adb7bc71aa306 --base "%VERIAGENT_BASE%" || exit /b 1
)
set "HF_HUB_OFFLINE=1"
:start
echo Open http://127.0.0.1:8501 in your browser. Press Ctrl+C to stop.
".venv\Scripts\python.exe" -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501
exit /b %errorlevel%
