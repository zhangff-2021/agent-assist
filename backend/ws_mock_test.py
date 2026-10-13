import asyncio, json, sys, os
sys.path.insert(0, "/home/fxapp/agent-assist/agent-assist/backend")
os.environ["PYTHONPATH"] = "/home/fxapp/agent-assist/agent-assist/backend"
import websockets

async def test():
    try:
        w = await websockets.connect("ws://127.0.0.1:8000/ws/transcript/customer?session_id=ws-test-001")
        await w.send(json.dumps({"session_id":"ws-test-001","text":"我车被追尾了怎么办","is_final":True,"seq":1}))
        for i in range(6):
            r = await asyncio.wait_for(w.recv(), timeout=8)
            print("RECV:", r[:300])
        await w.close()
    except Exception as e:
        print("ERR:", e)

asyncio.run(test())
