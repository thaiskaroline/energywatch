import { useState, useEffect, useRef } from "react";
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  LineChart,
  Line,
  ReferenceLine,
  Legend,
  BarChart,
  Bar,
} from "recharts";

// ── Palette ──────────────────────────────────────────────────────────────────
const C = {
  bg: "#050d14",
  surface: "#0a1a27",
  border: "#0e2d44",
  accent: "#00e5ff",
  accent2: "#ff6b35",
  accent3: "#7fff6f",
  warn: "#ffcc00",
  danger: "#ff3b5c",
  text: "#cde8f5",
  muted: "#4a7a9b",
};

// ── Data generators ───────────────────────────────────────────────────────────
function genHistorical() {
  const zones = ["Norte", "Sul", "Leste", "Oeste", "Centro"];
  const data = [];
  const now = Date.now();
  for (let i = 47; i >= 0; i--) {
    const t = new Date(now - i * 30 * 60 * 1000);
    const hour = t.getHours();
    const base = 2800 + Math.sin((hour / 24) * Math.PI * 2) * 800;
    const entry = {
      time: t.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" }),
    };
    let total = 0;
    zones.forEach((z) => {
      const v = Math.round(base * (0.15 + Math.random() * 0.1) + Math.random() * 200);
      entry[z] = v;
      total += v;
    });
    entry.total = total;
    entry.anomaly = total > 4200 || total < 2000;
    data.push(entry);
  }
  return { data, zones };
}

function genForecast() {
  const data = [];
  const now = new Date();
  now.setHours(0, 0, 0, 0);
  for (let day = 0; day < 7; day++) {
    for (let hour = 0; hour < 24; hour += 3) {
      const t = new Date(now.getTime() + day * 86400000 + hour * 3600000);
      const base = 3200 + Math.sin(((hour - 6) / 24) * Math.PI * 2) * 900;
      const noise = (Math.random() - 0.5) * 400;
      const yhat = Math.round(base + noise);
      const band = Math.round(200 + Math.random() * 300);
      data.push({
        label: `D+${day} ${String(hour).padStart(2, "0")}h`,
        day,
        hour,
        yhat,
        upper: yhat + band,
        lower: Math.max(yhat - band, 500),
        isWeekend: [0, 6].includes((t.getDay() + day) % 7),
      });
    }
  }
  return data;
}

function genAlerts() {
  const zones = ["Norte", "Sul", "Leste", "Oeste", "Centro"];
  const types = [
    { type: "PICO", severity: "danger", desc: "Consumo acima do limite operacional" },
    { type: "ANOMALIA", severity: "warn", desc: "Desvio estatístico detectado (>3σ)" },
    { type: "PREVISÃO", severity: "info", desc: "Pico previsto em 2h pelo modelo Prophet" },
    { type: "RECUPERAÇÃO", severity: "ok", desc: "Consumo normalizado após evento" },
  ];
  return Array.from({ length: 12 }, (_, i) => {
    const t = types[Math.floor(Math.random() * types.length)];
    const zone = zones[Math.floor(Math.random() * zones.length)];
    const minsAgo = Math.floor(Math.random() * 240);
    return {
      id: i,
      ...t,
      zone,
      value: Math.round(3800 + Math.random() * 1200),
      time: `${Math.floor(minsAgo / 60)}h ${minsAgo % 60}m atrás`,
      minsAgo,
    };
  }).sort((a, b) => a.minsAgo - b.minsAgo);
}

function genZoneStats() {
  return [
    { zone: "Norte", mw: 812, cap: 1000, load: 81 },
    { zone: "Sul", mw: 623, cap: 900, load: 69 },
    { zone: "Leste", mw: 978, cap: 1000, load: 98 },
    { zone: "Oeste", mw: 540, cap: 850, load: 64 },
    { zone: "Centro", mw: 1104, cap: 1200, load: 92 },
  ];
}

// ── Reusable UI ───────────────────────────────────────────────────────────────
const Badge = ({ severity }) => {
  const map = {
    danger: { bg: "#3d0a14", color: C.danger, label: "CRÍTICO" },
    warn: { bg: "#2d2000", color: C.warn, label: "ALERTA" },
    info: { bg: "#002233", color: C.accent, label: "INFO" },
    ok: { bg: "#0a1f0a", color: C.accent3, label: "OK" },
  };
  const s = map[severity] || map.info;
  return (
    <span
      style={{
        background: s.bg,
        color: s.color,
        border: `1px solid ${s.color}44`,
        borderRadius: 4,
        fontSize: 10,
        fontWeight: 700,
        letterSpacing: 1.5,
        padding: "2px 8px",
        fontFamily: "monospace",
      }}
    >
      {s.label}
    </span>
  );
};

