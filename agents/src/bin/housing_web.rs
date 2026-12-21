//! Local web UI for the scenario model and the expert panel.
//!
//!     cargo run --manifest-path agents/Cargo.toml --bin housing-web            # offline models
//!     cargo run --features llm --manifest-path agents/Cargo.toml --bin housing-web   # with HOUSING_LLM_* set
//!
//! Then open http://127.0.0.1:8787 (set `HOUSING_WEB_PORT` to change it).
//! Binds to localhost only unless `HOUSING_WEB_HOST` says otherwise (the
//! container image sets 0.0.0.0; see Dockerfile).

use housing_agents::{ontology::Ontology, web};

#[tokio::main]
async fn main() -> anyhow::Result<()> {
    let port = std::env::var("HOUSING_WEB_PORT")
        .ok()
        .and_then(|p| p.parse().ok())
        .unwrap_or(8787);
    let host = std::env::var("HOUSING_WEB_HOST").unwrap_or_else(|_| "127.0.0.1".into());
    // Model access: own key per request, the team key behind HOUSING_PANEL_PASSWORD,
    // or the default panel (see web::PanelAccess).
    let access: &'static web::PanelAccess =
        Box::leak(Box::new(web::PanelAccess::from_env(Ontology::bundled())?));
    web::serve(access, &host, port).await
}
