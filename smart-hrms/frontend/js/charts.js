// Chart.js helper wrappers with automatic cleanup
const Charts = {
  instances: {},

  destroy(id) {
    if (this.instances[id]) {
      this.instances[id].destroy();
      delete this.instances[id];
    }
  },

  lineOrBar(canvasId, type, labels, datasets, extraOptions = {}) {
    const el = document.getElementById(canvasId);
    if (!el || typeof Chart === "undefined") return;
    this.destroy(canvasId);
    this.instances[canvasId] = new Chart(el, {
      type,
      data: { labels, datasets },
      options: Object.assign(
        {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { position: "bottom" } },
          scales: type === "doughnut" || type === "pie" ? {} : { y: { beginAtZero: true, ticks: { precision: 0 } } },
        },
        extraOptions
      ),
    });
  },

  doughnut(canvasId, labels, data, colors) {
    const el = document.getElementById(canvasId);
    if (!el || typeof Chart === "undefined") return;
    this.destroy(canvasId);
    this.instances[canvasId] = new Chart(el, {
      type: "doughnut",
      data: {
        labels,
        datasets: [{ data, backgroundColor: colors, borderWidth: 1 }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { position: "bottom" } },
        cutout: "62%",
      },
    });
  },
};
