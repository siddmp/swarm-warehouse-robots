import cv2
import cv2.aruco as aruco

# Configuration
CAMERA_INDEX = 0

# ArUco dictionary
aruco_dict = aruco.getPredefinedDictionary(aruco.DICT_5X5_250)
parameters = aruco.DetectorParameters()
detector = aruco.ArucoDetector(aruco_dict, parameters)

# Open camera
cap = cv2.VideoCapture(CAMERA_INDEX, cv2.CAP_DSHOW)

while True:
    ret, frame = cap.read()
    if not ret:
        break

    # Detect markers
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    corners, ids, _ = detector.detectMarkers(gray)

    if ids is not None:
        for i, marker_id in enumerate(ids.flatten()):
            corner = corners[i][0]
            center = corner.mean(axis=0).astype(int)
            
            # Draw rectangle around marker
            int_corners = corner.reshape((4, 2)).astype(int)
            cv2.polylines(frame, [int_corners], True, (0, 255, 0), 2)

            # Draw center point
            cv2.circle(frame, center, 4, (255, 0, 0), -1)

            # Put marker ID
            cv2.putText(frame, f"ID: {marker_id}", (center[0]+10, center[1]), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)

    # Show
    cv2.imshow("Marker Viewer", frame)

    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

cap.release()
cv2.destroyAllWindows()
