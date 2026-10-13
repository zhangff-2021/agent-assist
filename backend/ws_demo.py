import asyncio, json, sys, os
sys.path.insert(0, '/home/fxapp/agent-assist/agent-assist/backend')
os.environ['PYTHONPATH'] = '/home/fxapp/agent-assist/agent-assist/backend'
import websockets

async def test():
    try:
        w = await websockets.connect('ws://127.0.0.1:8000/ws/transcript/customer?session_id=demo001')
        await w.send(json.dumps({'session_id':'demo001','text':'我车被追尾了','is_final':True,'seq':1}))
        for i in range(8):
            r = await asyncio.wait_for(w.recv(), timeout=5)
            print('RECV:', r[:200])
        await w.close()
    except Exception as e:
        print('ERR:', e)

asyncio.run(test())
