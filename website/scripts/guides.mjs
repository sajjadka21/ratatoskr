const VERIFICATION_META = '<meta name="google-site-verification" content="l3wIUGH4iZydM-CIxb_RLOVZA_2qkaVyMDiuvq00uzw">';

export const GUIDES = [
  {
    slug: 'linux-download-manager',
    en: {
      title: 'Ratatoskr — Free Linux Download Manager (.deb, .rpm, AppImage)',
      description: 'Install Ratatoskr, a free local-first Linux download manager with resumable transfers, queues, scheduling, browser extension, and tosk CLI on Ubuntu, Debian, Fedora, and Arch.',
      kicker: 'Guide · Linux',
      h1: 'A modern download manager for Linux.',
      lead: 'Ratatoskr runs natively on 64-bit Linux distributions with WebKitGTK 4.1 — offering .deb, .rpm, AppImage, and a portable .tar.gz archive, plus browser integration and the tosk CLI.',
      breadcrumb: 'Linux download manager',
      body: `
        <section class="guide-section">
          <h2>Choose the right package</h2>
          <div class="guide-card-grid">
            <article class="guide-card">
              <h3>Debian / Ubuntu / Mint (.deb)</h3>
              <p>Best for apt-based distributions (Ubuntu 22.04+, Debian 12+, Linux Mint). Supports in-app updates.</p>
            </article>
            <article class="guide-card">
              <h3>Fedora / openSUSE / RHEL (.rpm)</h3>
              <p>Native RPM package for Fedora 37+ and openSUSE. Updates directly from inside Ratatoskr.</p>
            </article>
            <article class="guide-card">
              <h3>AppImage</h3>
              <p>A single portable file that works across distributions without modifying system packages.</p>
            </article>
            <article class="guide-card">
              <h3>Portable Archive (.tar.gz)</h3>
              <p>No package manager needed. Unpack and run <code>./install.sh</code> to add a menu entry for your user.</p>
            </article>
          </div>
        </section>
        <section class="guide-section">
          <h2>Quick install commands</h2>
          <pre class="guide-pre"># Debian / Ubuntu / Linux Mint
sudo apt install ./Ratatoskr_VERSION_amd64.deb

# Fedora
sudo dnf install ./Ratatoskr-VERSION-1.x86_64.rpm

# AppImage
chmod +x Ratatoskr_VERSION_amd64.AppImage
./Ratatoskr_VERSION_amd64.AppImage

# Archive (no package manager)
tar -xzf Ratatoskr-VERSION-linux-x86_64.tar.gz
cd Ratatoskr-VERSION && ./install.sh</pre>
          <p>To merge separate video and audio streams downloaded from media pages, install <code>ffmpeg</code> from your distribution’s package manager.</p>
        </section>
        <section class="guide-section">
          <h2>Key features on Linux</h2>
          <ul>
            <li>Resumable, segmented downloads with adaptive connections (when supported by the source server).</li>
            <li>Named queues, speed limits, categories, folder rules, and scheduling.</li>
            <li>Chrome, Edge, Brave, and Firefox browser extension connected via native messaging.</li>
            <li><code>tosk</code> command-line tool that talks to the same running engine and SQLite database.</li>
            <li>Optional metadata-only sync with Windows, Android, and the iPhone PWA.</li>
          </ul>
        </section>
      `,
      ctaTitle: 'Ready to install on Linux?',
      ctaText: 'Download the latest verified release with SHA-256 checksums.',
      ctaPrimary: 'Go to downloads',
      ctaSecondary: 'Compare with IDM',
      ctaSecondaryHref: '/idm-alternative.html',
    },
    fa: {
      title: 'راتاتوسک — دانلود منیجر رایگان برای لینوکس (deb, rpm, AppImage)',
      description: 'دانلود و نصب راتاتوسک، دانلود منیجر رایگان و فارسی برای اوبونتو، دبیان، فدورا، اوپن‌سوزه و آرچ با قابلیت ادامه دانلود، صف، زمان‌بندی، افزونه مرورگر و خط فرمان tosk.',
      kicker: 'راهنما · لینوکس',
      h1: 'دانلود منیجر رایگان و مدرن برای لینوکس.',
      lead: 'راتاتوسک روی توزیع‌های ۶۴ بیتی لینوکس با WebKitGTK 4.1 اجرا می‌شود و برای Debian/Ubuntu، Fedora/openSUSE، AppImage و فایل فشردهٔ ساده بستهٔ رسمی دارد.',
      breadcrumb: 'دانلود منیجر لینوکس',
      body: `
        <section class="guide-section">
          <h2>کدام بسته برای توزیع من مناسب‌تر است؟</h2>
          <div class="guide-card-grid">
            <article class="guide-card">
              <h3>دبیان / اوبونتو / مینت (<span dir="ltr">.deb</span>)</h3>
              <p>بهترین انتخاب برای Ubuntu 22.04+، Debian 12+ و Linux Mint. از آپدیت داخلی برنامه پشتیبانی می‌کند.</p>
            </article>
            <article class="guide-card">
              <h3>فدورا / اوپن‌سوزه (<span dir="ltr">.rpm</span>)</h3>
              <p>بستهٔ رسمی برای Fedora 37+ و openSUSE با امکان به‌روزرسانی مستقیم از داخل برنامه.</p>
            </article>
            <article class="guide-card">
              <h3><span dir="ltr">AppImage</span></h3>
              <p>یک فایل مستقل و قابل حمل که بدون تغییر در بسته‌های سیستم روی اکثر توزیع‌ها اجرا می‌شود.</p>
            </article>
            <article class="guide-card">
              <h3>آرشیو ساده (<span dir="ltr">.tar.gz</span>)</h3>
              <p>بدون نیاز به مدیر بسته؛ فایل را باز کن و <code>./install.sh</code> را اجرا کن تا در منوی کاربر اضافه شود.</p>
            </article>
          </div>
        </section>
        <section class="guide-section">
          <h2>دستورات نصب سریع</h2>
          <pre class="guide-pre"># Debian / Ubuntu / Linux Mint
sudo apt install ./Ratatoskr_VERSION_amd64.deb

# Fedora
sudo dnf install ./Ratatoskr-VERSION-1.x86_64.rpm

# AppImage
chmod +x Ratatoskr_VERSION_amd64.AppImage
./Ratatoskr_VERSION_amd64.AppImage

# Archive (without package manager)
tar -xzf Ratatoskr-VERSION-linux-x86_64.tar.gz
cd Ratatoskr-VERSION && ./install.sh</pre>
          <p>برای یکی‌کردن تصویر و صدا در دانلود رسانه‌ها، بستهٔ <code>ffmpeg</code> را از مخزن توزیع خودت نصب کن.</p>
        </section>
        <section class="guide-section">
          <h2>امکانات کلیدی در لینوکس</h2>
          <ul>
            <li>دانلود چندبخشی و قابل ادامه (بسته به پشتیبانی سرور مبدأ).</li>
            <li>صف‌های نام‌دار، سقف سرعت، دسته‌بندی، قانون پوشه‌ها و زمان‌بندی.</li>
            <li>افزونه مرورگر برای Chrome، Edge، Brave و Firefox.</li>
            <li>خط فرمان <code>tosk</code> متصل به همان موتور و پایگاه داده برنامه.</li>
            <li>همگام‌سازی اختیاری فقط برای فراداده امن با ویندوز، اندروید و وب‌اپ آیفون.</li>
          </ul>
        </section>
      `,
      ctaTitle: 'آمادهٔ نصب روی لینوکس هستی؟',
      ctaText: 'آخرین نسخه را همراه با چک‌سام SHA-256 دریافت کن.',
      ctaPrimary: 'رفتن به صفحه دانلود',
      ctaSecondary: 'مقایسه با IDM',
      ctaSecondaryHref: '/fa/idm-alternative.html',
    },
  },
  {
    slug: 'idm-alternative',
    en: {
      title: 'Ratatoskr vs IDM — Free Cross-Platform Download Manager Alternative',
      description: 'Compare Ratatoskr and IDM honestly across price, Linux and Android support, Persian RTL UI, traffic tracking, browser extensions, queues, and optional sync.',
      kicker: 'Guide · Comparison',
      h1: 'Ratatoskr vs IDM: a free cross-platform alternative.',
      lead: 'IDM is a well-known Windows download manager. Ratatoskr focuses on being free for personal use, cross-platform across Windows, Linux, and Android, and built natively for both Persian (RTL) and English.',
      breadcrumb: 'IDM alternative',
      body: `
        <section class="guide-section">
          <h2>Side-by-side comparison</h2>
          <div class="guide-table-wrap">
            <table class="guide-table">
              <thead><tr><th>Feature</th><th>Ratatoskr</th><th>IDM</th></tr></thead>
              <tbody>
                <tr><td>Price &amp; license</td><td>Free for personal &amp; noncommercial use (desktop); GPL-3.0 (Android)</td><td>Paid license after trial period</td></tr>
                <tr><td>Operating systems</td><td>Windows, Linux, Android, iOS (PWA), Telegram bot</td><td>Windows only</td></tr>
                <tr><td>Resumable &amp; segmented downloads</td><td>Yes (depends on server support)</td><td>Yes</td></tr>
                <tr><td>Persian RTL &amp; Solar Hijri calendar</td><td>Built-in first-class support + English</td><td>Community translations / limited RTL</td></tr>
                <tr><td>Domestic vs international traffic stats</td><td>Estimated using editable domain rules</td><td>Not built in</td></tr>
                <tr><td>Browser extensions</td><td>Chrome, Edge, Brave, Firefox</td><td>Major browsers</td></tr>
                <tr><td>Queues &amp; scheduling</td><td>Yes</td><td>Yes</td></tr>
                <tr><td>Command-line control</td><td><code>tosk</code> CLI sharing the live engine</td><td>Basic command-line switches</td></tr>
                <tr><td>Optional multi-device sync</td><td>Metadata-only (official or self-hosted server)</td><td>No</td></tr>
                <tr><td>Source availability</td><td>Public on GitHub</td><td>Closed source</td></tr>
              </tbody>
            </table>
          </div>
          <p>IDM remains a mature, Windows-only commercial tool with decades of edge-case tuning. Choose Ratatoskr if you want a free, modern, cross-platform download manager with Linux/Android support, native Persian RTL, and transparent local-first privacy.</p>
        </section>
      `,
      ctaTitle: 'Try Ratatoskr for free',
      ctaText: 'No account required. Download for Windows, Linux, or Android.',
      ctaPrimary: 'Download Ratatoskr',
      ctaSecondary: 'Linux install guide',
      ctaSecondaryHref: '/linux-download-manager.html',
    },
    fa: {
      title: 'مقایسه راتاتوسک با IDM — جایگزین رایگان دانلود منیجر',
      description: 'مقایسه واقعی و بدون اغراق راتاتوسک با IDM از نظر قیمت، پشتیبانی لینوکس و اندروید، زبان فارسی و تاریخ شمسی، آمار ترافیک، افزونه مرورگر و همگام‌سازی اختیاری.',
      kicker: 'راهنما · مقایسه',
      h1: 'مقایسه راتاتوسک با IDM: یک جایگزین رایگان و چندپلتفرمی.',
      lead: 'IDM یکی از معروف‌ترین دانلود منیجرهای ویندوز است. راتاتوسک برای کسانی ساخته شده که یک دانلود منیجر رایگان برای استفاده شخصی، چندپلتفرمی (ویندوز، لینوکس و اندروید) و کاملاً فارسی و راست‌به‌چپ می‌خواهند.',
      breadcrumb: 'مقایسه با IDM',
      body: `
        <section class="guide-section">
          <h2>مقایسه دقیق ویژگی‌ها</h2>
          <div class="guide-table-wrap">
            <table class="guide-table">
              <thead><tr><th>ویژگی</th><th>راتاتوسک</th><th>IDM</th></tr></thead>
              <tbody>
                <tr><td>قیمت و مجوز</td><td>رایگان برای استفاده شخصی/غیرتجاری (دسکتاپ)؛ GPL-3.0 (اندروید)</td><td>پولی (پس از دوره آزمایشی)</td></tr>
                <tr><td>پلتفرم‌ها</td><td>ویندوز، لینوکس، اندروید، وب‌اپ آیفون (PWA) و ربات تلگرام</td><td>فقط ویندوز</td></tr>
                <tr><td>دانلود چندبخشی و ادامه دانلود</td><td>بله (بسته به پشتیبانی سرور)</td><td>بله</td></tr>
                <tr><td>فارسی، RTL و تاریخ شمسی</td><td>پشتیبانی بومی و کامل + انگلیسی</td><td>ترجمه کاربری / محدود</td></tr>
                <tr><td>آمار ترافیک داخلی و بین‌المللی</td><td>تخمین با قانون دامنه‌های قابل ویرایش</td><td>ندارد</td></tr>
                <tr><td>افزونه مرورگر</td><td>Chrome، Edge، Brave و Firefox</td><td>مرورگرهای اصلی</td></tr>
                <tr><td>صف و زمان‌بندی</td><td>بله</td><td>بله</td></tr>
                <tr><td>خط فرمان</td><td>ابزار <code>tosk</code> متصل به موتور اصلی</td><td>سوئیچ‌های پایه</td></tr>
                <tr><td>همگام‌سازی اختیاری</td><td>فقط فراداده امن (سرور رسمی یا سرور شخصی)</td><td>ندارد</td></tr>
                <tr><td>کد منبع</td><td>منتشرشده روی GitHub</td><td>بسته‌متن</td></tr>
              </tbody>
            </table>
          </div>
          <p>IDM هنوز هم یک ابزار تجاری قدیمی و پخته برای ویندوز است. اگر یک دانلود منیجر رایگان و امروزی با پشتیبانی لینوکس و اندروید، رابط فارسی و شمسی، و شفافیت حریم خصوصی می‌خواهی، راتاتوسک گزینه مناسبی است.</p>
        </section>
      `,
      ctaTitle: 'راتاتوسک را رایگان امتحان کن',
      ctaText: 'بدون نیاز به حساب کاربری؛ برای ویندوز، لینوکس و اندروید.',
      ctaPrimary: 'دریافت راتاتوسک',
      ctaSecondary: 'راهنمای نصب لینوکس',
      ctaSecondaryHref: '/fa/linux-download-manager.html',
    },
  },
];

