const video       = document.getElementById('video');
const canvas      = document.getElementById('canvas');
const placeholder = document.getElementById('placeholder');
const scanBar     = document.getElementById('scanBar');
const statusRow   = document.getElementById('statusRow');
const statusText  = document.getElementById('status-text');
const pulse       = document.getElementById('pulse');
const loginBtn    = document.getElementById('loginBtn');
const debugBtn    = document.getElementById('debugBtn');
const tips        = document.getElementById('tips');
const enterArenaBtn = document.getElementById('enterArenaBtn');
let postLoginRedirect = '/lobby';

function setStatus(msg, mode) {
  statusText.textContent = msg;
  statusRow.className = 'status-row ' + (mode || '');
  const map = { loading: 'active', success: 'ok', error: 'fail', warn: 'warn' };
  pulse.className = 'pulse ' + (map[mode] || '');
}

function captureFrame() {
  canvas.width  = video.videoWidth  || 640;
  canvas.height = video.videoHeight || 480;
  canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL('image/jpeg', 0.95);
}

(async () => {
  try {
    const stream = await navigator.mediaDevices.getUserMedia({
      video: { width: { ideal: 1280 }, height: { ideal: 720 }, facingMode: 'user' },
      audio: false
    });
    video.srcObject = stream;
    video.onloadedmetadata = () => {
      placeholder.style.display = 'none';
      setStatus('camera ready — centre your face and click Verify', '');
      pulse.className = 'pulse active';
      loginBtn.disabled = false;
      debugBtn.disabled = false;
    };
  } catch (err) {
    setStatus('camera access denied: ' + err.message, 'error');
  }
})();
debugBtn.addEventListener('click', async () => {
  debugBtn.disabled = true;
  debugBtn.textContent = '…';
  const dataURL = captureFrame();
  try {
    const resp = await fetch('/debug-face', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ image: dataURL })
    });
    const j = await resp.json();
    const panel = document.getElementById('debug-panel');
    const rows  = document.getElementById('dbg-rows');
    const msg   = document.getElementById('dbg-msg');
    panel.style.display = 'block';
    rows.innerHTML = '';

    function row(key, val, cls) {
      rows.innerHTML += `<div class="dbg-row"><span class="dbg-key">${key}</span><span class="dbg-val ${cls||''}">${val}</span></div>`;
    }

    row('face detected in frame', j.face_detected ? 'YES' : 'NO', j.face_detected ? 'ok' : 'fail');
    if (j.db_total     !== undefined) row('DB profiles total',       j.db_total,       '');
    if (j.db_with_face !== undefined) row('DB profiles with face',   j.db_with_face,   j.db_with_face > 0 ? 'ok' : 'fail');
    if (j.best_match_uid)             row('closest match uid',       j.best_match_uid, '');
    if (j.best_distance !== undefined) {
      row('best distance', j.best_distance, j.best_distance <= 0.5 ? 'ok' : 'fail');
      row('threshold',     '≤ 0.50', '');
      row('result',        j.would_match ? 'PASS' : 'FAIL', j.would_match ? 'ok' : 'fail');
    }
    msg.textContent = j.message || j.error || '';
    tips.style.display = j.face_detected === false || (j.would_match === false) ? 'block' : 'none';
  } catch (e) {
    document.getElementById('dbg-msg').textContent = 'Debug request failed: ' + e.message;
  }
  debugBtn.disabled = false;
  debugBtn.textContent = 'Debug';
});

loginBtn.addEventListener('click', async () => {
  loginBtn.disabled = true;
  debugBtn.disabled = true;
  scanBar.style.display = 'block';
  tips.style.display = 'none';
  document.getElementById('debug-panel').style.display = 'none';
  setStatus('running facial recognition…', 'loading');

  const dataURL = captureFrame();
  try {
    const resp = await fetch('/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ image: dataURL })
    });
    const j = await resp.json();
    scanBar.style.display = 'none';

    if (j.success) {
      setStatus('match found — identity confirmed', 'success');
      document.getElementById('res-name').textContent = j.name;
      document.getElementById('res-uid').textContent  = j.uid;
      postLoginRedirect = j.redirect_url || '/lobby';
      setTimeout(() => {
        document.getElementById('login-panel').style.display = 'none';
        const sp = document.getElementById('success-panel');
        sp.style.display = 'flex';
        sp.style.flexDirection = 'column';
      }, 600);
    } else {
      setStatus(j.message, 'error');
      tips.style.display = 'block';
      loginBtn.disabled = false;
      debugBtn.disabled = false;
    }
  } catch (err) {
    scanBar.style.display = 'none';
    setStatus('network error: ' + err.message, 'error');
    loginBtn.disabled = false;
    debugBtn.disabled = false;
  }
});

enterArenaBtn.addEventListener('click', () => {
  window.location.href = postLoginRedirect;
});
