//! A small local web UI over the scenario model and the expert panel.
//!
//! Hand-rolled HTTP on tokio (already a dependency) so the SBOM doesn't
//! grow. Binds to 127.0.0.1 only. Routes:
//!
//! | route | returns |
//! | --- | --- |
//! | `GET /` | the single-page UI (`web/index.html`) |
//! | `GET /api/states` | every state's code and name |
//! | `GET /api/compare?state=PA` | baseline plus all four scenario estimates, with explanations |
//! | `GET /api/panel` | which model access the server offers (offline, own key, team password) |
//! | `POST /api/panel/check` `{password}` | whether the password unlocks the team key (no quota used) |
//! | `POST /api/ask` `{question, state, api_key?, password?}` | the panel's answer, experts consulted, models, audit trail, citation check |
//!
//! Model access for `/api/ask` ([`PanelAccess`]): a visitor's own OpenRouter
//! key (`api_key`, used for that request only, never logged or stored); the
//! team's key behind a shared password (`HOUSING_PANEL_PASSWORD`, with a daily
//! question limit, `HOUSING_PANEL_DAILY_LIMIT`, default 200); otherwise the
//! server's default panel. With no password set, the default panel is whatever
//! the environment configures (live with `OPENROUTER_API_KEY`, else offline).

use crate::engine::Assumptions;
use crate::models::{Backend, Host, ModelPlan, Registry};
use crate::ontology::Ontology;
use crate::panel::Panel;
use crate::state;
use serde_json::{json, Value};
use std::collections::BTreeMap;
use std::sync::Mutex;
use tokio::io::{AsyncBufReadExt, AsyncReadExt, AsyncWriteExt, BufReader};
use tokio::net::TcpListener;

const INDEX: &str = include_str!("../web/index.html");
const MAX_BODY: usize = 64 * 1024;

/// A response: status, content type, body.
pub struct Reply {
    pub status: u16,
    pub content_type: &'static str,
    pub body: String,
}

fn json_reply(status: u16, v: Value) -> Reply {
    Reply {
        status,
        content_type: "application/json",
        body: v.to_string(),
    }
}

fn query_param<'a>(query: &'a str, key: &str) -> Option<&'a str> {
    query
        .split('&')
        .find_map(|kv| kv.strip_prefix(key)?.strip_prefix('='))
}

