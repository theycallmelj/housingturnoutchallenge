# State Housing Policy Lab: the web app (housing-web) as one container.
#
# The binary has the model, its data tables and the web page built in
# (include_str!), so the runtime image holds nothing else. The expert panel
# uses live models only when OPENROUTER_API_KEY is set; otherwise it runs the
# offline models. Build: docker build -t housing-web .   Run: docker run -p 8787:8787 housing-web
#
# The web page (agents/web/index.html) is committed, generated from the React
# source by scripts/build_web_ui.py, so this build needs no Node.js.

FROM rust:1-bookworm AS build
WORKDIR /src
COPY agents agents
COPY data/derived data/derived
COPY ontology ontology
RUN cargo build --release --locked --features llm --manifest-path agents/Cargo.toml --bin housing-web

FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --no-create-home app
COPY --from=build /src/agents/target/release/housing-web /usr/local/bin/housing-web
COPY scripts/container_start.sh /usr/local/bin/container_start.sh
USER app
# Listen on all interfaces inside the container; the load balancer is the only way in.
ENV HOUSING_WEB_HOST=0.0.0.0 \
    HOUSING_WEB_PORT=8787
EXPOSE 8787
ENTRYPOINT ["/usr/local/bin/container_start.sh"]
