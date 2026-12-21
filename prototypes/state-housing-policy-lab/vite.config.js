// Dev server: forward /api to the model (housing-web, scripts/start.sh) on port 8787.
// Production: `pnpm build`, then scripts/build_web_ui.py inlines dist/ into
// agents/web/index.html, which housing-web serves.
export default {
  server: {
    host: '127.0.0.1',
    proxy: { '/api': { target: `http://127.0.0.1:${process.env.HOUSING_WEB_PORT || 8787}`, changeOrigin: true } },
  },
};