/// Routes that don't need the panel. Pure, so it is unit-tested directly.
pub fn route_static(method: &str, path: &str) -> Option<Reply> {
    let (path, query) = path.split_once('?').unwrap_or((path, ""));
    match (method, path) {
        ("GET", "/") => Some(Reply {
            status: 200,
            content_type: "text/html; charset=utf-8",
            body: INDEX.to_string(),
        }),
        ("GET", "/api/states") => Some(json_reply(
            200,
            json!(state::in_scope()
                .iter()
                .map(|s| json!({"abbr": s.abbr, "name": s.name}))
                .collect::<Vec<_>>()),
        )),
        ("GET", "/api/compare") => {
            let q = query_param(query, "state").unwrap_or("");
            let Some(s) = state::find_in_scope(q) else {
                return Some(json_reply(400, json!({"error": state::out_of_scope(q)})));
            };
            let a = Assumptions::bundled();
            let cond = crate::forecast::Conditions::from_args(&serde_json::json!({
                "rate_shift_pp": query_param(query, "rate"),
                "migration_factor": query_param(query, "migration"),
                "price_shift_pp": query_param(query, "price"),
            }));
            let b = s.baseline_with(&cond);
            let flow = s.baseline_flow(&cond);
            let pace = s.recent_pace();
            let bt = &crate::forecast::model().backtest;
            let scenarios: Vec<Value> = a
                .scenarios
                .iter()
                .filter_map(|spec| a.estimate_with(&spec.id, s, &cond).ok())
                .map(|e| {
                    json!({
                        "id": e.scenario,
                        "label": e.label,
                        "low": e.low.round(),
                        "central": e.central.round(),
                        "high": e.high.round(),
                        "central_by_year": e.central_by_year.iter().map(|v| v.round()).collect::<Vec<_>>(),
                        "completed": {"low": e.completed_low.round(), "central": e.completed_central.round(), "high": e.completed_high.round()},
                        "by_year": {
                            "permits": e.added.permits.iter().map(|v| v.round()).collect::<Vec<_>>(),
                            "starts": e.added.starts.iter().map(|v| v.round()).collect::<Vec<_>>(),
                            "completions": e.added.completions.iter().map(|v| v.round()).collect::<Vec<_>>(),
                        },
                        "exposure_factor": e.exposure_factor,
                        "top_counties": e.top_counties.iter().map(|(n, v)| json!({"county": n, "units": v.round()})).collect::<Vec<_>>(),
                        "top_sensitivity": e.sensitivity.first().map(|x| x.label.clone()),
                        "explanation": a.explain(&e, s),
                        "details": a.details(&e),
                    })
                })
                .collect();
            Some(json_reply(
                200,
                json!({
                    "state": {"abbr": s.abbr, "name": s.name, "population": s.population},
                    "permits": s.permits.iter().map(|(y, n)| json!({"year": y, "units": n})).collect::<Vec<_>>(),
                    "baseline": {"low": b.low, "central": b.central, "high": b.high},
                    "baseline_completed": flow.total_completions().round(),
                    "baseline_by_year": {
                        "years": (0..flow.permits.len()).map(|i| crate::forecast::LAST_YEAR + 1 + i as u32).collect::<Vec<_>>(),
                        "permits": flow.permits.iter().map(|v| v.round()).collect::<Vec<_>>(),
                        "starts": flow.starts.iter().map(|v| v.round()).collect::<Vec<_>>(),
                        "completions": flow.completions.iter().map(|v| v.round()).collect::<Vec<_>>(),
                    },
                    "recent_pace": pace.central,
                    "conditions": {"description": cond.describe(), "rate_shift_pp": cond.rate_shift_pp, "migration_factor": cond.migration_factor, "price_shift_pp": cond.price_shift_pp},
                    "backtest": {"median_abs_pct_error": bt.model.median_abs_pct_error, "recent_pace_median_abs_pct_error": bt.recent_pace.median_abs_pct_error, "within_20pct": bt.model.within_20pct},
                    "counties": s.counties().len(),
                    "outcome": a.meta.outcome,
                    "status": a.meta.status,
                    "studies": studies_in(&scenarios.iter().map(|v| v["details"]["assumptions"].to_string()).collect::<String>()),
                    "scenarios": scenarios,
                }),
            ))
        }
        ("GET", "/api/backtest") => {
            let b = crate::backtest::decade();
            let st = query_param(query, "state").and_then(state::find_in_scope);
            let series = st.and_then(|s| b.states.get(&s.fips));
            Some(json_reply(
                200,
                json!({
                    "description": b.description,
                    "origins": b.origins,
                    "series_from": b.series_from,
                    "tested_years": b.tested_years,
                    "forecasts_scored": b.forecasts_scored,
                    "by_horizon": b.by_horizon,
                    "covid_years": b.covid_years,
                    "by_horizon_excl_covid": b.by_horizon_excl_covid,
                    "by_type": b.by_type,
                    "five_year_totals": b.five_year_totals,
                    "national_by_year": b.national_by_year,
                    "national": b.national,
                    "state": st.map(|s| json!({"abbr": s.abbr, "name": s.name})),
                    "state_series": series,
                    "timing": timing_backtest(),
                }),
            ))
        }
        ("POST", "/api/ask") => None,
        _ => Some(json_reply(404, json!({"error": "not found"}))),
    }
}

/// Survey of Construction curves applied to actual permits vs. published
/// completions, by region and year (from `fetch_construction_timing.py`).
fn timing_backtest() -> Value {
    const CSV: &str = include_str!("../../data/derived/construction_curves_backtest.csv");
    let rows: Vec<Value> = CSV
        .lines()
        .skip(1)
        .filter_map(|l| {
            let r: Vec<&str> = l.split(',').collect();
            Some(json!({
                "region": r.first()?,
                "year": r.get(1)?.parse::<u32>().ok()?,
                "implied_thousands": r.get(2)?.parse::<f64>().ok()?,
                "published_thousands": r.get(3)?.parse::<f64>().ok()?,
            }))
        })
        .collect();
    Value::Array(rows)
}

