import React, { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  Button,
  Select,
  ConfigProvider,
  InputNumber,
  Alert,
  Spin,
  Tooltip,
} from "antd";
import "./main.css";
const pct = (n) => (n == null ? "—" : (n / 100).toFixed(2) + "%");
const seconds = (n) => (n == null ? "—" : (n / 1000).toFixed(3) + " s");
const num = (n) => n.toLocaleString("en-US");
const init = { start: 1, end_day: 14, channel: "", city: "", station: "" };
const menu = ["Overview", "Field policy", "Export log"];
const days = Array.from({ length: 14 }, (_, i) => i + 1);
const opts = (list) =>
  list.map((x) => ({
    value: x,
    label: typeof x === "number" ? "Dec " + x : x,
  }));
async function api(path, token, body, signal) {
  const r = await fetch("/api/v1/" + path, {
    method: body ? "POST" : "GET",
    signal,
    headers: {
      "Content-Type": "application/json",
      Authorization: "Bearer " + token,
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) throw Error((await r.json()).message);
  return r.headers.get("content-type").includes("csv") ? r.blob() : r.json();
}
function LoadChart({ values, limit }) {
  const [hour, setHour] = useState(null);
  const max = Math.max(limit + 6, ...values),
    x = (i) => 38 + i * 20,
    y = (n) => 202 - (n * 177) / max;
  const path = values.map((n, i) => [x(i), y(n)].join(",")).join(" ");
  return (
    <section>
      <h2>
        Concurrent sessions{" "}
        <small>
          {hour === null
            ? "Peak " + Math.max(...values)
            : String(hour).padStart(2, "0") +
              ":00 · " +
              values[hour] +
              " sessions"}
        </small>
      </h2>
      <div className="hint">Highest simultaneous load by hour · UTC</div>
      <svg
        viewBox="0 0 516 236"
        role="img"
        aria-label="Hourly peak sessions"
        onMouseLeave={() => setHour(null)}
      >
        {[0, 6, 12, 18, 24].map((n) => (
          <g key={n}>
            <path stroke="#e3e9f2" d={"M38 " + y(n) + "h460"} />
            <text x="7" y={y(n) + 4}>
              {n}
            </text>
          </g>
        ))}
        <polygon fill="#e9efff" points={"38,202 " + path + " 498,202"} />
        <polyline
          stroke="#344bdb"
          fill="none"
          strokeWidth="3"
          strokeLinejoin="round"
          points={path}
        />
        <path
          stroke="#c76e19"
          strokeWidth="1.8"
          strokeDasharray="5 4"
          d={"M38 " + y(limit) + "h460"}
        />
        <text x="416" y={y(limit) - 10} style={{ fill: "#a45012" }}>
          Limit {limit}
        </text>
        {values.map((n, i) => (
          <g key={i} onMouseEnter={() => setHour(i)}>
            {(i % 4 === 0 || i === 23) && (
              <text x={x(i) - 8} y="225">
                {String(i).padStart(2, "0")}
              </text>
            )}
            {(hour === i || n > limit) && (
              <circle
                cx={x(i)}
                cy={y(n)}
                r={hour === i ? 5 : 3.5}
                fill={n > limit ? "#c76e19" : "#344bdb"}
              />
            )}
            <rect x={x(i) - 10} width="20" height="207" fill="transparent" />
          </g>
        ))}
      </svg>
    </section>
  );
}
function Grid({ heads, rows }) {
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            {heads.map((h) => (
              <th key={h}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              {r.map((d, j) => (
                <td key={j}>{d}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {!rows.length && <p>No results for this selection.</p>}
    </div>
  );
}
function Stats({ data }) {
  const { metrics: m, funnel, channels, stations, qa } = data;
  const stats = [
    ["Intake", num(m.intake), "New sessions"],
    ["AI coverage", pct(m.ai_bp), "AI replies / intake"],
    ["Completed", pct(m.complete_bp), "Registrations / intake"],
    ["First reply", seconds(m.mean_ms), "P95 " + seconds(m.p95_ms)],
    ["Attendance", pct(m.attendance_bp), "Excludes cancellations"],
    ["Handoffs", pct(m.handoff_bp), "Requests / intake"],
    ["Hired", num(m.hired), "Confirmed hires"],
  ];
  return (
    <>
      <section className="stats">
        {stats.map(([label, v, desc]) => (
          <div key={label}>
            <span>{label}</span>
            <b>{v}</b>
            <small>{desc}</small>
          </div>
        ))}
      </section>
      <div className="top">
        <section className="funnel">
          <h2>
            Recruitment funnel <small>Share of intake</small>
          </h2>
          {["Intake", "Completed", "Booked", "Attended", "Hired"].map(
            (name, i) => {
              const w = (funnel[i] * 100) / (m.intake || 1);
              return (
                <div className="stage" key={name}>
                  <span>{name}</span>
                  <div>
                    <div
                      style={{
                        width: w + "%",
                        background: [
                          "#344bdb",
                          "#5267ea",
                          "#7586ef",
                          "#96a4f5",
                          "#009581",
                        ][i],
                      }}
                    />
                  </div>
                  <strong>{num(funnel[i])}</strong>
                  <span>{m.intake ? w.toFixed(1) + "%" : "—"}</span>
                </div>
              );
            },
          )}
        </section>
        <LoadChart values={data.peaks} limit={data.capacity} />
      </div>
      <div className="bottom">
        <section>
          <h2>Channel results</h2>
          <Grid
            heads={["Channel", "Intake", "Hired", "Hire rate"]}
            rows={channels.map(([k, n, h, b]) => [k, num(n), h, pct(b)])}
          />
        </section>
        <section>
          <h2>
            Station shortfall{" "}
            <Tooltip title="Open positions equal the fixed station target minus hires in the selected cohort, floored at zero.">
              <small>ⓘ</small>
            </Tooltip>
          </h2>
          <Grid
            heads={["Station", "Hired", "Target", "Open"]}
            rows={stations.map(([k, h, t, o]) => [
              k,
              h,
              t,
              <strong style={{ color: o ? "#b25b0e" : "#098371" }}>{o}</strong>,
            ])}
          />
        </section>
        <section>
          <h2>AI quality</h2>
          <div className="qa">
            <span>
              Sampled <b>{qa.sampled}</b>
            </span>
            <span>
              Violations <b>{qa.violations}</b>
            </span>
          </div>
          <Grid heads={["Knowledge gaps", "Cases"]} rows={qa.gaps} />
        </section>
      </div>
    </>
  );
}
function Policy({ data, role, send }) {
  const [days, setDays] = useState(60);
  const pending = data.history.some((r) => !r[4]);
  return (
    <div className="top">
      <section>
        <h2>
          Phone token <small>Level 3 · Required</small>
        </h2>
        <p>Retention in days · An independent reviewer must approve changes.</p>
        <div className="row">
          <InputNumber
            aria-label="Retention days"
            min={1}
            max={365}
            precision={0}
            value={days}
            onChange={setDays}
          />
          <Button
            type="primary"
            disabled={!days || pending || role !== "editor"}
            onClick={() =>
              send("draft", { days, version: data.published.version })
            }
          >
            Submit for review
          </Button>
        </div>
        <p>
          {pending
            ? "Switch to Reviewer to check the change and publish."
            : "Only previously approved versions can be restored."}
        </p>
        <Grid
          heads={["Version", "Days", "Status", "Action"]}
          rows={data.history.map(([id, old, n, a, r, s]) => [
            "v" + id + (s ? " from v" + s : ""),
            (old ? old + " → " : "") + n,
            r ? "Approved" : "In review",
            id === data.published.version ? (
              "Live"
            ) : (
              <Button
                size="small"
                disabled={role !== "reviewer" || (!!r && pending)}
                onClick={() =>
                  send("policy/" + id + "/" + (r ? "rollback" : "publish"), {})
                }
              >
                {r ? "Restore" : "Publish"}
              </Button>
            ),
          ])}
        />
      </section>
      <section>
        <h2>Published model policy</h2>
        <pre>{JSON.stringify(data.published, null, 2)}</pre>
      </section>
    </div>
  );
}
function App() {
  const [tab, pick] = useState(0),
    [role, setRole] = useState("editor"),
    [auth, login] = useState(null),
    [f, filter] = useState(init),
    [view, set] = useState(null),
    [err, error] = useState(""),
    [tick, reload] = useState(0);
  const query = "?" + new URLSearchParams(f),
    path = ["overview" + query, "policy", "exports"][tab];
  const key = role + path + tick;
  useEffect(() => {
    const c = new AbortController();
    api("demo/" + role, "", {}, c.signal)
      .then((res) => login({ role, token: res.token }))
      .catch((e) => {
        if (!c.signal.aborted) error(e.message);
      });
    return () => c.abort();
  }, [role]);
  useEffect(() => {
    if (auth?.role !== role) return;
    const c = new AbortController();
    error("");
    api(path, auth.token, null, c.signal)
      .then((data) => set({ key, data }))
      .catch((e) => {
        if (!c.signal.aborted) error(e.message);
      });
    return () => c.abort();
  }, [auth, key]);
  async function send(url, body) {
    try {
      const res = await api(url, auth.token, body);
      if (res instanceof Blob) {
        const a = document.createElement("a");
        a.href = URL.createObjectURL(res);
        a.download = "relay.csv";
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 10000);
      } else reload((v) => v + 1);
    } catch (e) {
      error(e.message);
    }
  }
  const select = (field, title, list) => (
    <Select
      aria-label={title}
      value={f[field]}
      options={[{ value: "", label: title }, ...opts(list)]}
      onChange={(v) =>
        filter({
          ...f,
          [field]: v,
          ...(field === "city" ? { station: "" } : {}),
        })
      }
    />
  );
  return (
    <>
      <header>
        <nav>
          <div className="brand">
            <i>↗</i>Relay
          </div>
          {menu.map((m, i) => (
            <button
              key={m}
              className={tab === i ? "on" : ""}
              onClick={() => pick(i)}
            >
              {m}
            </button>
          ))}
          <span className="dot">● Synthetic data</span>
          <Select
            aria-label="Demo role"
            value={role}
            onChange={setRole}
            options={["editor", "reviewer"].map((v) => ({
              value: v,
              label: v === "editor" ? "Editor" : "Reviewer",
            }))}
          />
        </nav>
      </header>
      <main>
        <div className="heading">
          <h1>{["Recruitment overview", "Field policy", "Export log"][tab]}</h1>
          {tab === 0 && (
            <Button
              size="large"
              type="primary"
              disabled={view?.key !== key}
              onClick={() => send("export" + query, {})}
            >
              ↓ &nbsp;Export CSV
            </Button>
          )}
        </div>
        {tab === 0 && (
          <div className="row">
            <div className="dates">
              <Select
                aria-label="From"
                options={opts(days)}
                value={f.start}
                onChange={(v) =>
                  filter({ ...f, start: v, end_day: Math.max(f.end_day, v) })
                }
              />
              –
              <Select
                aria-label="Through"
                options={opts(days.filter((d) => d >= f.start))}
                value={f.end_day}
                onChange={(v) => filter({ ...f, end_day: v })}
              />
              <span>2026</span>
            </div>
            {select("channel", "All channels", [
              "QR",
              "Referral",
              "Social",
              "Walk-in",
            ])}
            {select("city", "All cities", ["Bay", "Glen"])}
            {select(
              "station",
              "All stations",
              f.city === "Bay"
                ? ["Pier", "Harbor"]
                : f.city === "Glen"
                  ? ["Park", "Lake"]
                  : ["Pier", "Harbor", "Park", "Lake"],
            )}
            <Button type="text" onClick={() => filter(init)}>
              Reset
            </Button>
          </div>
        )}
        {err && <Alert type="error" message={err} />}
        {view?.key !== key ? (
          !err && <Spin />
        ) : tab === 0 ? (
          <Stats data={view.data} />
        ) : tab === 1 ? (
          <Policy data={view.data} role={role} send={send} />
        ) : (
          <section>
            <h2>Last 50 CSV exports</h2>
            <Grid
              heads={["ID", "Actor", "Cohort", "Time (UTC)"]}
              rows={view.data.map(([id, a, s, t]) => [
                id,
                a,
                Object.entries(JSON.parse(s))
                  .filter((x) => x[1])
                  .map((x) => x.join(" = "))
                  .join(" · "),
                new Date(t).toISOString(),
              ])}
            />
          </section>
        )}
      </main>
    </>
  );
}
createRoot(document.getElementById("root")).render(
  <ConfigProvider
    theme={{
      token: {
        colorPrimary: "#344bdb",
        controlHeight: 36,
        fontFamily: "Segoe UI,Arial,sans-serif",
      },
    }}
  >
    <App />
  </ConfigProvider>,
);
