#!/bin/bash
cd /home/fxapp/agent-assist/agent-assist/backend
export PYTHONPATH="/home/fxapp/agent-assist/agent-assist/backend"
nohup /opt/miniconda3/bin/python3.8 -m uvicorn app.main:app --host 0.0.0.0 --port 8000 >> /home/fxapp/agent-assist/agent-assist/backend/uvicorn.log 2>&1 &
echo "started: $!"
