import asyncio
import websockets
import json

robots = {}  # {robot_id: ip}

async def send_test_commands(robot_id, robot_ip):
    url = f"ws://{robot_ip}:81"  # Robot's WebSocket server port is 81
    print(f"🔗 Connecting to Robot {robot_id} at {url}...")

    try:
        async with websockets.connect(url) as ws:
            print(f"✅ Connected to Robot {robot_id} ({robot_ip})")

            # Send test TURN command
            turn_command = {
                "key": "turn",
                "value": "45"
            }
            await ws.send(json.dumps(turn_command))
            print(f"📤 Sent TURN command to Robot {robot_id}")

            # try:
            #     response = await asyncio.wait_for(ws.recv(), timeout=5)
            #     print(f"📥 Robot {robot_id} TURN response: {response}")
            # except asyncio.TimeoutError:
            #     print(f"⚠️ No response from Robot {robot_id} after turn")

            await asyncio.sleep(2)

            # Send test MOVE command
            move_command = {
                "key": "move",
                "value": "f"
            }
            await ws.send(json.dumps(move_command))
            print(f"📤 Sent MOVE command to Robot {robot_id}")

            # try:
            #     response = await asyncio.wait_for(ws.recv(), timeout=5)
            #     print(f"📥 Robot {robot_id} MOVE response: {response}")
            # except asyncio.TimeoutError:
            #     print(f"⚠️ No response from Robot {robot_id} after move")

    except Exception as e:
        print(f"❌ Failed to connect or send commands to Robot {robot_id}: {e}")

# Handle incoming robot registrations
async def handle_connection(websocket):
    remote_ip = websocket.remote_address[0]
    print(f"✅ New robot connection from IP: {remote_ip}")

    try:
        async for message in websocket:
            print(f"📥 Message from {remote_ip}: {message}")
            data = json.loads(message)

            if data.get("type") == "register":
                robot_id = data.get("robot_id")
                robot_ip = data.get("ip")
                if robot_id is not None and robot_ip is not None:
                    robots[robot_id] = {
                        "ip": robot_ip,
                        "websocket": websocket  # ✅ Save the active WebSocket object!
                    }
                    print(f"🤖 Robot {robot_id} registered with IP {robot_ip}")
                    
                    # ✅ Immediately send test commands via the same websocket
                    await websocket.send(json.dumps({"key": "turn", "value": "45"}))
                    print(f"📤 Sent test TURN command to Robot {robot_id}")
                    await asyncio.sleep(2)
                    
                    await websocket.send(json.dumps({"key": "move", "value": "f"}))
                    print(f"📤 Sent test MOVE command to Robot {robot_id}")
                else:
                    print("⚠️ Registration missing robot_id or ip.")

            else:
                print("⚠️ Unknown message type received.")

    except websockets.ConnectionClosed:
        print(f"⚡ Connection with {remote_ip} closed.")

# Main server
async def main():
    print("🚀 Robot Manager Server Started (Port 8765)")
    server = await websockets.serve(handle_connection, "0.0.0.0", 8765)
    await server.wait_closed()

asyncio.run(main())
