import cv2
import cv2.aruco as aruco
import os

# Output directory
output_dir = "swarm_markers_v2"
os.makedirs(output_dir, exist_ok=True)

# ✅ Use a bigger dictionary
aruco_dict = aruco.getPredefinedDictionary(aruco.DICT_5X5_250)

# Marker IDs based on your swarm mapping
marker_ids = [101, 111, 102, 112, 21, 22, 23, 31]

# Size of each marker in pixels
marker_size = 300

for marker_id in marker_ids:
    marker_img = aruco.generateImageMarker(aruco_dict, marker_id, marker_size)
    filename = os.path.join(output_dir, f"marker_{marker_id}.png")
    cv2.imwrite(filename, marker_img)
    print(f"✅ Saved: {filename}")