const StatCard = ({ label, value, unit, sub, color = C.accent, pulse = false }) => (
  <div
    style={{
      background: C.surface,
      border: `1px solid ${C.border}`,
      borderRadius: 12,
      padding: "20px 24px",
      flex: 1,
      minWidth: 160,
      position: "relative",
      overflow: "hidden",
    }}
  >
    <div
      style={{
        position: "absolute",
        top: 0,
        left: 0,
        right: 0,
        height: 2,
        background: color,
        opacity: 0.8,
      }}
    />
    {pulse && (
      <span
        style={{
          position: "absolute",
          top: 14,
          right: 14,
          width: 8,
          height: 8,
          borderRadius: "50%",
          background: color,
          boxShadow: `0 0 8px ${color}`,
          animation: "pulse 1.5s ease-in-out infinite",
        }}
      />
    )}
    <div style={{ fontSize: 11, color: C.muted, letterSpacing: 1.5, marginBottom: 8, textTransform: "uppercase", fontFamily: "monospace" }}>
      {label}
    </div>
    <div style={{ fontSize: 32, fontWeight: 700, color, fontFamily: "'Space Mono', monospace", lineHeight: 1 }}>
      {value}
      <span style={{ fontSize: 14, color: C.muted, marginLeft: 4 }}>{unit}</span>
    </div>
    {sub && <div style={{ fontSize: 12, color: C.muted, marginTop: 6 }}>{sub}</div>}
  </div>
);

// ── Custom Tooltip ────────────────────────────────────────────────────────────
const CustomTooltip = ({ active, payload, label }) => {
  if (!active || !payload?.length) return null;
  return (
    <div
      style={{
        background: "#0d2035",
        border: `1px solid ${C.border}`,
        borderRadius: 8,
        padding: "10px 14px",
        fontSize: 12,
        fontFamily: "monospace",
        color: C.text,
      }}
    >
      <div style={{ color: C.muted, marginBottom: 6 }}>{label}</div>
      {payload.map((p) => (
        <div key={p.name} style={{ color: p.color || C.text }}>
          {p.name}: <strong>{typeof p.value === "number" ? p.value.toLocaleString() : p.value} MW</strong>
        </div>
      ))}
    </div>
  );
};

