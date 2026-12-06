// if-crawl Crawlee engine. Upstream Crawlee is Apache-2.0 (Apify); see NOTICE.
import dns from 'node:dns/promises';
import express from 'express';
import { PlaywrightCrawler } from '@crawlee/playwright';

const app = express();
app.use(express.json({ limit: '1mb' }));

const BLOCKED = [
  /^(localhost|127\.|10\.|192\.168\.|169\.254\.|0\.|::1$)/i,
  /^172\.(1[6-9]|2\d|3[01])\./,
  /^100\.(6[4-9]|[7-9]\d|1\d\d)\./,
];

function isBlockedIp(ip) {
  return BLOCKED.some((pattern) => pattern.test(ip)) || ip.startsWith('fc') || ip.startsWith('fe8');
}

async function publicUrl(input) {
  let url;
  try {
    url = new URL(input);
  } catch {
    return null;
  }
  if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password) return null;
  if (![80, 443].includes(Number(url.port || (url.protocol === 'https:' ? 443 : 80)))) return null;
  const host = url.hostname.toLowerCase().replace(/\.$/, '');
  if (BLOCKED.some((pattern) => pattern.test(host))) return null;
  try {
    const answers = await dns.lookup(host, { all: true, verbatim: true });
    if (!answers.length || answers.some((answer) => isBlockedIp(answer.address))) return null;
  } catch {
    return null;
  }
  return url.toString();
}

let active = 0;
const MAX_ACTIVE = Number(process.env.IFCRAWL_CRAWLEE_MAX_ACTIVE || 2);

app.get('/health', (_req, res) => res.json({ status: 'ok', engine: 'crawlee', active }));

app.post('/scrape', async (req, res) => {
  const url = await publicUrl(req.body?.url || '');
  if (!url) return res.status(400).json({ error: 'invalid, private or nonstandard-port URL' });
  if (active >= MAX_ACTIVE) return res.status(429).json({ error: 'engine busy' });

  active += 1;
  let result = null;
  let failure = null;
  try {
    const crawler = new PlaywrightCrawler({
      maxRequestsPerCrawl: 1,
      maxConcurrency: 1,
      headless: true,
      requestHandler: async ({ page, request }) => {
        const final = await publicUrl(page.url());
        if (!final) throw new Error('redirect to a blocked target');
        const markdown = await page.locator('body').innerText();
        const links = await page.$$eval('a[href]', (anchors) =>
          anchors.map((anchor) => anchor.href).filter((href) => /^https?:\/\//.test(href)).slice(0, 200));
        result = {
          markdown,
          links,
          metadata: {
            title: await page.title(),
            sourceURL: final,
            statusCode: 200,
            engine: 'crawlee',
            loadedUrl: request.loadedUrl || final,
          },
        };
      },
      failedRequestHandler: async (_context, error) => {
        failure = error?.message || String(error);
      },
    });
    await crawler.run([url]);
  } catch (error) {
    failure = error?.message || String(error);
  } finally {
    active -= 1;
  }

  if (!result) return res.status(502).json({ error: 'crawlee failed', detail: String(failure || 'no result').slice(0, 200) });
  return res.json({ data: result });
});

app.listen(8080, '0.0.0.0', () => console.log('if-crawl crawlee engine on 8080'));
