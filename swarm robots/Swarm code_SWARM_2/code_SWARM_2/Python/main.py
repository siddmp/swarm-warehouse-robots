import asyncio
import websockets
import cv2
import cv2.aruco as aruco
import numpy as np
import math
import json

# CONFIGURATION
CAMERA_INDEX = 0
EXPECTED_ROBOTS = 1
ANGLE_TOLERANCE = 20
DISTANCE_THRESHOLD = 50
FRAME_SKIP_AFTER_COMMAND = 25
MAX_TURN_STEP = 20

robots = {}
assigned_objects = {}  # {(x, y): robot_id}
destination_point = None

# ArUco setup
aruco_dict = aruco.getPredefinedDictionary(aruco.DICT_5X5_250)
parameters = aruco.DetectorParameters()
detector = aruco.ArucoDetector(aruco_dict, parameters)

def decode_marker(marker_id):
    id_str = str(marker_id).zfill(3)
    first, middle, last = int(id_str[0]), int(id_str[1]), int(id_str[2])
    if first == 1:
        return ("robot", "head" if middle == 0 else "body")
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
                        "assigned_destination": None,
                        "original_object_pos": None,
                        "original_destination_pos": None,
                        "last_state": "",
                        "frame_skip": 0,
                        "awaiting_ack": False,
                        "phase": "to_object",
                        "delivered_objects": 0,
                        "current_angle": 0,
                    }
                    print(f"🤖 Robot {robot_id} registered!")
            elif data.get("status") == "done":
                for robot_id, info in robots.items():
                    if info["websocket"] == websocket:
                        robots[robot_id]['awaiting_ack'] = False
                        print(f"✅ Robot {robot_id} ack: {data.get('action')}")
    except websockets.ConnectionClosed:
        print(f"⚡ Robot disconnected: {websocket.remote_address}")

async def vision_loop():
    global destination_point, assigned_objects

    cap = cv2.VideoCapture(CAMERA_INDEX, cv2.CAP_DSHOW)

    while True:
        await asyncio.sleep(0)

        ret, frame = cap.read()
        if not ret:
            break

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        corners, ids, _ = detector.detectMarkers(gray)

        for robot in robots.values():
            robot["head"] = None
            robot["body"] = None

        current_objects = []
        current_destination = None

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
                    current_objects.append(tuple(center))
                elif marker_type == "destination":
                    current_destination = tuple(center)

        destination_point = current_destination

        for robot_id in robots.keys():
            robots[robot_id]["assigned_destination"] = destination_point
            if destination_point and robots[robot_id]["original_destination_pos"] is None:
                robots[robot_id]["original_destination_pos"] = destination_point
                print(f"📌 Robot {robot_id} destination recorded: {destination_point}")

        # Assign objects (only unassigned)
        for robot_id, robot_info in robots.items():
            if robot_info["assigned_object"] is None and robot_info["body"] is not None:
                unassigned = [obj for obj in current_objects if obj not in assigned_objects]
                if unassigned:
                    closest = min(unassigned, key=lambda obj: np.linalg.norm(np.array(robot_info["body"]) - np.array(obj)))
                    robots[robot_id]["assigned_object"] = closest
                    robots[robot_id]["original_object_pos"] = closest
                    robots[robot_id]["phase"] = "to_object"
                    assigned_objects[closest] = robot_id
                    print(f"🛠 Robot {robot_id} assigned object {closest}")

        # Movement logic
        for robot_id, robot_info in robots.items():
            if robot_info["head"] is None or robot_info["body"] is None:
                continue
            if robot_info["assigned_object"] is None and robot_info["phase"] != "to_destination":
                continue
            if robot_info["awaiting_ack"]:
                continue

            head = np.array(robot_info["head"])
            body = np.array(robot_info["body"])

            if robot_info["phase"] == "to_object":
                target = np.array(robot_info["assigned_object"] or robot_info["original_object_pos"])
            elif robot_info["phase"] == "to_destination":
                target = np.array(robot_info["assigned_destination"] or robot_info["original_destination_pos"])
            else:
                continue

            ws = robot_info["websocket"]

            if robot_info["frame_skip"] > 0:
                robot_info["frame_skip"] -= 1
                continue

            dist = np.linalg.norm(target - head)
            angle = angle_between_vectors(body, head, target)
            robot_info["current_angle"] = angle

            print(f"Robot {robot_id}: phase={robot_info['phase']}, angle={angle:.1f}°, dist={dist:.1f}px")

            if dist < DISTANCE_THRESHOLD:
                if robot_info["phase"] == "to_object":
                    print(f"📦 Robot {robot_id} reached object!")
                    robot_info["phase"] = "to_destination"
                elif robot_info["phase"] == "to_destination":
                    print(f"✅ Robot {robot_id} dropped object!")
                    dropped = robot_info["assigned_object"]
                    robot_info["assigned_object"] = None
                    robot_info["original_object_pos"] = None
                    robot_info["delivered_objects"] += 1
                    robot_info["phase"] = "to_object"
                    if dropped in assigned_objects:
                        del assigned_objects[dropped]
                continue

            if abs(angle) > ANGLE_TOLERANCE:
                step_angle = max(-MAX_TURN_STEP, min(MAX_TURN_STEP, round(angle)))
                await send_command(ws, {"key": "turn", "value": str(step_angle)}, robot_id)
                robot_info["last_state"] = "turning"
                robot_info["frame_skip"] = FRAME_SKIP_AFTER_COMMAND
            else:
                await send_command(ws, {"key": "move", "value": "f"}, robot_id)
                robot_info["last_state"] = "forward"
                robot_info["frame_skip"] = FRAME_SKIP_AFTER_COMMAND

        # Drawing
        if destination_point:
            cv2.circle(frame, destination_point, 6, (0, 255, 255), -1)

        for obj in current_objects:
            color = (255, 0, 0) if obj not in assigned_objects else (128, 128, 128)
            cv2.circle(frame, obj, 6, color, -1)

        for robot_id, robot_info in robots.items():
            if robot_info["body"] is not None:
                cv2.circle(frame, tuple(robot_info["body"]), 8, (0, 0, 255), -1)
            if robot_info["head"] is not None:
                cv2.circle(frame, tuple(robot_info["head"]), 6, (0, 255, 0), -1)

            if robot_info["body"] is not None:
                status = robot_info["phase"]
                angle_text = f"Angle: {robot_info.get('current_angle', 0):.1f}°"
                cv2.putText(frame, f"Robot {robot_id}: {status}",
                            (robot_info["body"][0] + 10, robot_info["body"][1] - 10),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 2)
                cv2.putText(frame, angle_text,
                            (robot_info["body"][0] + 10, robot_info["body"][1] + 10),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 0), 2)

        cv2.putText(frame, f"Objects Remaining: {len([o for o in current_objects if o not in assigned_objects])}",
                    (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)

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
    asyncio.create_task(vision_loop())
    await server.wait_closed()

asyncio.run(main())
