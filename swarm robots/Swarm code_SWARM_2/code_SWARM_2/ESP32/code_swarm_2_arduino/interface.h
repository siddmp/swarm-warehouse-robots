const char *index_html PROGMEM = R"rawliteral(
  <!DOCTYPE html>
  <html>
  <head>
    <title>ESP32 Robot</title>
    <script>
    let socket, ctx;
    let posX = 200, posY = 200;
    let angleDeg = -90; // Facing up by default
    const SCALE = 1;  // 1 meter = 5 pixels -> 1 cm = 0.5 pixels

      let scanPoints = [];

      function drawScanPoint(angle, distance) {
        const correctedAngle = (angleDeg - angle);
        const angleRad = correctedAngle * Math.PI / 180;
        const r = distance * SCALE;

        const x = 200 - r * Math.cos(angleRad);
        const y = 200 + r * Math.sin(angleRad);

        scanPoints.push({ x, y });

        ctx.beginPath();
        ctx.moveTo(scanPoints[0].x, scanPoints[0].y);
        for (let i = 1; i < scanPoints.length; i++) {
          ctx.lineTo(scanPoints[i].x, scanPoints[i].y);
        }
        ctx.closePath();
        ctx.fillStyle = 'rgba(0,255,0,0.3)';
        ctx.fill();
        ctx.strokeStyle = 'green';
        ctx.stroke();
      }
      
      function initWebSocket() {
      socket = new WebSocket("ws://" + location.hostname + ":81");
      socket.onmessage = (e) => {
        const msg = JSON.parse(e.data);

        if (msg.type === "scan") {
          drawScanPoint(msg.angle, msg.distance);
        }
      };

      ctx = document.getElementById('mapCanvas').getContext('2d');
      drawGrid();
      drawRobot();
    }

    function updateSpeed() {
      const move = parseInt(document.getElementById('moveSpeed').value);
      const turn = parseInt(document.getElementById('turnSpeed').value);
      senddata('speed', { move: move, turn: turn });
    }

  
      function senddata(key, value) {
        let message;

        if (typeof value === 'object') {
          message = JSON.stringify({ key, ...value });  // spread object into root
        } else {
          message = JSON.stringify({ key, value });
        }

        socket.send(message);
        if (key === 'go') updateMap('f', value); // value = cm
        if (key === 'turn') updateMap(value > 0 ? 'r' : 'l', Math.abs(value));
      }

      function updateMap(cmd, value) {
      ctx.beginPath();
      ctx.moveTo(posX, posY);
      if (cmd === 'f' || cmd === 'b') {
        let distance = (cmd === 'f' ? 1 : -1) * value * SCALE;
        let angleRad = angleDeg * (Math.PI / 180);
        posX += distance * Math.cos(angleRad);
        posY += distance * Math.sin(angleRad);
        ctx.lineTo(posX, posY);
        ctx.strokeStyle = 'blue';
        ctx.lineWidth = 2;
        ctx.stroke();
      }

      if (cmd === 'l') angleDeg -= value;
      if (cmd === 'r') angleDeg += value;

      drawRobot();

      // Update coordinates
      let cx = ((posX - 200) / SCALE).toFixed(1);
      let cy = ((200 - posY) / SCALE).toFixed(1);
      document.getElementById('posLabel').innerText = `Position: (${cx} cm, ${cy} cm), Angle: ${Math.round(angleDeg)}°`;
    }

    function drawRobot() {
      ctx.beginPath();
      let headLength = 10;
      let angleRad = angleDeg * (Math.PI / 180);
      let hx = posX + headLength * Math.cos(angleRad);
      let hy = posY + headLength * Math.sin(angleRad);
      ctx.moveTo(posX, posY);
      ctx.lineTo(hx, hy);
      ctx.strokeStyle = 'red';
      ctx.lineWidth = 3;
      ctx.stroke();
    }

    function drawGrid() {
      ctx.clearRect(0, 0, 400, 400);
      ctx.strokeStyle = '#ddd';
      ctx.font = '10px Arial';
      for (let x = 0; x <= 400; x += 50) {
        ctx.beginPath();
        ctx.moveTo(x, 0);
        ctx.lineTo(x, 400);
        ctx.stroke();
      }
      for (let y = 0; y <= 400; y += 50) {
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.lineTo(400, y);
        ctx.stroke();
      }
    }

  
      function updatePID() {
        const kp = parseFloat(document.getElementById('kp').value);
        const ki = parseFloat(document.getElementById('ki').value);
        const kd = parseFloat(document.getElementById('kd').value);
        const message = JSON.stringify({ key: "pid", kp: kp, ki: ki, kd: kd });
        socket.send(message);
      }
  
      window.onload = initWebSocket;
    </script>
  </head>
  <body>
    <h2>ESP32 Robot Control</h2>
    
      <h3>Live Path Map</h3>
      <canvas id="mapCanvas" width="400" height="400"></canvas><br>
      <p id="posLabel">Position: (0 cm, 0 cm), Angle: 0°</p>
      <button onclick="resetMap()">Reset Map</button>

    <button onclick="senddata('move','f')">Forward</button>
    <button onclick="senddata('move','b')">Backward</button>
    <button onclick="senddata('move','l')">Left</button>
    <button onclick="senddata('move','r')">Right</button>
    <button onclick="senddata('move','s')">Stop</button>
    <hr>
    <h3>Area Mapping</h3>
    <button onclick="senddata('scan')">Scan 360°</button>
    <hr>
    <h3>Path Memory</h3>
    <button onclick="senddata('repeat')">Repeat Path</button>
    <button onclick="senddata('comeback')">Come Back</button>

    <hr>
    <h3>Move Distance</h3>
    <input type="number" id="goDistance" placeholder="Distance in cm">
    <button onclick="senddata('go', parseFloat(document.getElementById('goDistance').value))">Go</button>
    <hr>
    <input type="number" id="turnAngle" placeholder="Angle e.g. 90 or -45">
    <button onclick="senddata('turn', document.getElementById('turnAngle').value)">Turn</button>
    <hr>
    <h3>Speed Control</h3>
    Move Speed (150-255): <input type="range" id="moveSpeed" min="150" max="255" value="200"><br>
    Turn Speed (150-255): <input type="range" id="turnSpeed" min="150" max="255" value="170"><br>
    <button onclick="updateSpeed()">Update Speeds</button>
    <hr>
    <h3>Pattern Making</h3>
    <button onclick="senddata('draw','s')">Square</button>
    <button onclick="senddata('draw','t')">Triangle</button>
    <button onclick="senddata('draw','x')">Star</button>
    <hr>
    <h3>PID Tuning</h3>
    Kp: <input type="number" step="0.1" id="kp" value="1.0"><br>
    Ki: <input type="number" step="0.01" id="ki" value="0.1"><br>
    Kd: <input type="number" step="0.01" id="kd" value="0.1"><br>
    <button onclick="updatePID()">Update PID</button>

    <h3>Calibration </h3>
    <input type="number" id="calTime" placeholder="Time in ms" value="5000">
    <button onclick="senddata('calibration', {
      time: parseFloat(document.getElementById('calTime').value)
    })">Start Calibration Sequence</button>

    <h3>Update RPM</h3>
    <input type="number" id="calDist" placeholder="Distance it cover during cal. in cm">
    <button onclick="senddata('updateRPM', {
      distance: parseFloat(document.getElementById('calDist').value),
      time: parseFloat(document.getElementById('calTime').value)
    })">Update RPM</button>

  </body>
  </html>
  )rawliteral";