export function renderGuidePage({ guide, lang, siteUrl, version, escape }) {
  const isFa = lang === 'fa';
  const copy = guide[lang];
  const origin = escape(siteUrl);
  const enUrl = `${origin}/${guide.slug}.html`;
  const faUrl = `${origin}/fa/${guide.slug}.html`;
  const selfUrl = isFa ? faUrl : enUrl;
  const homeUrl = isFa ? '/fa/' : '/';
  const otherLangHref = isFa ? `/${guide.slug}.html` : `/fa/${guide.slug}.html`;
  const otherLangLabel = isFa ? 'English' : 'فارسی';
  const homeLabel = isFa ? 'راتاتوسک' : 'Ratatoskr';
  const image = `${origin}/assets/social-preview.jpg`;
  const ldJson = JSON.stringify({
    '@context': 'https://schema.org',
    '@graph': [
      {
        '@type': 'BreadcrumbList',
        itemListElement: [
          { '@type': 'ListItem', position: 1, name: homeLabel, item: `${siteUrl}${homeUrl}` },
          { '@type': 'ListItem', position: 2, name: copy.breadcrumb, item: `${siteUrl}${isFa ? `/fa/${guide.slug}.html` : `/${guide.slug}.html`}` },
        ],
      },
      {
        '@type': 'TechArticle',
        headline: copy.h1,
        description: copy.description,
        inLanguage: isFa ? 'fa-IR' : 'en-US',
        url: `${siteUrl}${isFa ? `/fa/${guide.slug}.html` : `/${guide.slug}.html`}`,
        image: `${siteUrl}/assets/social-preview.jpg`,
        about: {
          '@type': 'SoftwareApplication',
          name: 'Ratatoskr',
          softwareVersion: version || '1.4.0',
          applicationCategory: 'UtilitiesApplication',
        },
      },
    ],
  }).replace(/</g, '\\u003c');

  return `<!doctype html>
<html lang="${lang}"${isFa ? ' dir="rtl"' : ''}>
<head>
 <meta charset="utf-8">
 <meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
 ${VERIFICATION_META}
 <meta name="robots" content="index,follow,max-image-preview:large">
 <title>${escape(copy.title)}</title>
 <meta name="description" content="${escape(copy.description)}">
 <link rel="canonical" href="${selfUrl}">
 <link rel="alternate" hreflang="en" href="${enUrl}">
 <link rel="alternate" hreflang="fa" href="${faUrl}">
 <link rel="alternate" hreflang="x-default" href="${enUrl}">
 <meta property="og:type" content="article">
 <meta property="og:site_name" content="Ratatoskr">
 <meta property="og:title" content="${escape(copy.title)}">
 <meta property="og:description" content="${escape(copy.description)}">
 <meta property="og:url" content="${selfUrl}">
 <meta property="og:image" content="${image}">
 <meta name="twitter:card" content="summary_large_image">
 <meta name="twitter:title" content="${escape(copy.title)}">
 <meta name="twitter:description" content="${escape(copy.description)}">
 <meta name="twitter:image" content="${image}">
 <script type="application/ld+json">${ldJson}</script>
 <link rel="icon" href="/assets/favicon.png" type="image/png">
 <link rel="apple-touch-icon" href="/assets/apple-touch-icon.png">
 <script src="/appearance-init.js"></script>
 <link rel="stylesheet" href="/styles.css">
 <link rel="stylesheet" href="/header.css">
 <link rel="stylesheet" href="/redesign.css">
 <link rel="stylesheet" href="/guide.css">
</head>
<body>
 <header class="site-header wrap" data-menu-open="false">
  <a class="header-brand" href="${homeUrl}" aria-label="${homeLabel}"><img src="/assets/app-icon.png" width="38" height="38" alt=""><span><span class="brand-wordmark" aria-hidden="true"></span><small>${isFa ? 'دانلود منیجر' : 'Download manager'}</small></span></a>
  <div class="header-actions">
   <a class="language-switch" href="${otherLangHref}" lang="${isFa ? 'en' : 'fa'}" hreflang="${isFa ? 'en' : 'fa'}">${otherLangLabel}</a>
   <a class="button button-gold guide-header-dl" href="${homeUrl}#download">${isFa ? 'دانلود' : 'Download'}</a>
  </div>
 </header>
 <main class="guide-main">
  <nav class="guide-breadcrumb" aria-label="Breadcrumb"><a href="${homeUrl}">${homeLabel}</a><span>/</span><span>${escape(copy.breadcrumb)}</span></nav>
  <section class="guide-hero">
   <p class="section-kicker guide-kicker">${escape(copy.kicker)}</p>
   <h1>${escape(copy.h1)}</h1>
   <p>${escape(copy.lead)}</p>
  </section>
  ${copy.body}
  <section class="guide-cta">
   <div>
    <h2 class="guide-cta-title">${escape(copy.ctaTitle)}</h2>
    <p>${escape(copy.ctaText)}</p>
   </div>
   <div class="guide-cta-actions">
    <a class="button button-gold" href="${homeUrl}#download">${escape(copy.ctaPrimary)}</a>
    <a class="text-link" href="${copy.ctaSecondaryHref}">${escape(copy.ctaSecondary)}</a>
   </div>
  </section>
  <nav class="guide-related" aria-label="${isFa ? 'صفحات مرتبط' : 'Related pages'}">
   <a href="${homeUrl}">${isFa ? 'صفحه اصلی' : 'Home'}</a>
   <a href="${copy.ctaSecondaryHref}">${escape(copy.ctaSecondary)}</a>
   <a href="/account.html">${isFa ? 'حساب و سینک' : 'Account & Sync'}</a>
   <a href="/app.html">${isFa ? 'وب‌اپ آیفون (PWA)' : 'iPhone Web App (PWA)'}</a>
   <a href="https://t.me/ratatoskrdlbot" target="_blank" rel="noopener noreferrer">${isFa ? 'ربات تلگرام' : 'Telegram Bot'}</a>
  </nav>
 </main>
</body>
</html>`;
}
