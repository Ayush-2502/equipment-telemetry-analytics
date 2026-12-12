"""Build self-contained interactive HTML Telemetry Explorer from telemetry_data.json."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DASH_DIR = ROOT / "dashboard"
DATA_JSON = DASH_DIR / "telemetry_data.json"
OUT_HTML = DASH_DIR / "index.html"

HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Equipment Telemetry &amp; Data Quality Analytics | Ayush Jawale</title>
<style>
  :root {
    --bg: #f8fafc;
    --card: #ffffff;
    --border: #e2e8f0;
    --text: #0f172a;
    --muted: #475569;
    --blue: #1e3a8a;
    --red: #dc2626;
    --red-soft: #fef2f2;
    --green: #059669;
    --green-soft: #ecfdf5;
    --amber: #d97706;
  }
  * { box-sizing: border-box; }
  body { margin: 0; font-family: 'Inter', 'Segoe UI', system-ui, sans-serif; background: var(--bg); color: var(--text); line-height: 1.45; }
  .wrap { max-width: 1360px; margin: 0 auto; padding: 20px 24px 36px; }
  .topbar { background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 16px 20px; display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 16px; margin-bottom: 18px; }
  h1 { margin: 0; font-size: 20px; font-weight: 700; }
  .sub { margin: 3px 0 0; font-size: 12.5px; color: var(--muted); }
  .filters { display: flex; flex-wrap: wrap; gap: 10px; align-items: flex-end; }
  .fg { display: flex; flex-direction: column; gap: 3px; }
  .fg label { font-size: 11px; font-weight: 600; text-transform: uppercase; color: var(--muted); }
  select, button { padding: 7px 11px; border-radius: 8px; border: 1px solid var(--border); font-size: 13px; background: #fff; cursor: pointer; }
  button.reset { background: var(--blue); color: #fff; border-color: var(--blue); font-weight: 600; }
  .kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 16px; margin-bottom: 18px; }
  .kpi { background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 16px 18px; }
  .kpi .lbl { font-size: 11.5px; font-weight: 600; text-transform: uppercase; color: var(--muted); }
  .kpi .val { font-size: 25px; font-weight: 700; font-variant-numeric: tabular-nums; margin: 5px 0 3px; }
  .kpi .note { font-size: 12px; color: var(--muted); }
  .badge { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 600; }
  .b-red { background: var(--red-soft); color: var(--red); }
  .b-green { background: var(--green-soft); color: var(--green); }
  .grid2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; margin-bottom: 18px; }
  .card { background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 18px 20px; overflow-x: auto; }
  .card h2 { margin: 0; font-size: 15px; font-weight: 700; }
  .card .csub { margin: 3px 0 14px; font-size: 12px; color: var(--muted); }
  .bar-row { display: grid; grid-template-columns: 180px 1fr 110px; align-items: center; gap: 10px; margin-bottom: 9px; font-size: 12.5px; }
  .track { height: 18px; background: #f1f5f9; border-radius: 6px; overflow: hidden; }
  .fill { height: 100%; border-radius: 6px; }
  .metric { text-align: right; font-variant-numeric: tabular-nums; font-weight: 600; font-size: 12px; }
  table { width: 100%; border-collapse: collapse; font-size: 12px; font-variant-numeric: tabular-nums; }
  th, td { padding: 7px 6px; border-bottom: 1px solid var(--border); text-align: left; }
  th { font-size: 10.5px; text-transform: uppercase; color: var(--muted); }
  td.num, th.num { text-align: right; }
  @media (max-width: 980px) { .kpis, .grid2 { grid-template-columns: 1fr; } }
</style>
</head>
<body>
<div class="wrap">
  <div class="topbar">
    <div>
      <h1>Industrial Equipment Telemetry &amp; Data Quality Explorer</h1>
      <p class="sub">10,000 Sensor Logs (UCI AI4I 2020) &bull; SQLite Profiling + IQR Outlier Audit + SciPy Hypothesis Tests &bull; By Ayush Jawale</p>
    </div>
    <div class="filters">
      <div class="fg">
        <label for="fType">Machine Tier</label>
        <select id="fType">
          <option value="ALL">All Tiers (L, M, H)</option>
          <option value="L">L (Low — 60%)</option>
          <option value="M">M (Medium — 30%)</option>
          <option value="H">H (High — 10%)</option>
        </select>
      </div>
      <div class="fg">
        <label for="fStatus">Operating Outcome</label>
        <select id="fStatus">
          <option value="ALL">All Observations</option>
          <option value="1">Failed Only (n=339)</option>
          <option value="0">Healthy Only (n=9,661)</option>
        </select>
      </div>
      <div class="fg">
        <label for="fZone">Operating Zone</label>
        <select id="fZone">
          <option value="ALL">All Operating Zones</option>
          <option value="Thermal Risk (dT<8.6 & RPM<1380)">Thermal Risk Zone</option>
          <option value="Power Out-of-Band (<3.5kW or >9kW)">Power Out-of-Band</option>
          <option value="High Wear-Torque (>=11,000)">High Wear-Torque</option>
          <option value="Normal Envelope">Normal Envelope</option>
        </select>
      </div>
      <button class="reset" id="resetBtn">Reset</button>
    </div>
  </div>

  <div class="kpis">
    <div class="kpi">
      <div class="lbl">Observations</div>
      <div class="val" id="kObs">-</div>
      <div class="note" id="kOut">-</div>
    </div>
    <div class="kpi">
      <div class="lbl">Equipment Failures</div>
      <div class="val" id="kFail">-</div>
      <div class="note" id="kRate">-</div>
    </div>
    <div class="kpi">
      <div class="lbl">Mean Power &amp; Torque</div>
      <div class="val" id="kPower">-</div>
      <div class="note" id="kTorque">-</div>
    </div>
    <div class="kpi">
      <div class="lbl">Mean Speed &amp; Tool Wear</div>
      <div class="val" id="kRpm">-</div>
      <div class="note" id="kWear">-</div>
    </div>
  </div>

  <div class="grid2">
    <div class="card">
      <h2>Operating Zone Failure Concentration</h2>
      <p class="csub">3 empirical SQL envelope rules capture 81.4% (276/339) of all failures in just 2.99% of runs.</p>
      <div id="zoneBars"></div>
    </div>
    <div class="card">
      <h2>Failure Mode Occurrences (Multi-Mode Overlaps)</h2>
      <p class="csub">HDF (115), OSF (98), PWF (95), TWF (46), and RNF (19) across filtered observations.</p>
      <div id="modeBars"></div>
    </div>
  </div>

  <div class="grid2">
    <div class="card">
      <h2>Data Quality &amp; IQR / Z-Score Outlier Audit</h2>
      <p class="csub">Power (100% fail rate) &amp; Torque (89.9% fail rate) IQR outliers signal hard physical stress.</p>
      <table>
        <thead>
          <tr><th>Sensor</th><th class="num">Median</th><th class="num">IQR Outliers</th><th class="num">|Z|&gt;3</th><th class="num">Outlier Fail %</th></tr>
        </thead>
        <tbody id="auditBody"></tbody>
      </table>
    </div>
    <div class="card">
      <h2>Non-Parametric Statistical Tests (Mann-Whitney U)</h2>
      <p class="csub" id="chiLine">-</p>
      <table>
        <thead>
          <tr><th>Feature</th><th class="num">Healthy Med</th><th class="num">Failed Med</th><th class="num">p-Value</th><th class="num">Effect r</th></tr>
        </thead>
        <tbody id="mwBody"></tbody>
      </table>
    </div>
  </div>
</div>

<script id="telemetry-data" type="application/json">__PAYLOAD__</script>
<script>
(function() {
  const D = JSON.parse(document.getElementById('telemetry-data').textContent);

  function render() {
    const t = document.getElementById('fType').value;
    const s = document.getElementById('fStatus').value;
    const z = document.getElementById('fZone').value;
    const rows = D.cube.filter(r =>
      (t === 'ALL' || r.machine_type === t) &&
      (s === 'ALL' || String(r.machine_failure) === s) &&
      (z === 'ALL' || r.operating_zone === z)
    );

    let obs = 0, out = 0, fail = 0, twf = 0, hdf = 0, pwf = 0, osf = 0, rnf = 0;
    let sumP = 0, sumT = 0, sumR = 0, sumW = 0;
    for (const r of rows) {
      obs += r.observations;
      out += r.iqr_outliers;
      if (r.machine_failure === 1) fail += r.observations;
      twf += r.twf; hdf += r.hdf; pwf += r.pwf; osf += r.osf; rnf += r.rnf;
      sumP += r.sum_power; sumT += r.sum_torque; sumR += r.sum_rpm; sumW += r.sum_wear;
    }

    const rate = obs ? (fail * 100 / obs) : 0;
    document.getElementById('kObs').textContent = obs.toLocaleString();
    document.getElementById('kOut').textContent = `${out.toLocaleString()} raw-sensor IQR outliers`;
    document.getElementById('kFail').textContent = fail.toLocaleString();
    document.getElementById('kRate').innerHTML = `<span class="badge ${rate > 5 ? 'b-red' : 'b-green'}">${rate.toFixed(2)}% Failure Rate</span>`;
    document.getElementById('kPower').textContent = obs ? `${Math.round(sumP / obs).toLocaleString()} W` : '-';
    document.getElementById('kTorque').textContent = obs ? `Avg Torque: ${(sumT / obs).toFixed(1)} Nm` : '-';
    document.getElementById('kRpm').textContent = obs ? `${Math.round(sumR / obs).toLocaleString()} rpm` : '-';
    document.getElementById('kWear').textContent = obs ? `Avg Tool Wear: ${(sumW / obs).toFixed(1)} min` : '-';

    // Zones
    const zOrder = [
      'Thermal Risk (dT<8.6 & RPM<1380)',
      'Power Out-of-Band (<3.5kW or >9kW)',
      'High Wear-Torque (>=11,000)',
      'Normal Envelope'
    ];
    const zMap = new Map(zOrder.map(k => [k, { obs: 0, fail: 0 }]));
    for (const r of rows) {
      const m = zMap.get(r.operating_zone);
      if (m) { m.obs += r.observations; if (r.machine_failure === 1) m.fail += r.observations; }
    }
    document.getElementById('zoneBars').innerHTML = zOrder.map(name => {
      const d = zMap.get(name);
      const fr = d.obs ? (d.fail * 100 / d.obs) : 0;
      const col = fr > 50 ? 'var(--red)' : 'var(--green)';
      return `<div class="bar-row">
        <div style="font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;" title="${name}">${name}</div>
        <div class="track"><div class="fill" style="width:${fr.toFixed(1)}%;background:${col};"></div></div>
        <div class="metric" style="color:${col};">${fr.toFixed(1)}% (${d.fail}/${d.obs})</div>
      </div>`;
    }).join('');

    // Modes
    const modes = [
      ['HDF (Heat Dissipation)', hdf, 'var(--red)'],
      ['OSF (Overstrain)', osf, 'var(--blue)'],
      ['PWF (Power Failure)', pwf, 'var(--blue)'],
      ['TWF (Tool Wear)', twf, 'var(--amber)'],
      ['RNF (Random Flag)', rnf, '#64748b']
    ];
    const maxM = Math.max(1, ...modes.map(m => m[1]));
    document.getElementById('modeBars').innerHTML = modes.map(([lbl, cnt, col]) => `
      <div class="bar-row">
        <div style="font-weight:600;">${lbl}</div>
        <div class="track"><div class="fill" style="width:${(cnt * 100 / maxM).toFixed(1)}%;background:${col};"></div></div>
        <div class="metric">${cnt} events</div>
      </div>
    `).join('');
  }

  document.getElementById('auditBody').innerHTML = D.audit.map(a => `
    <tr>
      <td><strong>${a.label}</strong></td>
      <td class="num">${a.median}</td>
      <td class="num">${a.iqr_outliers}</td>
      <td class="num">${a.zscore_outliers_gt3}</td>
      <td class="num" style="font-weight:700;color:${a.iqr_outlier_failure_rate_pct > 50 ? 'var(--red)' : 'var(--text)'};">${a.iqr_outlier_failure_rate_pct}%</td>
    </tr>
  `).join('');

  const cs = D.summary_stats.chi_square_type_vs_failure;
  const rf = D.summary_stats.rf_cv_diagnostics;
  document.getElementById('chiLine').textContent =
    `Chi² (Type vs Failure) = ${cs.chi2} (p=${cs.p_value}) | 5-Fold RF ROC-AUC = ${rf.cv_roc_auc_mean}, PR-AUC = ${rf.cv_pr_auc_mean}`;

  document.getElementById('mwBody').innerHTML = D.mann_whitney.map(m => `
    <tr>
      <td><strong>${m.label}</strong></td>
      <td class="num">${m.healthy_median}</td>
      <td class="num">${m.failed_median}</td>
      <td class="num">${m.mann_whitney_p < 0.0001 ? m.mann_whitney_p.toExponential(2) : m.mann_whitney_p.toFixed(4)}</td>
      <td class="num">${m.rank_biserial_effect}</td>
    </tr>
  `).join('');

  ['fType', 'fStatus', 'fZone'].forEach(id => document.getElementById(id).addEventListener('change', render));
  document.getElementById('resetBtn').addEventListener('click', () => {
    document.getElementById('fType').value = 'ALL';
    document.getElementById('fStatus').value = 'ALL';
    document.getElementById('fZone').value = 'ALL';
    render();
  });

  render();
})();
</script>
</body>
</html>
"""

def main() -> None:
    payload = DATA_JSON.read_text(encoding="utf-8").replace("</", "<\\/")
    OUT_HTML.write_text(HTML_TEMPLATE.replace("__PAYLOAD__", payload), encoding="utf-8")
    print(f"Built telemetry dashboard: {OUT_HTML} ({OUT_HTML.stat().st_size} bytes)")

if __name__ == "__main__":
    main()
