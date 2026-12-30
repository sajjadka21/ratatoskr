import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import fa from './fa.mjs';
import {releaseContent} from './release-content.mjs';
import {previewContent} from './preview-content.mjs';
import {GUIDES,renderGuidePage} from './guides.mjs';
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
 const title=isFa
  ?'راتاتوسک — دانلود منیجر رایگان ویندوز، لینوکس و اندروید'
  :'Ratatoskr — Free Download Manager for Windows, Linux & Android';
 const description=isFa
  ?'دانلود منیجر رایگان و فارسی راتاتوسک برای ویندوز، لینوکس و اندروید، همراه با وب‌اپ آیفون (PWA) و ربات تلگرام. ادامه دانلود، مدیریت صف، زمان‌بندی، افزونه مرورگر و آمار ترافیک داخلی و بین‌المللی.'
  :'Free, local-first download manager for Windows, Linux, and Android, with an iPhone PWA and Telegram bot. Resume interrupted downloads, manage queues, schedule transfers, and track traffic.';
 const image=`${origin}/assets/social-preview.jpg`;
 const imageAlt=isFa?'پیش‌نمایش دانلود منیجر راتاتوسک در دسکتاپ و اندروید':'Ratatoskr free download manager preview on desktop and Android';
 const featureList=isFa
  ?['ادامه دانلود متوقف‌شده و چندبخشی','مدیریت صف و زمان‌بندی دانلود','افزونه مرورگر برای Chrome، Edge، Brave و Firefox','آمار ترافیک داخلی و بین‌المللی','پشتیبانی کامل فارسی، RTL و تاریخ شمسی','همراه اندروید، وب‌اپ آیفون (PWA) و ربات تلگرام','همگام‌سازی اختیاری فقط برای فراداده امن']
  :['Resumable and segmented downloads','Named queues and download scheduling','Browser extension for Chrome, Edge, Brave and Firefox','Domestic and international traffic estimates','Full Persian RTL and English interface','Android app, iPhone PWA and Telegram bot','Optional metadata-only multi-device sync'];
 const faqEntries=isFa
  ?[
   ['آیا راتاتوسک یک دانلود منیجر رایگان است؟','بله. نسخه دسکتاپ (ویندوز و لینوکس) برای استفاده شخصی و غیرتجاری تحت مجوز PolyForm Noncommercial رایگان است و نسخه اندروید با مجوز GPL-3.0 منتشر می‌شود.'],
   ['چطور راتاتوسک را روی آیفون (iOS) نصب کنم؟','آدرس https://ratatoskr.hivenest.ir/app.html را در Safari آیفون باز کن، روی Share بزن و گزینه Add to Home Screen را انتخاب کن. این نسخه به‌صورت وب‌اپ قابل‌نصب (PWA) اجرا می‌شود.'],
   ['آیا برای استفاده از دانلود منیجر نیاز به حساب کاربری هست؟','خیر. حساب کاربری کاملاً اختیاری است و فقط برای همگام‌سازی فراداده‌های امن (لینک، صف، دسته، قانون و ظاهر) بین دستگاه‌ها کاربرد دارد.'],
   ['کدام فایل لینوکس را بگیرم؟','در دبیان، اوبونتو یا مینت فایل .deb، در فدورا یا اوپن‌سوزه فایل .rpm، برای اجرای مستقل AppImage و برای نصب بدون مدیر بسته فایل .tar.gz را انتخاب کن.'],
  ]
  :[
   ['Is Ratatoskr a free download manager?','Yes. Desktop (Windows and Linux) is free for personal and noncommercial use under PolyForm Noncommercial 1.0.0, and Android is open source under GPL-3.0.'],
   ['How do I install Ratatoskr on iPhone (iOS)?','Open https://ratatoskr.hivenest.ir/app.html in Safari on your iPhone, tap Share, and choose Add to Home Screen. It runs as an installable web app (PWA).'],
   ['Do I need an account?','No. Sign-in is strictly optional and only syncs safe metadata (links, queues, categories, rules, and appearance) across devices.'],
   ['Which Linux file should I choose?','Use .deb on Debian/Ubuntu/Mint, .rpm on Fedora/openSUSE, AppImage for a single portable file, or the .tar.gz archive with ./install.sh.'],
  ];
 const ldJson=JSON.stringify({
  '@context':'https://schema.org',
  '@graph':[
   {
    '@type':'WebSite',
    name:isFa?'راتاتوسک':'Ratatoskr',
    alternateName:isFa?['Ratatoskr','دانلود منیجر راتاتوسک']:['راتاتوسک','Ratatoskr Download Manager'],
    url:config.siteUrl+(isFa?'/fa/':'/'),
    inLanguage:isFa?'fa-IR':'en-US',
   },
   {
    '@type':'SoftwareApplication',
    name:isFa?'راتاتوسک (Ratatoskr)':'Ratatoskr',
    alternateName:isFa?'دانلود منیجر راتاتوسک':'Ratatoskr Download Manager',
    operatingSystem:'Windows 10/11, Linux, Android 8+, iOS (PWA)',
    applicationCategory:'UtilitiesApplication',
    applicationSubCategory:'Download Manager',
    softwareVersion:config.release.version||'1.4.0',
    inLanguage:isFa?'fa-IR':'en-US',
    url:config.siteUrl+(isFa?'/fa/':'/'),
    image:`${config.siteUrl}/assets/social-preview.jpg`,
    description,
    featureList,
    isAccessibleForFree:true,
    offers:{'@type':'Offer',price:'0',priceCurrency:'USD'},
    downloadUrl:config.release.notesUrl||`https://github.com/${config.repository}/releases`,
    sameAs:[`https://github.com/${config.repository}`,'https://t.me/ratatoskrdlbot'],
   },
   {
    '@type':'FAQPage',
    inLanguage:isFa?'fa-IR':'en-US',
    mainEntity:faqEntries.map(([q,a])=>({
     '@type':'Question',
     name:q,
     acceptedAnswer:{'@type':'Answer',text:a},
    })),
   },
  ],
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
for(const guide of GUIDES){
 const ver=config.release.version||'1.4.0';
 await fs.writeFile(path.join(dist,`${guide.slug}.html`),renderGuidePage({guide,lang:'en',siteUrl:config.siteUrl,version:ver,escape}));
 await fs.writeFile(path.join(dist,'fa',`${guide.slug}.html`),renderGuidePage({guide,lang:'fa',siteUrl:config.siteUrl,version:ver,escape}));
}
await fs.writeFile(path.join(dist,'site-config.json'),JSON.stringify(config,null,2));
await fs.writeFile(path.join(dist,'robots.txt'),'User-agent: *\nAllow: /\n'+(config.siteUrl?'Sitemap: '+config.siteUrl+'/sitemap.xml\n':''));
if(config.siteUrl){
 const o=escape(config.siteUrl);
 const lastmod=config.release.publishedAt?config.release.publishedAt.slice(0,10):new Date().toISOString().slice(0,10);
 const hrefs=`<xhtml:link rel="alternate" hreflang="en" href="${o}/"/><xhtml:link rel="alternate" hreflang="fa" href="${o}/fa/"/><xhtml:link rel="alternate" hreflang="x-default" href="${o}/"/>`;
 const guideUrls=GUIDES.flatMap(guide=>{
  const en=`${o}/${guide.slug}.html`,fa=`${o}/fa/${guide.slug}.html`;
  const gh=`<xhtml:link rel="alternate" hreflang="en" href="${en}"/><xhtml:link rel="alternate" hreflang="fa" href="${fa}"/><xhtml:link rel="alternate" hreflang="x-default" href="${en}"/>`;
  return [`<url><loc>${en}</loc><lastmod>${lastmod}</lastmod>${gh}</url>`,`<url><loc>${fa}</loc><lastmod>${lastmod}</lastmod>${gh}</url>`];
 }).join('');
 await fs.writeFile(path.join(dist,'sitemap.xml'),`<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml"><url><loc>${o}/</loc><lastmod>${lastmod}</lastmod>${hrefs}</url><url><loc>${o}/fa/</loc><lastmod>${lastmod}</lastmod>${hrefs}</url>${guideUrls}<url><loc>${o}/app.html</loc><lastmod>${lastmod}</lastmod></url><url><loc>${o}/account.html</loc><lastmod>${lastmod}</lastmod></url></urlset>`);
}
await fs.writeFile(path.join(dist,'404.html'),'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,follow"><title>Page not found — Ratatoskr</title><link rel="icon" href="/assets/favicon.png" type="image/png"><link rel="stylesheet" href="/styles.css"></head><body><main class="wrap section"><h1>That path leads elsewhere.</h1><p>The page you’re looking for isn’t here.</p><a class="button button-gold" href="/">Return to Ratatoskr</a><p lang="fa" dir="rtl">این صفحه پیدا نشد. <a href="/fa/">بازگشت به صفحهٔ فارسی</a></p></main></body></html>');
console.log('Built English + Persian static pages for '+(config.siteUrl||'a preview domain'));
const releaseAssets={};
for(const [name,type] of [['app.js','text/javascript; charset=utf-8'],['header.css','text/css; charset=utf-8'],['redesign.css','text/css; charset=utf-8'],['assets/hero-1.3.7-en.webp','image/webp'],['assets/hero-1.3.7-fa.webp','image/webp'],['assets/android-home-1.4.1.webp','image/webp'],['assets/android-light-1.4.1.webp','image/webp'],['assets/android-settings-1.4.1.webp','image/webp']]){
 releaseAssets['/'+name]={type,base64:(await fs.readFile(path.join(dist,name))).toString('base64')};
}
await fs.writeFile(path.join(dist,'release-assets.json'),JSON.stringify(releaseAssets));
