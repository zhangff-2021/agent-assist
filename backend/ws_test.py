
import asyncio, json, sys
sys.path.insert(0, "/home/fxapp/agent-assist/agent-assist/backend")
import websockets, os
os.environ["PYTHONPATH"] = "/home/fxapp/agent-assist/agent-assist/backend"

async def test():
    try:
        w = await websockets.connect("ws://127.0.0.1:8000/ws/transcript/customer?session_id=test001")
        await w.send(json.dumps({"session_id":"test001","text":"我车被追尾了怎么办","is_final":True,"seq":1}))
        # receive up to 5 messages
        for i in range(5):
            r = await asyncio.wait_for(w.recv(), timeout=5)
            print("RECV:", r[:200])
        await w.close()
    except Exception as e:
        print("ERR:", e)

asyncio.run(test())
