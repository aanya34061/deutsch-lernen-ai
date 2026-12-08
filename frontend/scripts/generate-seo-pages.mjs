import { createElement } from 'react';
import { renderToString } from 'react-dom/server';
import { createServer, loadEnv } from 'vite';
import { createServer as createHttpServer } from 'node:http';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const scriptDir = path.dirname(fileURLToPath(import.meta.url));
const frontendDir = path.resolve(scriptDir, '..');
const distDir = path.join(frontendDir, 'dist');
const mode = 'production';
const viteEnv = loadEnv(mode, frontendDir, 'VITE_');
const siteUrl = (process.env.VITE_SITE_URL || viteEnv.VITE_SITE_URL || 'https://deutsch-lernen-ai.vercel.app').replace(/\/$/, '');
const escapeHtml = (value) => value.replaceAll('&', '&amp;').replaceAll('"', '&quot;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');
const privatePaths = [
  '/login', '/register', '/auth/', '/dashboard', '/admin', '/admin/', '/library', '/lessons',
  '/vocabulary', '/levels', '/practice/', '/lesen', '/hoeren', '/schreiben', '/sprechen',
  '/notes', '/question-bank', '/tutor', '/progress', '/settings', '/checkout', '/subscription',
  '/payment/', '/goethe-exam/test/', '/goethe-exam/result/',
];
const hmrServer = createHttpServer();

const server = await createServer({
  configFile: path.join(frontendDir, 'vite.config.js'),
  mode,
  server: { middlewareMode: { server: hmrServer }, hmr: { server: hmrServer } },
  appType: 'custom',
  optimizeDeps: { noDiscovery: true, include: [] },
});

try {
  const [{ ThemeProvider }, { SEO_PAGES, SeoLandingPage }] = await Promise.all([
    server.ssrLoadModule('/src/context/ThemeContext.jsx'),
    server.ssrLoadModule('/src/pages/SeoLandingPages.jsx'),
  ]);
  const baseHtml = await readFile(path.join(distDir, 'index.html'), 'utf8');
  const sitemapEntries = [];
  const seenPaths = new Set();

  for (const page of SEO_PAGES) {
    if (seenPaths.has(page.path)) throw new Error(`Duplicate SEO route in sitemap: ${page.path}`);
    seenPaths.add(page.path);
    const body = renderToString(
    createElement(ThemeProvider, null, createElement(SeoLandingPage, { page })),
    );
    const canonical = `${siteUrl}${page.path}`;
    const headMetadata = [
      `<link rel="canonical" href="${escapeHtml(canonical)}" />`,
      '<meta property="og:type" content="website" />',
      '<meta property="og:site_name" content="DeutschLernen AI" />',
      `<meta property="og:title" content="${escapeHtml(page.title)}" />`,
      `<meta property="og:description" content="${escapeHtml(page.description)}" />`,
      `<meta property="og:url" content="${escapeHtml(canonical)}" />`,
      '<meta name="twitter:card" content="summary" />',
      `<meta name="twitter:title" content="${escapeHtml(page.title)}" />`,
      `<meta name="twitter:description" content="${escapeHtml(page.description)}" />`,
    ].join('\n    ');
    let html = baseHtml
      .replace(/<title>[^<]*<\/title>/, `<title>${escapeHtml(page.title)}</title>`)
      .replace(/<meta name="description" content="[^"]*"\s*\/>/, `<meta name="description" content="${escapeHtml(page.description)}" />`)
      .replace(/<meta name="robots" content="[^"]*"\s*\/>/, '<meta name="robots" content="index,follow,max-image-preview:large" />')
      .replace('</head>', `    ${headMetadata}\n    </head>`)
      .replace('<div id="root"></div>', `<div id="root" data-prerendered="true">${body}</div>`);

    const exactMetadata = [
      (html.match(/<title>/g) || []).length === 1,
      (html.match(/<meta name="description"/g) || []).length === 1,
      (html.match(/<link rel="canonical"/g) || []).length === 1,
      (html.match(/<h1\b/g) || []).length === 1,
      html.includes(escapeHtml(page.h1)),
      html.includes(`href="${escapeHtml(canonical)}"`),
    ].every(Boolean);
    if (!exactMetadata) throw new Error(`SEO prerender validation failed for ${page.path}`);

    const pageDir = page.path === '/' ? distDir : path.join(distDir, page.slug);
    await mkdir(pageDir, { recursive: true });
    await writeFile(path.join(pageDir, 'index.html'), html);
    sitemapEntries.push(`  <url><loc>${escapeHtml(canonical)}</loc></url>`);
  }

  const sitemap = `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${sitemapEntries.join('\n')}\n</urlset>\n`;
  await writeFile(path.join(distDir, 'sitemap.xml'), sitemap);
  await writeFile(path.join(distDir, 'robots.txt'), [
    'User-agent: *',
    'Allow: /',
    ...privatePaths.map((route) => `Disallow: ${route}`),
    `Sitemap: ${siteUrl}/sitemap.xml`,
    '',
  ].join('\n'));
  console.log(`Generated ${SEO_PAGES.length} pre-rendered SEO pages, sitemap.xml, and robots.txt for ${siteUrl}`);
} finally {
  await server.close();
}
