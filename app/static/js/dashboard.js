(function () {
  const picker = document.getElementById("session-picker");
  if (!picker || !window.eventSyncDashboard) return;

  const status = document.getElementById("connection-status");
  const statusText = document.getElementById("connection-text");
  const lastUpdated = document.getElementById("last-updated");
  const activityList = document.getElementById("activity-list");
  let latestSuccess = 0;
  let timer;

  function setConnection(state, text) {
    status.dataset.state = state;
    statusText.textContent = text;
  }

  function updateActivity(items) {
    if (!items.length) {
      activityList.innerHTML = '<div class="empty-activity">No successful check-ins yet.</div>';
      return;
    }
    activityList.innerHTML = items.map(function (item) {
      const time = new Date(item.at);
      return '<div class="activity-row"><span class="activity-check">✓</span><div class="activity-main"><strong></strong><small></small></div><code></code><time></time></div>'
        .replace("<strong></strong>", "<strong>" + escapeHtml(item.participant) + "</strong>")
        .replace("<small></small>", "<small>Checked in successfully</small>")
        .replace("<code></code>", "<code>" + escapeHtml(item.code) + "</code>")
        .replace("<time></time>", "<time>" + time.toLocaleTimeString([], { hour: "numeric", minute: "2-digit", second: "2-digit" }) + "</time>");
    }).join("");
  }

  function escapeHtml(value) {
    return String(value).replace(/[&<>"']/g, function (char) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char];
    });
  }

  async function refresh() {
    if (!picker.value) return;
    const url = window.eventSyncDashboard.statsUrl.replace(/\/0\/stats$/, "/" + picker.value + "/stats");
    try {
      const response = await fetch(url, { headers: { Accept: "application/json" }, cache: "no-store" });
      if (!response.ok) throw new Error("Dashboard request failed: " + response.status);
      const data = await response.json();
      latestSuccess = Date.now();
      setConnection("connected", "Live · connected");
      document.getElementById("checked-in").textContent = data.checked_in;
      document.getElementById("remaining").textContent = data.remaining;
      document.getElementById("capacity").textContent = data.capacity;
      document.getElementById("attendance-percent").textContent = data.attendance_percent + "%";
      document.getElementById("registered-count").textContent = data.registered + " registered participants";
      document.getElementById("attendance-bar").style.width = Math.min(data.attendance_percent, 100) + "%";
      lastUpdated.textContent = new Date(data.updated_at).toLocaleTimeString([], { hour: "numeric", minute: "2-digit", second: "2-digit" });
      updateActivity(data.latest || []);
    } catch (error) {
      setConnection("disconnected", "Disconnected · retrying");
    }
  }

  picker.addEventListener("change", refresh);
  refresh();
  timer = window.setInterval(function () {
    if (latestSuccess && Date.now() - latestSuccess > 12000) setConnection("stale", "Data may be stale");
    refresh();
  }, 4000);
  window.addEventListener("beforeunload", function () { window.clearInterval(timer); });
}());
