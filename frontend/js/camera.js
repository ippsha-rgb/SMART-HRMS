// WebRTC live camera manager for biometric face enrollment & daily attendance
const CameraManager = {
  stream: null,
  videoEl: null,

  async start(videoElement, statusEl = null) {
    this.stop();
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      const msg = "Camera API is unavailable in this browser or context. Use HTTPS or localhost.";
      if (statusEl) statusEl.textContent = msg;
      throw new Error(msg);
    }
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "user", width: { ideal: 640 }, height: { ideal: 480 } },
        audio: false,
      });
      this.videoEl = videoElement;
      videoElement.srcObject = this.stream;
      await videoElement.play();
      if (statusEl) statusEl.textContent = "Camera live — align your face inside the oval guide.";
      return true;
    } catch (err) {
      let msg = "Unable to access camera.";
      if (err.name === "NotAllowedError" || err.name === "PermissionDeniedError") {
        msg = "Camera permission denied. Please allow camera access in browser settings or use manual attendance fallback.";
      } else if (err.name === "NotFoundError") {
        msg = "No camera device detected on this machine.";
      }
      if (statusEl) statusEl.textContent = msg;
      throw new Error(msg);
    }
  },

  async captureBlob(videoElement = this.videoEl) {
    if (!videoElement || !this.stream || videoElement.readyState < 2) {
      throw new Error("Camera is not active yet. Click 'Start Camera' first.");
    }
    const canvas = document.createElement("canvas");
    canvas.width = videoElement.videoWidth || 640;
    canvas.height = videoElement.videoHeight || 480;
    const ctx = canvas.getContext("2d");
    // Un-mirror capture so CompreFace receives natural orientation
    ctx.drawImage(videoElement, 0, 0, canvas.width, canvas.height);
    return new Promise((resolve, reject) => {
      canvas.toBlob(
        (blob) => {
          if (!blob) reject(new Error("Failed to capture image frame."));
          else resolve(blob);
        },
        "image/jpeg",
        0.92
      );
    });
  },

  stop() {
    if (this.stream) {
      this.stream.getTracks().forEach((t) => t.stop());
      this.stream = null;
    }
    if (this.videoEl) {
      this.videoEl.srcObject = null;
      this.videoEl = null;
    }
  },
};

window.addEventListener("beforeunload", () => CameraManager.stop());