/// Title, authors, year and link for every ontology study id that appears in
/// `text`, so the page can show a readable citation instead of the bare id.
fn studies_in(text: &str) -> Value {
    let mut out = serde_json::Map::new();
    for st in &Ontology::bundled().studies {
        if text.contains(st.id.as_str()) {
            out.insert(
                st.id.clone(),
                json!({"title": st.title, "authors": st.authors, "year": st.year, "url": st.url, "evidence_type": st.evidence_type, "finding": st.finding}),
            );
        }
    }
    Value::Object(out)
}

/// Which models answer `/api/ask`, and who pays for them.
pub struct PanelAccess {
    ontology: &'static Ontology,
    /// Used when a request brings neither its own key nor the password.
    default: Panel,
    /// The team's live panel, for requests with the right password.
    team: Option<Panel>,
    password: Option<String>,
    daily_limit: u32,
    /// (day number, questions answered with the team key that day).
    used: Mutex<(u64, u32)>,
}

impl PanelAccess {
    /// From the environment: `OPENROUTER_API_KEY` (and the other `HOUSING_*`
    /// model settings), `HOUSING_PANEL_PASSWORD`, `HOUSING_PANEL_DAILY_LIMIT`.
    pub fn from_env(ontology: &'static Ontology) -> anyhow::Result<Self> {
        let var = |k: &str| std::env::var(k).ok().filter(|v| !v.trim().is_empty());
        let live = Panel::from_env(ontology)?;
        let limit = var("HOUSING_PANEL_DAILY_LIMIT")
            .and_then(|v| v.trim().parse().ok())
            .unwrap_or(200);
        Ok(Self::new(
            ontology,
            live,
            var("HOUSING_PANEL_PASSWORD"),
            limit,
        ))
    }

    /// With a password and a live panel, the live panel needs the password and
    /// visitors without it get the offline models.
    pub fn new(
        ontology: &'static Ontology,
        live: Panel,
        password: Option<String>,
        daily_limit: u32,
    ) -> Self {
        let gated = password.is_some() && live.plan().backend.host().is_some();
        let (default, team) = if gated {
            (Panel::offline(ontology), Some(live))
        } else {
            (live, None)
        };
        Self {
            ontology,
            default,
            team,
            password: if gated { password } else { None },
            daily_limit,
            used: Mutex::new((0, 0)),
        }
    }

    pub fn offline(ontology: &'static Ontology) -> Self {
        Self::new(ontology, Panel::offline(ontology), None, 0)
    }

    pub fn describe(&self) -> String {
        match &self.team {
            Some(t) => format!(
                "{}; team models behind a password: {}",
                self.default.plan().describe(),
                t.plan().describe()
            ),
            None => self.default.plan().describe(),
        }
    }

    fn info(&self) -> Value {
        json!({
            "default": if self.default.plan().backend.host().is_some() { "live" } else { "offline" },
            "own_key": cfg!(feature = "llm"),
            "password": self.team.is_some(),
            "daily_limit": self.team.as_ref().map(|_| self.daily_limit),
        })
    }

    /// Constant-time comparison, so response timing doesn't reveal the password.
    fn password_ok(&self, given: &str) -> bool {
        let Some(want) = &self.password else {
            return false;
        };
        let (a, b) = (want.as_bytes(), given.as_bytes());
        let mut diff = a.len() ^ b.len();
        for i in 0..a.len().max(b.len()) {
            diff |= (a.get(i).copied().unwrap_or(0) ^ b.get(i).copied().unwrap_or(0)) as usize;
        }
        diff == 0
    }

    /// Count one team-key question against today's limit.
    fn take_quota(&self) -> bool {
        let day = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map_or(0, |d| d.as_secs() / 86_400);
        let mut used = self.used.lock().unwrap_or_else(|e| e.into_inner());
        if used.0 != day {
            *used = (day, 0);
        }
        if used.1 >= self.daily_limit {
            return false;
        }
        used.1 += 1;
        true
    }