// ── SCREEN: Consumo Atual ─────────────────────────────────────────────────────
function ScreenConsumo() {
  const { data, zones } = genHistorical();
  const zoneStats = genZoneStats();
  const latest = data[data.length - 1];
  const ZONE_COLORS = [C.accent, C.accent2, "#a78bfa", C.accent3, "#fb923c"];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
      {/* KPI row */}
      <div style={{ display: "flex", gap: 16, flexWrap: "wrap" }}>
        <StatCard label="Consumo Total" value={(latest.total / 1000).toFixed(2)} unit="GW" sub="Últimos 30 min" color={C.accent} pulse />
        <StatCard label="Zona Crítica" value="Leste" unit="" sub="Carga: 98%" color={C.danger} />
        <StatCard label="Anomalias" value={data.filter((d) => d.anomaly).length} unit="" sub="Últimas 24h" color={C.warn} />
        <StatCard label="Eficiência" value="87.4" unit="%" sub="vs. baseline previsto" color={C.accent3} />
      </div>

      {/* Main area chart */}
      <div style={{ background: C.surface, border: `1px solid ${C.border}`, borderRadius: 12, padding: 24 }}>
        <div style={{ marginBottom: 16, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div>
            <div style={{ fontSize: 13, color: C.muted, letterSpacing: 1, textTransform: "uppercase", fontFamily: "monospace" }}>
              Consumo por Zona — Últimas 24h
            </div>
          </div>
          <div style={{ display: "flex", gap: 16 }}>
            {zones.map((z, i) => (
              <span key={z} style={{ fontSize: 11, color: ZONE_COLORS[i], fontFamily: "monospace" }}>
                ■ {z}
              </span>
            ))}
          </div>
        </div>
        <ResponsiveContainer width="100%" height={280}>
          <AreaChart data={data} margin={{ top: 0, right: 0, left: -10, bottom: 0 }}>
            <defs>
              {zones.map((z, i) => (
                <linearGradient key={z} id={`g${i}`} x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor={ZONE_COLORS[i]} stopOpacity={0.3} />
                  <stop offset="95%" stopColor={ZONE_COLORS[i]} stopOpacity={0} />
                </linearGradient>
              ))}
            </defs>
            <CartesianGrid strokeDasharray="3 3" stroke={C.border} />
            <XAxis dataKey="time" tick={{ fill: C.muted, fontSize: 10, fontFamily: "monospace" }} interval={5} />
            <YAxis tick={{ fill: C.muted, fontSize: 10, fontFamily: "monospace" }} />
            <Tooltip content={<CustomTooltip />} />
            {zones.map((z, i) => (
              <Area
                key={z}
                type="monotone"
                dataKey={z}
                stackId="1"
                stroke={ZONE_COLORS[i]}
                fill={`url(#g${i})`}
                strokeWidth={1.5}
              />
            ))}
          </AreaChart>
        </ResponsiveContainer>
      </div>

      {/* Zone bar stats */}
      <div style={{ background: C.surface, border: `1px solid ${C.border}`, borderRadius: 12, padding: 24 }}>
        <div style={{ fontSize: 13, color: C.muted, letterSpacing: 1, textTransform: "uppercase", fontFamily: "monospace", marginBottom: 16 }}>
          Carga por Zona — Capacidade Instalada
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          {zoneStats.map((z, i) => (
            <div key={z.zone}>
              <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}>
                <span style={{ fontSize: 12, color: C.text, fontFamily: "monospace" }}>{z.zone}</span>
                <span
                  style={{
                    fontSize: 12,
                    fontFamily: "monospace",
                    color: z.load > 90 ? C.danger : z.load > 70 ? C.warn : C.accent3,
                  }}
                >
                  {z.mw} MW / {z.cap} MW ({z.load}%)
                </span>
              </div>
              <div style={{ background: C.border, borderRadius: 4, height: 6, overflow: "hidden" }}>
                <div
                  style={{
                    width: `${z.load}%`,
                    height: "100%",
                    borderRadius: 4,
                    background: z.load > 90 ? C.danger : z.load > 70 ? C.warn : ZONE_COLORS[i],
                    transition: "width 1s ease",
                  }}
                />
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

// ── SCREEN: Previsão 7 Dias ───────────────────────────────────────────────────
function ScreenForecast() {
  const forecast = genForecast();
  const daily = Array.from({ length: 7 }, (_, d) => {
    const slice = forecast.filter((f) => f.day === d);
    return {
      label: `D+${d}`,
      peak: Math.max(...slice.map((f) => f.yhat)),
      avg: Math.round(slice.reduce((s, f) => s + f.yhat, 0) / slice.length),
      upper: Math.max(...slice.map((f) => f.upper)),
      lower: Math.min(...slice.map((f) => f.lower)),
    };
  });

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
      {/* Info banner */}
      <div
        style={{
          background: "#001830",
          border: `1px solid ${C.accent}33`,
          borderRadius: 10,
          padding: "14px 20px",
          display: "flex",
          alignItems: "center",
          gap: 12,
          fontSize: 13,
          color: C.muted,
          fontFamily: "monospace",
        }}
      >
        <span style={{ color: C.accent, fontSize: 18 }}>⚡</span>
        Modelo Prophet treinado por zona/hora · Bandas de confiança 80% · Atualização: todo ciclo de 30 min
      </div>

      {/* 7-day area chart with confidence bands */}
      <div style={{ background: C.surface, border: `1px solid ${C.border}`, borderRadius: 12, padding: 24 }}>
        <div style={{ fontSize: 13, color: C.muted, letterSpacing: 1, textTransform: "uppercase", fontFamily: "monospace", marginBottom: 16 }}>
          Previsão de Demanda — Próximos 7 Dias (Prophet)
        </div>
        <ResponsiveContainer width="100%" height={300}>
          <AreaChart data={forecast} margin={{ top: 0, right: 0, left: -10, bottom: 0 }}>
            <defs>
              <linearGradient id="bandGrad" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor={C.accent} stopOpacity={0.15} />
                <stop offset="95%" stopColor={C.accent} stopOpacity={0.02} />
              </linearGradient>
              <linearGradient id="yhatGrad" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor={C.accent} stopOpacity={0.4} />
                <stop offset="95%" stopColor={C.accent} stopOpacity={0.05} />
              </linearGradient>
            </defs>
            <CartesianGrid strokeDasharray="3 3" stroke={C.border} />
            <XAxis dataKey="label" tick={{ fill: C.muted, fontSize: 10, fontFamily: "monospace" }} interval={3} />
            <YAxis tick={{ fill: C.muted, fontSize: 10, fontFamily: "monospace" }} />
            <Tooltip content={<CustomTooltip />} />
            <Area type="monotone" dataKey="upper" stroke="none" fill="url(#bandGrad)" name="Limite Sup." />
            <Area type="monotone" dataKey="lower" stroke="none" fill={C.bg} name="Limite Inf." />
            <Area type="monotone" dataKey="yhat" stroke={C.accent} strokeWidth={2} fill="url(#yhatGrad)" name="Previsão (MW)" />
          </AreaChart>
        </ResponsiveContainer>
      </div>

      {/* Daily summary */}
      <div style={{ background: C.surface, border: `1px solid ${C.border}`, borderRadius: 12, padding: 24 }}>
        <div style={{ fontSize: 13, color: C.muted, letterSpacing: 1, textTransform: "uppercase", fontFamily: "monospace", marginBottom: 16 }}>
          Resumo Diário — Pico Previsto
        </div>
        <ResponsiveContainer width="100%" height={200}>
          <BarChart data={daily} margin={{ top: 0, right: 0, left: -10, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke={C.border} />
            <XAxis dataKey="label" tick={{ fill: C.muted, fontSize: 11, fontFamily: "monospace" }} />
            <YAxis tick={{ fill: C.muted, fontSize: 10, fontFamily: "monospace" }} />
            <Tooltip content={<CustomTooltip />} />
            <Bar dataKey="peak" name="Pico (MW)" fill={C.accent2} radius={[4, 4, 0, 0]} opacity={0.85} />
            <Bar dataKey="avg" name="Média (MW)" fill={C.accent} radius={[4, 4, 0, 0]} opacity={0.6} />
          </BarChart>
        </ResponsiveContainer>
      </div>

      {/* Interval table */}
      <div style={{ background: C.surface, border: `1px solid ${C.border}`, borderRadius: 12, padding: 24 }}>
        <div style={{ fontSize: 13, color: C.muted, letterSpacing: 1, textTransform: "uppercase", fontFamily: "monospace", marginBottom: 16 }}>
          Intervalos de Confiança por Dia
        </div>
        <table style={{ width: "100%", borderCollapse: "collapse", fontFamily: "monospace", fontSize: 12 }}>
          <thead>
            <tr>
              {["Dia", "Previsto (MW)", "Mín. IC80", "Máx. IC80", "Δ Banda"].map((h) => (
                <th key={h} style={{ color: C.muted, textAlign: "left", padding: "6px 12px", borderBottom: `1px solid ${C.border}` }}>
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {daily.map((d) => (
              <tr key={d.label} style={{ borderBottom: `1px solid ${C.border}22` }}>
                <td style={{ padding: "8px 12px", color: C.accent }}>{d.label}</td>
                <td style={{ padding: "8px 12px", color: C.text }}>{d.avg.toLocaleString()}</td>
                <td style={{ padding: "8px 12px", color: C.accent3 }}>{d.lower.toLocaleString()}</td>
                <td style={{ padding: "8px 12px", color: C.accent2 }}>{d.upper.toLocaleString()}</td>
                <td style={{ padding: "8px 12px", color: C.muted }}>±{Math.round((d.upper - d.lower) / 2).toLocaleString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

// ── SCREEN: Alertas ───────────────────────────────────────────────────────────
function ScreenAlertas() {
  const alerts = genAlerts();
  const counts = {
    danger: alerts.filter((a) => a.severity === "danger").length,
    warn: alerts.filter((a) => a.severity === "warn").length,
    info: alerts.filter((a) => a.severity === "info").length,
    ok: alerts.filter((a) => a.severity === "ok").length,
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
      {/* Summary */}
      <div style={{ display: "flex", gap: 16, flexWrap: "wrap" }}>
        <StatCard label="Críticos" value={counts.danger} unit="" sub="Ação imediata necessária" color={C.danger} pulse={counts.danger > 0} />
        <StatCard label="Alertas" value={counts.warn} unit="" sub="Monitorar de perto" color={C.warn} />
        <StatCard label="Informativos" value={counts.info} unit="" sub="Previsões ativas" color={C.accent} />
        <StatCard label="Resolvidos" value={counts.ok} unit="" sub="Nas últimas 4h" color={C.accent3} />
      </div>

      {/* Alert feed */}
      <div style={{ background: C.surface, border: `1px solid ${C.border}`, borderRadius: 12, padding: 24 }}>
        <div style={{ fontSize: 13, color: C.muted, letterSpacing: 1, textTransform: "uppercase", fontFamily: "monospace", marginBottom: 20 }}>
          Feed de Alertas — Tempo Real
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          {alerts.map((a) => (
            <div
              key={a.id}
              style={{
                display: "flex",
                alignItems: "center",
                gap: 16,
                padding: "14px 16px",
                borderRadius: 8,
                background: "#0d1e2e",
                border: `1px solid ${a.severity === "danger" ? C.danger + "44" : a.severity === "warn" ? C.warn + "33" : C.border}`,
                transition: "border-color 0.2s",
              }}
            >
              <Badge severity={a.severity} />
              <div style={{ flex: 1 }}>
                <div style={{ fontSize: 13, color: C.text, fontFamily: "monospace", marginBottom: 2 }}>
                  <span style={{ color: C.accent }}>[{a.zone}]</span> {a.desc}
                </div>
                <div style={{ fontSize: 11, color: C.muted }}>
                  {a.type} · {a.value.toLocaleString()} MW detectado
                </div>
              </div>
              <div style={{ fontSize: 11, color: C.muted, fontFamily: "monospace", whiteSpace: "nowrap" }}>{a.time}</div>
            </div>
          ))}
        </div>
      </div>

      {/* Anomaly heatmap (simulated) */}
      <div style={{ background: C.surface, border: `1px solid ${C.border}`, borderRadius: 12, padding: 24 }}>
        <div style={{ fontSize: 13, color: C.muted, letterSpacing: 1, textTransform: "uppercase", fontFamily: "monospace", marginBottom: 16 }}>
          Mapa de Anomalias — Últimas 24h por Zona/Hora
        </div>
        <div style={{ overflowX: "auto" }}>
          <div style={{ display: "grid", gridTemplateColumns: "60px repeat(24, 1fr)", gap: 2, minWidth: 700 }}>
            <div />
            {Array.from({ length: 24 }, (_, h) => (
              <div key={h} style={{ fontSize: 9, color: C.muted, textAlign: "center", fontFamily: "monospace" }}>
                {String(h).padStart(2, "0")}
              </div>
            ))}
            {["Norte", "Sul", "Leste", "Oeste", "Centro"].map((z) => (
              <>
                <div key={`${z}-label`} style={{ fontSize: 11, color: C.muted, fontFamily: "monospace", display: "flex", alignItems: "center" }}>
                  {z}
                </div>
                {Array.from({ length: 24 }, (_, h) => {
                  const v = Math.random();
                  const color =
                    v > 0.9 ? C.danger : v > 0.75 ? C.accent2 : v > 0.55 ? C.warn : v > 0.3 ? C.accent : "#0a2030";
                  return (
                    <div
                      key={`${z}-${h}`}
                      title={`${z} ${h}h: ${(v * 100).toFixed(0)}% anomalia`}
                      style={{
                        height: 22,
                        borderRadius: 2,
                        background: color,
                        opacity: 0.85,
                        cursor: "pointer",
                      }}
                    />
                  );
                })}
              </>
            ))}
          </div>
          <div style={{ display: "flex", gap: 16, marginTop: 12, fontSize: 11, fontFamily: "monospace", color: C.muted }}>
            <span style={{ color: "#0a2030" }}>■</span> Normal &nbsp;
            <span style={{ color: C.accent }}>■</span> Leve &nbsp;
            <span style={{ color: C.warn }}>■</span> Moderado &nbsp;
            <span style={{ color: C.accent2 }}>■</span> Alto &nbsp;
            <span style={{ color: C.danger }}>■</span> Crítico
          </div>
        </div>
      </div>
    </div>
  );
}

// ── ROOT APP ──────────────────────────────────────────────────────────────────
export default function EnergyWatch() {
  const [screen, setScreen] = useState("consumo");
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const id = setInterval(() => setTick((t) => t + 1), 30000);
    return () => clearInterval(id);
  }, []);

  const nav = [
    { id: "consumo", label: "⚡ Consumo Atual" },
    { id: "forecast", label: "📈 Previsão 7 Dias" },
    { id: "alertas", label: "🔔 Alertas" },
  ];

  return (
    <div
      style={{
        background: C.bg,
        minHeight: "100vh",
        color: C.text,
        fontFamily: "'IBM Plex Mono', 'Space Mono', monospace",
        padding: 0,
      }}
    >
      <style>{`
        @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;600;700&display=swap');
        @keyframes pulse { 0%,100%{opacity:1;transform:scale(1)} 50%{opacity:0.6;transform:scale(1.4)} }
        * { box-sizing: border-box; margin: 0; }
        ::-webkit-scrollbar { width: 6px; height: 6px; }
        ::-webkit-scrollbar-track { background: #050d14; }
        ::-webkit-scrollbar-thumb { background: #0e2d44; border-radius: 3px; }
      `}</style>

      {/* Header */}
      <div
        style={{
          background: "#060f1a",
          borderBottom: `1px solid ${C.border}`,
          padding: "0 32px",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          height: 60,
          position: "sticky",
          top: 0,
          zIndex: 100,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
          <div
            style={{
              width: 34,
              height: 34,
              borderRadius: 8,
              background: `linear-gradient(135deg, ${C.accent}, #006688)`,
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              fontSize: 18,
            }}
          >
            ⚡
          </div>
          <div>
            <div style={{ fontSize: 15, fontWeight: 700, letterSpacing: 1, color: C.text }}>ENERGY<span style={{ color: C.accent }}>WATCH</span></div>
            <div style={{ fontSize: 10, color: C.muted, letterSpacing: 2 }}>SMART GRID ANALYTICS</div>
          </div>
        </div>

        {/* Live indicator */}
        <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 11, color: C.muted }}>
          <span
            style={{
              width: 7,
              height: 7,
              borderRadius: "50%",
              background: C.accent3,
              display: "inline-block",
              animation: "pulse 2s ease-in-out infinite",
            }}
          />
          LIVE · {new Date().toLocaleTimeString("pt-BR")}
        </div>
      </div>

      {/* Nav tabs */}
      <div
        style={{
          background: C.surface,
          borderBottom: `1px solid ${C.border}`,
          padding: "0 32px",
          display: "flex",
          gap: 4,
        }}
      >
        {nav.map((n) => (
          <button
            key={n.id}
            onClick={() => setScreen(n.id)}
            style={{
              background: "none",
              border: "none",
              borderBottom: screen === n.id ? `2px solid ${C.accent}` : "2px solid transparent",
              color: screen === n.id ? C.accent : C.muted,
              padding: "14px 20px",
              fontSize: 12,
              cursor: "pointer",
              fontFamily: "inherit",
              letterSpacing: 0.5,
              transition: "color 0.2s",
            }}
          >
            {n.label}
          </button>
        ))}
      </div>

      {/* Content */}
      <div style={{ maxWidth: 1200, margin: "0 auto", padding: "32px 24px" }}>
        {/* Architecture breadcrumb */}
        <div
          style={{
            fontSize: 10,
            color: C.muted,
            fontFamily: "monospace",
            marginBottom: 24,
            display: "flex",
            gap: 6,
            alignItems: "center",
            flexWrap: "wrap",
          }}
        >
          {["UCI Dataset", "PySpark ETL", "Prophet Forecast", "Delta Lake / ADLS", "FastAPI", "React + Recharts"].map((s, i, arr) => (
            <>
              <span key={s} style={{ color: i === arr.length - 1 ? C.accent : C.muted }}>
                {s}
              </span>
              {i < arr.length - 1 && <span style={{ color: C.border }}>→</span>}
            </>
          ))}
        </div>

        {screen === "consumo" && <ScreenConsumo />}
        {screen === "forecast" && <ScreenForecast />}
        {screen === "alertas" && <ScreenAlertas />}
      </div>
    </div>
  );
}
