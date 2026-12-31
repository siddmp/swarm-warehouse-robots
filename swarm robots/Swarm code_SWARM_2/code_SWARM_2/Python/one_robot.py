import asyncio
import websockets
import cv2
import cv2.aruco as aruco
import numpy as np
import math
import json

# CONFIGURATION
CAMERA_INDEX = 0
EXPECTED_ROBOTS = 1  # Change if more robots
ANGLE_TOLERANCE = 20
DISTANCE_THRESHOLD = 40
FRAME_SKIP_AFTER_COMMAND = 25
MAX_TURN_STEP = 30

robots = {}  # {robot_id: {websocket, head, body, assigned_object, last_state, frame_skip, awaiting_ack}}

# ArUco setup
aruco_dict = aruco.getPredefinedDictionary(aruco.DICT_5X5_250)
parameters = aruco.DetectorParameters()
detector = aruco.ArucoDetector(aruco_dict, parameters)

# --- Helper functions ---

def decode_marker(marker_id):
    id_str = str(marker_id).zfill(3)
    first, middle, last = int(id_str[0]), int(id_str[1]), int(id_str[2])

    if first == 1:
        part = "head" if middle == 0 else "body"
        return ("robot", part)
    elif first == 0:
        if middle == 2:
            return ("object", None)
        elif middle == 3:
            return ("destination", None)
    return ("unknown", None)

def angle_between_vectors(origin, head, target):
    v1 = (head[0] - origin[0], head[1] - origin[1])
    v2 = (target[0] - origin[0], target[1] - origin[1])
    a1, a2 = math.atan2(v1[1], v1[0]), math.atan2(v2[1], v2[0])
    delta = math.degrees(a2 - a1)
    while delta > 180: delta -= 360
    while delta < -180: delta += 360
    return delta

async def send_command(ws, command, robot_id):
    msg = json.dumps(command)
    await ws.send(msg)
    print(f"📤 Sent to Robot {robot_id}: {msg}")
    robots[robot_id]['awaiting_ack'] = True

async def handle_connection(websocket):
    print(f"✅ New robot connected: {websocket.remote_address}")
    try:
        async for message in websocket:
            print(f"📥 Received: {message}")
            data = json.loads(message)

            if data.get("type") == "register":
                robot_id = data.get("robot_id")
                if robot_id is not None:
                    robots[robot_id] = {
                        "websocket": websocket,
                        "head": None,
                        "body": None,
                        "assigned_object": None,
                        "last_state": "",
                        "frame_skip": 0,
                        "awaiting_ack": False,
                    }
                    print(f"🤖 Robot {robot_id} registered!")
            elif data.get("status") == "done":
                for robot_id, info in robots.items():
                    if info["websocket"] == websocket:
                        robots[robot_id]['awaiting_ack'] = False
                        print(f"✅ Robot {robot_id} ack: {data.get('action')}")
            else:
                print(f"⚠️ Unknown message format: {message}")

    except websockets.ConnectionClosed:
        print(f"⚡ Robot disconnected: {websocket.remote_address}")

async def vision_loop():
    cap = cv2.VideoCapture(CAMERA_INDEX, cv2.CAP_DSHOW)
    mission_started = False

    while True:
        await asyncio.sleep(0)  # 🔥 Yield to server to allow receiving ACKs

        ret, frame = cap.read()
        if not ret:
            break

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        corners, ids, _ = detector.detectMarkers(gray)

        for robot in robots.values():
            robot["head"] = None
            robot["body"] = None
        object_centers = []

        if ids is not None:
            for i, marker_id in enumerate(ids.flatten()):
                marker_type, part_or_none = decode_marker(marker_id)
                center = corners[i][0].mean(axis=0).astype(int)

                if marker_type == "robot":
                    robot_id = int(str(marker_id).zfill(3)[2])
                    if robot_id in robots:
                        if part_or_none == "head":
                            robots[robot_id]["head"] = center
                        elif part_or_none == "body":
                            robots[robot_id]["body"] = center
                elif marker_type == "object":
                    object_centers.append(center)

        if not mission_started and object_centers:
            for robot_id, robot_info in robots.items():
                if robot_info["body"] is not None:
                    closest = min(object_centers, key=lambda obj: np.linalg.norm(np.array(robot_info["body"]) - np.array(obj)))
                    robots[robot_id]["assigned_object"] = closest
                    object_centers.remove(closest)
                    print(f"🛠 Robot {robot_id} assigned to object at {closest}")
            mission_started = True

        for robot_id, robot_info in robots.items():
            if robot_info["head"] is None or robot_info["body"] is None or robot_info["assigned_object"] is None:
                continue

            if robot_info["awaiting_ack"]:
                continue  # 🔥 Wait until robot free before sending

            head = np.array(robot_info["head"])
            body = np.array(robot_info["body"])
            target = np.array(robot_info["assigned_object"])
            ws = robot_info["websocket"]

            if robot_info["frame_skip"] > 0:
                robot_info["frame_skip"] -= 1
                continue

            dist = np.linalg.norm(target - body)
            angle = angle_between_vectors(body, head, target)

            print(f"Robot {robot_id}: angle={angle:.1f}°, dist={dist:.1f}px")

            if abs(angle) > ANGLE_TOLERANCE:
                step_angle = max(-MAX_TURN_STEP, min(MAX_TURN_STEP, round(angle)))
                await send_command(ws, {"key": "turn", "value": str(step_angle)}, robot_id)
                robot_info["last_state"] = "turning"
                robot_info["frame_skip"] = FRAME_SKIP_AFTER_COMMAND
            elif dist > DISTANCE_THRESHOLD:
                await send_command(ws, {"key": "move", "value": "f"}, robot_id)
                robot_info["last_state"] = "forward"
                robot_info["frame_skip"] = FRAME_SKIP_AFTER_COMMAND
            else:
                await send_command(ws, {"key": "move", "value": "s"}, robot_id)
                robot_info["last_state"] = "stop"
                robot_info["frame_skip"] = FRAME_SKIP_AFTER_COMMAND

        cv2.imshow("Swarm Robots", frame)
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

    cap.release()
    cv2.destroyAllWindows()

async def main():
    print("🚀 Starting Server...")
    server = await websockets.serve(handle_connection, "0.0.0.0", 8765)

    while len(robots) < EXPECTED_ROBOTS:
        await asyncio.sleep(1)

    print("✅ All robots connected! Starting Vision...")
    asyncio.create_task(vision_loop())  # 🔥 Non-blocking vision loop

    await server.wait_closed()

asyncio.run(main())
