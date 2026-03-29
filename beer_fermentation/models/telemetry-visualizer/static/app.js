async function fetchData() {
  const res = await fetch("/api/latest");
  return res.json();
}

function makeChart(canvasId, label, yKey) {
  const ctx = document.getElementById(canvasId).getContext("2d");
  return new Chart(ctx, {
    type: "line",
    data: {
      labels: [],
      datasets: [{
        label,
        data: [],
        pointRadius: 0,
        borderWidth: 2,
        tension: 0.2
      }]
    },
    options: {
      animation: false,
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        x: {display: false}
      }
    }
  });
}

const charts = {
  temperature: makeChart("cTemp", "Temp °C", "temperature"),
  sg: makeChart("cSg", "SG", "sg"),
  ph: makeChart("cPh", "pH", "ph"),
  o2: makeChart("cO2", "O₂ mg/L", "o2"),
  conductivity: makeChart("cCond", "Conductivity", "conductivity"),
  pressure: makeChart("cPress", "Pressure", "pressure")
};

function updateKPI(last) {
  const kpi = document.getElementById("kpi");
  const fields = [
    ["Batch", last.batch_id ?? "-"],
    ["Temp", last.temperature ?? "-"],
    ["SG", last.sg ?? "-"],
    ["pH", last.ph ?? "-"],
    ["O₂", last.o2 ?? "-"],
    ["Cond", last.conductivity ?? "-"],
    ["Press", last.pressure ?? "-"],
    ["Timestamp", last.timestamp ?? "-"]
  ];

  kpi.innerHTML = fields.map(([k, v]) => `<div><b>${k}:</b> ${v}</div>`).join("");
}

async function refresh() {
  try {
    const data = await fetchData();
    document.getElementById("status").textContent =
        `Points: ${data.count} | Updated: ${new Date().toLocaleTimeString()}`;

    updateKPI(data.last || {});

    const labels = data.timestamps || [];
    for (const [key, chart] of Object.entries(charts)) {
      chart.data.labels = labels;
      chart.data.datasets[0].data = (data.series && data.series[key])
          ? data.series[key] : [];
      chart.update();
    }
  } catch (e) {
    document.getElementById("status").textContent = `Error: ${e}`;
  }
}

// poll every 3 seconds
refresh();
setInterval(refresh, 3000);