    /// A panel on the visitor's own OpenRouter key, for one request.
    fn own_key(&self, key: &str) -> Result<Panel, String> {
        let ok = key.starts_with("sk-or-")
            && (20..=200).contains(&key.len())
            && key.bytes().all(|b| b.is_ascii_graphic());
        if !ok {
            return Err(
                "That doesn't look like an OpenRouter key (they start with sk-or-).".into(),
            );
        }
        let backend = Backend::OpenAiCompat {
            host: Host::OpenRouter,
            base_url: Host::OpenRouter
                .default_base_url()
                .unwrap_or("https://openrouter.ai/api/v1")
                .to_string(),
            api_key: Some(key.to_string()),
        };
        let plan = ModelPlan::resolve(
            Registry::bundled(),
            backend,
            None,
            None,
            None,
            &BTreeMap::new(),
            &Panel::domain_ids(self.ontology),
        )
        .map_err(|e| e.to_string())?;
        Panel::new(self.ontology, plan).map_err(|e| e.to_string())
    }
}

/// `POST /api/panel/check {password}`: does the password unlock the team
/// key? Lets the page confirm it before a question is asked. Uses no quota;
/// a wrong password waits a moment so guessing doesn't scale.
async fn check_password(access: &PanelAccess, body: &str) -> Reply {
    let pw = serde_json::from_str::<Value>(body)
        .ok()
        .and_then(|v| {
            v.get("password")
                .and_then(Value::as_str)
                .map(str::to_string)
        })
        .unwrap_or_default();
    if access.team.is_none() {
        return json_reply(
            400,
            json!({"ok": false, "error": "This server has no team key."}),
        );
    }
    if access.password_ok(pw.trim()) {
        json_reply(200, json!({"ok": true}))
    } else {
        tokio::time::sleep(std::time::Duration::from_millis(750)).await;
        json_reply(401, json!({"ok": false, "error": "Wrong password."}))
    }
}

async fn ask(access: &PanelAccess, body: &str) -> Reply {
    let Ok(req) = serde_json::from_str::<Value>(body) else {
        return json_reply(400, json!({"error": "body must be JSON {question, state}"}));
    };
    let question = req
        .get("question")
        .and_then(Value::as_str)
        .unwrap_or("")
        .trim();
    if question.is_empty() {
        return json_reply(400, json!({"error": "question is required"}));
    }
    let st = req.get("state").and_then(Value::as_str);
    let field = |k: &str| {
        req.get(k)
            .and_then(Value::as_str)
            .map(str::trim)
            .filter(|v| !v.is_empty())
    };
    let own;
    let (panel, mode) = if let Some(key) = field("api_key") {
        match access.own_key(key) {
            Ok(p) => {
                own = p;
                (&own, "own_key")
            }
            Err(e) => return json_reply(400, json!({"error": e})),
        }
    } else if let Some(pw) = field("password") {
        let Some(team) = access.team.as_ref() else {
            return json_reply(
                400,
                json!({"error": "This server has no team key; use your own OpenRouter key or the offline models."}),
            );
        };
        if !access.password_ok(pw) {
            return json_reply(401, json!({"error": "Wrong password."}));
        }
        if !access.take_quota() {
            return json_reply(
                429,
                json!({"error": "The team key's daily question limit is reached. Try again tomorrow, or use your own OpenRouter key."}),
            );
        }
        (team, "team")
    } else {
        let live = access.default.plan().backend.host().is_some();
        (&access.default, if live { "live" } else { "offline" })
    };
    match panel.ask_for_state(question, st).await {
        Ok(a) => json_reply(
            200,
            json!({
                "text": a.text,
                "consulted": a.consulted,
                "models": a.models,
                "audit": a.audit,
                "citation_issues": a.citation_issues,
                "experts": a.consulted.iter().map(|id| json!({
                    "id": id,
                    "label": Ontology::bundled().domain(id).map_or(id.as_str(), |d| d.label.as_str()),
                })).collect::<Vec<_>>(),
                "studies": studies_in(&a.text),
                "access": mode,
            }),
        ),
        Err(e) => json_reply(500, json!({"error": e.to_string()})),
    }
}

