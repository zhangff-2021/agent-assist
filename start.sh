#!/bin/bash
cd /home/fxapp/agent-assist/agent-assist/backend
# miniconda3 python3.8 已有 uvicorn/fastapi/dashscope 等所有依赖，
# agent-assist/.site-packages 含 Python 3.12 包（不兼容 3.8），禁止加入 PYTHONPATH
PY="/home/fxapp/agent-assist/agent-assist/backend"
export PYTHONPATH="$PY"
nohup /opt/miniconda3/bin/python3.8 -m uvicorn app.main:app --host 0.0.0.0 --port 8000 > /home/fxapp/agent-assist/agent-assist/backend/uvicorn.log 2>&1 &
echo started
