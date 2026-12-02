// Loanrisk keep-awake: Render's free plan puts the server to sleep after 15 quiet minutes,
// and the next visitor then waits about a minute. This Cloudflare Worker visits /health/
// every 10 minutes (Bangladesh 06:00 to 02:00; see wrangler.toml) so that never happens by day.
// /health/ does not touch the database, so the Neon database can still rest.
const URL = 'https://loan-risk-backend-dvwz.onrender.com/health/';

export default {
  async scheduled(event, env, ctx) {
    ctx.waitUntil(fetch(URL, { headers: { 'user-agent': 'loanrisk-keepawake' }, cf: { cacheTtl: 0 } })
      .then(r => console.log('health', r.status))
      .catch(e => console.log('health failed', String(e))));
  },
};