async fn handle(access: &PanelAccess, stream: tokio::net::TcpStream) -> anyhow::Result<()> {
    let (read, mut write) = stream.into_split();
    let mut reader = BufReader::new(read);
    let mut request_line = String::new();
    reader.read_line(&mut request_line).await?;
    let mut parts = request_line.split_whitespace();
    let (method, path) = (
        parts.next().unwrap_or("").to_string(),
        parts.next().unwrap_or("/").to_string(),
    );

    let mut content_length = 0usize;
    loop {
        let mut line = String::new();
        if reader.read_line(&mut line).await? == 0 || line == "\r\n" || line == "\n" {
            break;
        }
        if let Some((k, v)) = line.split_once(':') {
            if k.trim().eq_ignore_ascii_case("content-length") {
                content_length = v.trim().parse().unwrap_or(0);
            }
        }
    }
    let reply = if content_length > MAX_BODY {
        json_reply(413, json!({"error": "request too large"}))
    } else if method == "GET" && path == "/api/panel" {
        json_reply(200, access.info())
    } else if method == "POST" && path == "/api/panel/check" {
        let mut body = vec![0u8; content_length];
        reader.read_exact(&mut body).await?;
        check_password(access, &String::from_utf8_lossy(&body)).await
    } else if let Some(r) = route_static(&method, &path) {
        r
    } else {
        let mut body = vec![0u8; content_length];
        reader.read_exact(&mut body).await?;
        ask(access, &String::from_utf8_lossy(&body)).await
    };
    let head = format!(
        "HTTP/1.1 {} {}\r\ncontent-type: {}\r\ncontent-length: {}\r\ncache-control: no-store\r\nx-content-type-options: nosniff\r\nconnection: close\r\n\r\n",
        reply.status,
        match reply.status {
            200 => "OK",
            400 => "Bad Request",
            401 => "Unauthorized",
            404 => "Not Found",
            413 => "Payload Too Large",
            429 => "Too Many Requests",
            _ => "Internal Server Error",
        },
        reply.content_type,
        reply.body.len()
    );
    write.write_all(head.as_bytes()).await?;
    write.write_all(reply.body.as_bytes()).await?;
    write.flush().await?;
    Ok(())
}

