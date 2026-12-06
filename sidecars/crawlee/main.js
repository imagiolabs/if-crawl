// Crawlee sidecar. Upstream Crawlee is Apache-2.0 (Apify); see NOTICE.
import express from 'express';
import { PlaywrightCrawler } from 'crawlee';

const app = express();
app.use(express.json());

function isPublicHttpUrl(input) {
  try {
    const u = new URL(input);
    if (!['http:', 'https:'].includes(u.protocol)) return null;
    if (/^(localhost|127\.|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|169\.254\.|0\.|::1$)/i.test(u.hostname)) return null;
    return u.toString();
  } catch { return null; }
}

app.get('/health', (_req, res) => res.json({ status: 'ok', engine: 'crawlee' }));

app.post('/scrape', async (req, res) => {
  const url = isPublicHttpUrl(req.body?.url || '');
  if (!url) return res.status(400).json({ error: 'invalid or private URL' });
  let result = null;
  let error = null;
  const crawler = new PlaywrightCrawler({
    maxRequestsPerCrawl: 1,
    maxConcurrency: 1,
    headless: true,
    requestHandler: async ({ page, request }) => {
      const markdown = await page.locator('body').innerText();
      const links = await page.$$eval('a[href]', (as) => as.map((a) => a.href).slice(0, 100));
      result = {
        markdown,
        links,
        metadata: { title: await page.title(), sourceURL: request.loadedUrl || url, statusCode: 200, engine: 'crawlee' },
      };
    },
    failedRequestHandler: async ({ request }, e) => { error = e?.message || String(e); },
  });
  try {
    await crawler.run([url]);
  } catch (e) {
    return res.status(502).json({ error: 'crawlee failed', detail: String(e?.message || e).slice(0, 160) });
  }
  if (!result) return res.status(502).json({ error: 'no result', detail: error });
  return res.json({ data: result });
});

app.listen(8080, '0.0.0.0', () => console.log('imagio-crawlee sidecar on 8080'));
