import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import fa from './fa.mjs';
import {releaseContent} from './release-content.mjs';
import {previewContent} from './preview-content.mjs';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const src=path.join(root,'src'),dist=path.join(root,'dist');
const config=JSON.parse(await fs.readFile(path.join(root,'site.config.json'),'utf8'));
const httpsUrl=value=>{const url=new URL(value);if(url.protocol!=='https:')throw new Error('Public links must use HTTPS');return url.href;};
if(config.siteUrl)config.siteUrl=httpsUrl(config.siteUrl).replace(/\/$/,'');
if(config.repository&&!/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(config.repository))throw new Error('Repository must be owner/repository');
if(config.release.notesUrl)httpsUrl(config.release.notesUrl);
if(config.release.checksumsUrl)httpsUrl(config.release.checksumsUrl);
if(config.release.downloads.length && (!config.release.version || !Number.isFinite(Date.parse(config.release.publishedAt))))throw new Error("Published release needs a version and date");
for(const item of config.release.downloads){if(!['windows','linux','android'].includes(item.platform))throw new Error('Unknown platform');httpsUrl(item.url);}
await fs.mkdir(dist,{recursive:true});await fs.cp(src,dist,{recursive:true});
let en=await fs.readFile(path.join(src,'index.html'),'utf8');
const escape=s=>s.replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function metadata(lang){
 if(!config.siteUrl)return '';
 const origin=escape(config.siteUrl),url=origin+(lang==='fa'?'/fa/':'/');
 const isFa=lang==='fa';
 const title=isFa?'راتاتوسک — دانلودها، به انتخاب تو':'Ratatoskr — Downloads, on your terms';
 const description=isFa
  ?'مدیر دانلود ویندوز و لینوکس با همراه اندرویدی؛ ادامهٔ دانلود، مدیریت صف، زمان‌بندی و چهار تم متفاوت. تاریخچه و تنظیمات روی دستگاه شما می‌ماند.'
  :'A local-first download manager for Windows and Linux, with an Android companion. Resume transfers, organize queues, schedule downloads and explore four distinct themes.';
 const image=`${origin}/assets/social-preview.jpg`;
 const imageAlt=isFa?'پیش‌نمایش راتاتوسک در دسکتاپ و اندروید':'Ratatoskr desktop and Android companion preview';
 const ldJson=JSON.stringify({
  '@context':'https://schema.org',
  '@type':'SoftwareApplication',
  name:isFa?'راتاتوسک (Ratatoskr)':'Ratatoskr',
  operatingSystem:'Windows, Linux, Android, iOS (PWA)',
  applicationCategory:'UtilitiesApplication',
  softwareVersion:config.release.version||'1.3.7',
  inLanguage:isFa?'fa':'en',
  url:config.siteUrl+(isFa?'/fa/':'/'),
  image:`${config.siteUrl}/assets/social-preview.jpg`,
  description,
  isAccessibleForFree:true,
  offers:{'@type':'Offer',price:'0',priceCurrency:'USD'},
  downloadUrl:config.release.notesUrl||`https://github.com/${config.repository}/releases`,
 }).replace(/</g,'\\u003c');
 return [
  `<link rel="canonical" href="${url}">`,
  `<link rel="alternate" hreflang="en" href="${origin}/">`,
  `<link rel="alternate" hreflang="fa" href="${origin}/fa/">`,
  `<link rel="alternate" hreflang="x-default" href="${origin}/">`,
  `<meta property="og:site_name" content="Ratatoskr">`,
  `<meta property="og:url" content="${url}">`,
  `<meta property="og:image" content="${image}">`,
  `<meta property="og:image:width" content="1200">`,
  `<meta property="og:image:height" content="630">`,
  `<meta property="og:image:alt" content="${escape(imageAlt)}">`,
  `<meta property="og:locale" content="${isFa?'fa_IR':'en_US'}">`,
  `<meta property="og:locale:alternate" content="${isFa?'en_US':'fa_IR'}">`,
  `<meta name="twitter:card" content="summary_large_image">`,
  `<meta name="twitter:title" content="${escape(title)}">`,
  `<meta name="twitter:description" content="${escape(description)}">`,
  `<meta name="twitter:image" content="${image}">`,
  `<meta name="twitter:image:alt" content="${escape(imageAlt)}">`,
  `<script type="application/ld+json">${ldJson}</script>`,
 ].join('');
}
let persian=en.replace('<html lang="en">','<html lang="fa" dir="rtl">').replace('<a class="language-switch" href="/fa/" lang="fa" hreflang="fa">فارسی</a>','<a class="language-switch" href="/" lang="en" hreflang="en">English</a>');
for(const [original,translation] of Object.entries(fa).sort((a,b)=>b[0].length-a[0].length))persian=persian.replaceAll(original,translation);
// Screens of the desktop app are captured in each language.
persian=persian.replace(/(\/assets\/(?:hero-1\.3\.7|screen-[a-z-]+|sample-[a-z]+))-en\.webp/g,'$1-fa.webp');
await fs.writeFile(path.join(dist,'index.html'),previewContent(releaseContent(en,config,'en',escape),config,'en',escape).replace('<!-- SITE_META -->',metadata('en')));
await fs.mkdir(path.join(dist,'fa'),{recursive:true});await fs.writeFile(path.join(dist,'fa','index.html'),previewContent(releaseContent(persian,config,'fa',escape),config,'fa',escape).replace('<!-- SITE_META -->',metadata('fa')));
await fs.writeFile(path.join(dist,'site-config.json'),JSON.stringify(config,null,2));
await fs.writeFile(path.join(dist,'robots.txt'),'User-agent: *\nAllow: /\n'+(config.siteUrl?'Sitemap: '+config.siteUrl+'/sitemap.xml\n':''));
if(config.siteUrl){
 const o=escape(config.siteUrl);
 const lastmod=config.release.publishedAt?config.release.publishedAt.slice(0,10):new Date().toISOString().slice(0,10);
 const hrefs=`<xhtml:link rel="alternate" hreflang="en" href="${o}/"/><xhtml:link rel="alternate" hreflang="fa" href="${o}/fa/"/><xhtml:link rel="alternate" hreflang="x-default" href="${o}/"/>`;
 await fs.writeFile(path.join(dist,'sitemap.xml'),`<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml"><url><loc>${o}/</loc><lastmod>${lastmod}</lastmod>${hrefs}</url><url><loc>${o}/fa/</loc><lastmod>${lastmod}</lastmod>${hrefs}</url><url><loc>${o}/app.html</loc><lastmod>${lastmod}</lastmod></url><url><loc>${o}/account.html</loc><lastmod>${lastmod}</lastmod></url></urlset>`);
}
await fs.writeFile(path.join(dist,'404.html'),'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,follow"><title>Page not found — Ratatoskr</title><link rel="icon" href="/assets/favicon.png" type="image/png"><link rel="stylesheet" href="/styles.css"></head><body><main class="wrap section"><h1>That path leads elsewhere.</h1><p>The page you’re looking for isn’t here.</p><a class="button button-gold" href="/">Return to Ratatoskr</a><p lang="fa" dir="rtl">این صفحه پیدا نشد. <a href="/fa/">بازگشت به صفحهٔ فارسی</a></p></main></body></html>');
console.log('Built English + Persian static pages for '+(config.siteUrl||'a preview domain'));
const releaseAssets={};
for(const [name,type] of [['app.js','text/javascript; charset=utf-8'],['header.css','text/css; charset=utf-8'],['redesign.css','text/css; charset=utf-8'],['assets/hero-1.3.7-en.webp','image/webp'],['assets/hero-1.3.7-fa.webp','image/webp'],['assets/android-home-1.3.0.webp','image/webp'],['assets/android-settings-1.3.0.webp','image/webp']]){
 releaseAssets['/'+name]={type,base64:(await fs.readFile(path.join(dist,name))).toString('base64')};
}
await fs.writeFile(path.join(dist,'release-assets.json'),JSON.stringify(releaseAssets));