/// Serve until the process is stopped. Listens on `host` (127.0.0.1 locally;
/// 0.0.0.0 inside a container, where the platform's load balancer is the only
/// way in).
pub async fn serve(access: &'static PanelAccess, host: &str, port: u16) -> anyhow::Result<()> {
    let listener = TcpListener::bind((host, port)).await?;
    eprintln!(
        "housing-web: listening on {host}:{port}, open http://127.0.0.1:{port}  ({})",
        access.describe()
    );
    loop {
        let (stream, _) = listener.accept().await?;
        tokio::spawn(async move {
            if let Err(e) = handle(access, stream).await {
                eprintln!("housing-web: {e}");
            }
        });
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn index_and_states_are_served() {
        let r = route_static("GET", "/").unwrap();
        assert_eq!(r.status, 200);
        assert!(r.body.contains("<title>"));
        let r = route_static("GET", "/api/states").unwrap();
        let v: Value = serde_json::from_str(&r.body).unwrap();
        assert_eq!(v.as_array().unwrap().len(), 4);
    }

    #[test]
    fn compare_returns_baseline_and_four_scenarios() {
        let r = route_static("GET", "/api/compare?state=MA").unwrap();
        assert_eq!(r.status, 200);
        let v: Value = serde_json::from_str(&r.body).unwrap();
        assert_eq!(v["scenarios"].as_array().unwrap().len(), 4);
        assert_eq!(
            v["baseline"]["central"],
            state::find("MA").unwrap().baseline().central
        );
        assert!(v["scenarios"][0]["explanation"]
            .as_str()
            .unwrap()
            .starts_with("MODEL ESTIMATE"));
        assert_eq!(v["counties"], 14);
        for sc in v["scenarios"].as_array().unwrap() {
            let done = sc["completed"]["central"].as_f64().unwrap();
            assert!(done > 0.0 && done <= sc["central"].as_f64().unwrap());
        }
        assert!(v["scenarios"][0]["top_counties"].as_array().unwrap().len() == 5);
        // Structured details for the page, and every cited study resolves.
        for sc in v["scenarios"].as_array().unwrap() {
            let d = &sc["details"];
            assert!(!d["reform"].as_str().unwrap().is_empty());
            assert!(!d["sensitivity"].as_array().unwrap().is_empty());
            for a in d["assumptions"].as_array().unwrap() {
                for id in a["sources"].as_array().unwrap() {
                    assert!(
                        v["studies"][id.as_str().unwrap()]["title"].is_string(),
                        "{id}"
                    );
                }
            }
        }
    }

    #[test]
    fn backtest_route_returns_state_and_national_series() {
        let r = route_static("GET", "/api/backtest?state=MA").unwrap();
        assert_eq!(r.status, 200);
        let v: Value = serde_json::from_str(&r.body).unwrap();
        assert_eq!(v["state"]["abbr"], "MA");
        assert_eq!(v["state_series"]["actual"].as_array().unwrap().len(), 16);
        assert_eq!(v["national_by_year"].as_array().unwrap().len(), 10);
        assert_eq!(v["timing"].as_array().unwrap().len(), 28);
        // Without a state, the national numbers still come back.
        let r = route_static("GET", "/api/backtest").unwrap();
        let v: Value = serde_json::from_str(&r.body).unwrap();
        assert!(v["state_series"].is_null());
        assert_eq!(v["by_horizon"].as_array().unwrap().len(), 5);
    }

    #[test]
    fn bad_requests_are_rejected() {
        assert_eq!(
            route_static("GET", "/api/compare?state=Narnia")
                .unwrap()
                .status,
            400
        );
        assert_eq!(route_static("GET", "/nope").unwrap().status, 404);
        assert!(
            route_static("POST", "/api/ask").is_none(),
            "ask is handled by the panel"
        );
    }

    #[tokio::test]
    async fn ask_runs_the_panel() {
        let access = PanelAccess::offline(crate::ontology::Ontology::bundled());
        let r = ask(
            &access,
            r#"{"question":"How many ADUs could a state law add?","state":"NH"}"#,
        )
        .await;
        assert_eq!(r.status, 200);
        let v: Value = serde_json::from_str(&r.body).unwrap();
        assert_eq!(v["consulted"][0], "adu");
        assert_eq!(v["access"], "offline");
        assert!(!v["audit"].as_array().unwrap().is_empty());
        assert_eq!(ask(&access, "{}").await.status, 400);
    }

    #[tokio::test]
    async fn keys_and_passwords_are_checked() {
        let o = crate::ontology::Ontology::bundled();
        let access = PanelAccess::offline(o);
        let q = |extra: &str| format!(r#"{{"question":"What do ADUs add?","state":"VT"{extra}}}"#);
        // Not an OpenRouter key: rejected before any network call.
        let r = ask(&access, &q(r#","api_key":"hunter2""#)).await;
        assert_eq!(r.status, 400);
        assert!(r.body.contains("sk-or-"));
        // No team key on this server: a password is refused.
        assert_eq!(ask(&access, &q(r#","password":"x""#)).await.status, 400);
        assert_eq!(access.info()["password"], false);
        assert_eq!(access.info()["default"], "offline");
    }

    #[tokio::test]
    async fn password_check_endpoint() {
        let o = crate::ontology::Ontology::bundled();
        // No team key: refused.
        let none = PanelAccess::offline(o);
        assert_eq!(
            check_password(&none, r#"{"password":"x"}"#).await.status,
            400
        );
        // With a team panel and password: right one 200, wrong one 401.
        let mut gated = PanelAccess::new(o, Panel::offline(o), None, 5);
        gated.team = Some(Panel::offline(o));
        gated.password = Some("open sesame".into());
        assert_eq!(
            check_password(&gated, r#"{"password":"open sesame"}"#)
                .await
                .status,
            200
        );
        assert_eq!(
            check_password(&gated, r#"{"password":"nope"}"#)
                .await
                .status,
            401
        );
        assert_eq!(check_password(&gated, "not json").await.status, 401);
        // Checking uses no quota.
        assert!(gated.take_quota());
    }

    #[test]
    fn password_compare_and_daily_limit() {
        let o = crate::ontology::Ontology::bundled();
        let mut access = PanelAccess::new(o, Panel::offline(o), None, 2);
        access.password = Some("open sesame".into());
        assert!(access.password_ok("open sesame"));
        assert!(!access.password_ok("open sesam"));
        assert!(!access.password_ok("open sesame!"));
        assert!(!access.password_ok(""));
        assert!(access.take_quota() && access.take_quota());
        assert!(!access.take_quota(), "third question over a limit of 2");
    }
}
