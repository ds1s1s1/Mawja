"""Builds the website in docs/ (GitHub Pages). Edit the text here, then run: py tools/build_site.py"""
import math
import pathlib
import re

DOCS = pathlib.Path(__file__).resolve().parent.parent / 'docs'
SITE = 'https://ds1s1s1.github.io/Mawja/'
REPO = 'https://github.com/ds1s1s1/Mawja'
LATEST = REPO + '/releases/latest'  # always the release page, never a direct file link

GH = '<svg viewBox="0 0 16 16" width="20" height="20" fill="currentColor" aria-hidden="true"><path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8z"/></svg>'
LOGO = '<svg viewBox="0 0 32 32" width="32" height="32" aria-hidden="true"><rect width="32" height="32" rx="7" fill="#0b6477"/><path d="M6 12q2.5-3 5 0t5 0 5 0 5 0M6 19q2.5-3 5 0t5 0 5 0 5 0" fill="none" stroke="#fff" stroke-width="2.4" stroke-linecap="round"/></svg>'


# ---- the picture: one tower, three real wavelengths, one house ----

def wave(name, label, length, y):
    x0, x1 = 428, 764
    steps = [x0 - length + i * length / 12 for i in range(int((x1 - x0 + length) / length * 12) + 2)]
    d = 'M' + ' '.join(f'{x:.1f},{y - 15 * math.sin((x - x0) / length * 2 * math.pi):.1f}' for x in steps)
    return (f'<g class="w w{name}"><g clip-path="url(#air)"><path d="{d}" style="--l:{length}px"/></g>'
            f'<rect x="544" y="{y - 17}" width="108" height="34" rx="17"/><text x="598" y="{y + 7}">{label} MHz</text></g>')


def tower(x, top, base, half):
    out, n = [], 7
    for i in range(n):
        a, b = i / n, (i + 1) / n
        ya, yb = top + (base - top) * a, top + (base - top) * b
        wa, wb = 9 + (half - 9) * a, 9 + (half - 9) * b
        c = '#cf3f2e' if i % 2 == 0 else '#fff'
        s = '#a92f21' if i % 2 == 0 else '#c9d6d8'
        out.append(f'<path d="M{x - wa:.1f} {ya:.1f}L{x + wb:.1f} {yb:.1f}M{x + wa:.1f} {ya:.1f}L{x - wb:.1f} {yb:.1f}M{x - wb:.1f} {yb:.1f}H{x + wb:.1f}" stroke="{s}" stroke-width="3"/>'
                   f'<path d="M{x - wa:.1f} {ya:.1f}L{x - wb:.1f} {yb:.1f}" stroke="{s}" stroke-width="7"/><path d="M{x + wa:.1f} {ya:.1f}L{x + wb:.1f} {yb:.1f}" stroke="{c}" stroke-width="7"/>')
    return '<g fill="none">' + ''.join(out) + '</g>'


def palm(x, y, h, s):
    fronds = ''.join(f'<path d="M0 0Q{dx * .5:.0f} {dy - 26} {dx} {dy}Q{dx * .45:.0f} {dy - 8} 0 0" fill="{c}"/>'
                     for dx, dy, c in [(-62, 16, '#2f6b4f'), (-50, -16, '#3c8462'), (-20, -40, '#2f6b4f'), (24, -42, '#4b9a74'), (54, -16, '#4b9a74'), (64, 18, '#3c8462')])
    return (f'<path d="M{x - 6} {y}Q{x + 6} {y - h / 2} {x} {y - h}L{x + 8} {y - h}Q{x + 16} {y - h / 2} {x + 8} {y}Z" fill="#a8825a"/>'
            f'<g transform="translate({x + 4} {y - h}) scale({s})">{fronds}</g>')


def block(x, y, w, base, wall='#f1e3c6', side='#d8c199'):
    """A flat-roofed house lit from the right."""
    wins = ''.join(f'<path d="M{wx} {wy}h20v28h-20z" fill="#5b8794"/><path d="M{wx} {wy}h20v6h-20z" fill="#3e6875"/>'
                   for wy in range(y + 26, base - 40, 52) for wx in range(x + 22, x + w - 30, 44))
    return (f'<path d="M{x} {y}h{w}V{base}H{x}z" fill="{wall}"/><path d="M{x} {y}h14V{base}h-14z" fill="{side}"/>'
            f'<path d="M{x - 5} {y - 9}h{w + 10}v11h-{w + 10}z" fill="#fbf3e1"/>{wins}')


def scene(alt):
    far = '<path d="M-400 330L-330 270 -200 300 -60 262 40 290 170 236 300 286 420 250 560 300 720 246 860 292 1010 232 1160 284 1290 250 1400 288 1530 240 1700 330z" fill="#b5d5d6"/>'
    mid = ''.join(f'<path d="M{x} {y}h{w}V360h-{w}z" fill="#9cc3c6"/>' for x, y, w in
                  [(-330, 262, 60), (-240, 286, 60), (-150, 268, 70), (-60, 240, 54), (10, 282, 90), (120, 252, 48), (190, 288, 70), (500, 284, 60), (580, 262, 44), (640, 292, 80), (980, 256, 50), (1050, 284, 80), (1150, 244, 52), (1230, 280, 90), (1350, 250, 56), (1430, 284, 90), (1560, 262, 60)])
    house = (
        '<path d="M766 150h196v232H766z" fill="#f6ead0"/><path d="M766 150h18v232h-18z" fill="#dcc59c"/>'
        '<path d="M758 138h212v15H758z" fill="#fffaf0"/><path d="M758 153h212v5H758z" fill="#cdb488"/>'
        '<path d="M886 100h50v38h-50z" fill="#fff"/><path d="M886 100h13v38h-13z" fill="#cfdadb"/><path d="M882 96h58v8h-58z" fill="#e7eeee"/>'
        '<path d="M796 178h84v78h-84z" fill="#2d5562"/><path d="M804 186h68v62h-68z" fill="#ffe9b8"/><path d="M790 254h96v9h-96z" fill="#fffaf0"/>'
        '<path d="M826 196h24q4 0 4 4v54h-32v-54q0-4 4-4z" fill="#fff"/><path d="M822 200q0-4 4-4h6v58h-10z" fill="#d5dfe0"/><circle class="led" cx="843" cy="207" r="3.6"/>'
        '<path d="M906 186h34v52h-34z" fill="#5b8794"/><path d="M906 186h34v9h-34z" fill="#3e6875"/>'
        '<path d="M796 298h44v54h-44z" fill="#5b8794"/><path d="M796 298h44v9h-44z" fill="#3e6875"/>'
        '<path d="M876 296h52v86h-52z" fill="#0b6477"/><path d="M876 296h12v86h-12z" fill="#084b5a"/><circle cx="918" cy="342" r="3.5" fill="#ffe9b8"/>')
    mast = (tower(400, 74, 384, 44)
            + '<path d="M397 34h6v44h-6z" fill="#a92f21"/><circle cx="400" cy="32" r="6" fill="#cf3f2e"/>'
            + ''.join(f'<path d="M{x} {y}h13v46h-13z" fill="#fff"/><path d="M{x} {y}h4v46h-4z" fill="#c9d6d8"/>' for x, y in [(368, 86), (419, 86), (364, 150), (426, 150)])
            + '<path d="M372 104h56M368 170h64" stroke="#7f979b" stroke-width="4"/>')
    waves = wave('28', 700, 150, 112) + wave('3', 1800, 58, 176) + wave('78', 3500, 30, 240)
    return f'''<svg class="scene" id="scene" data-on="3" viewBox="-337 0 2000 430" preserveAspectRatio="xMidYMax slice" role="img" aria-label="{alt}">
<defs><clipPath id="air"><path d="M428 60H764V300H428z"/></clipPath></defs>
{far}{mid}
<path d="M-400 350Q200 326 600 346T1700 340V430H-400z" fill="#ead6ae"/>
{block(-310, 246, 140, 376, '#ecd9b4', '#cfb688')}{block(-120, 262, 150, 372)}{block(60, 226, 128, 376, '#ecd9b4', '#cfb688')}{block(1010, 238, 140, 376, '#ecd9b4', '#cfb688')}{block(1180, 268, 160, 374)}{block(1390, 240, 128, 376, '#ecd9b4', '#cfb688')}{block(1540, 270, 150, 374)}
{palm(250, 380, 104, .9)}{palm(300, 388, 70, .7)}{palm(986, 390, 118, 1)}{palm(-150, 386, 96, .85)}{palm(1362, 390, 104, .9)}
<path d="M356 384h100l22 10H330z" fill="#d2b684"/>{mast}
<path d="M740 382h240l26 12H716z" fill="#d2b684"/>{house}
{waves}
<path d="M-400 398Q300 380 700 396T1700 392V430H-400z" fill="#dfc794"/>
</svg>'''


TUNER_JS = '''<script>{
const s=document.getElementById('scene'),o=document.getElementById('say'),b=[...document.querySelectorAll('.tuner button')],still=matchMedia('(prefers-reduced-motion: reduce)').matches;
let t;const set=x=>{clearInterval(t);b.forEach(e=>e.setAttribute('aria-pressed',e===x));o.textContent=x.dataset.say;
if(x.value==='auto'){const q=['28','3','78'];let i=0;s.dataset.on=still?'all':q[0];if(!still)t=setInterval(()=>s.dataset.on=q[i=(i+1)%3],1100)}else s.dataset.on=x.value};
b.forEach(e=>e.onclick=()=>set(e));set(b[0])}</script>'''


def tuner(label, options):
    return (f'<div class="tuner"><div role="group" aria-label="{label}">'
            + ''.join(f'<button type="button" value="{v}" data-say="{say}">{t}</button>' for v, t, say in options)
            + '</div><p id="say"></p></div>')


# ---- page frame ----

NAV = [('./', 'الرئيسية'), ('lock.html', 'تثبيت التردد'), ('ping.html', 'البنق العالي'), ('routers.html', 'الراوترات'), ('en.html', 'English')]


def button(text):
    return f'<a class="btn" href="{LATEST}">{GH}<span>{text}</span></a>'


def shot(name, w, h, alt, note):
    return f'<figure><img src="img/{name}" width="{w}" height="{h}" alt="{alt}" loading="lazy"><figcaption>{note}</figcaption></figure>'


def page(name, title, desc, body, lang='ar'):
    ar = lang == 'ar'
    here = './' if name == 'index' else name + '.html'
    url = SITE + ('' if name == 'index' else here)
    nav = ''.join(f'<a href="{h}"{" aria-current=page" if h == here else ""}{" lang=en" if h == "en.html" else ""}>{t}</a>' for h, t in NAV) if ar else '<a href="./" lang="ar">العربية</a>'
    foot = ('مشروع مستقل، غير تابع لهواوي أو Brovi أو ZTE أو TP-Link أو أي مشغّل اتصالات. القفل الخاطئ قد يقطع الإنترنت إلى أن تعيد الراوتر إلى الوضع التلقائي، فاستخدمه على مسؤوليتك.', 'الكود', 'الإبلاغ عن مشكلة', 'الرخصة (MIT)') if ar else (
        'An independent project, not affiliated with Huawei, Brovi, ZTE, TP-Link or any carrier. A wrong lock can leave the router offline until you set it back to automatic. Use it at your own risk.', 'Source code', 'Report a problem', 'License (MIT)')
    html = f'''<!doctype html>
<html lang="{lang}" dir="{'rtl' if ar else 'ltr'}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="{url}">
{'<meta name="google-site-verification" content="2JB2qynPC0G91TpgtQJkWF5GNu9GwGZPFeRqNKaI4rk">' + chr(10) if name == 'index' else ''}<link rel="icon" href="logo.svg" type="image/svg+xml">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{SITE}img/og.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#cde9ee">
<link rel="stylesheet" href="style.css">
</head>
<body class="{'home' if name in ('index', 'en') else 'guide'}">
<header><a class="brand" href="{'./' if ar else 'en.html'}">{LOGO}<b>{'موجة' if ar else 'Mawja'}</b></a><nav>{nav}</nav><a class="repo" href="{REPO}" aria-label="GitHub">{GH}<span>GitHub</span></a></header>
<main>
{body.strip()}
</main>
<footer><p>{foot[0]}</p><p><a href="{REPO}">{foot[1]}</a> <a href="{REPO}/issues">{foot[2]}</a> <a href="{REPO}/blob/main/LICENSE">{foot[3]}</a></p></footer>
</body>
</html>
'''
    (DOCS / f'{name}.html').write_text(html, encoding='utf-8', newline='\n')


END = f'''<aside class="get"><div><h2>جرّبها على راوترك</h2><p>مجانية ومفتوحة المصدر. تفتح لك صفحة آخر إصدار في GitHub، ومنها تختار ملف ويندوز أو الأندرويد.</p></div>{button('صفحة آخر إصدار في GitHub')}</aside>'''


# ---- pages ----

page('index', 'موجة: تثبيت ترددات راوتر 5G و4G (ويندوز وأندرويد)', 'برنامج مجاني ومفتوح المصدر لتثبيت الترددات والبرج في راوترات هواوي وBrovi وZTE وTP-Link، مع مسح الأبراج وقياس البنق. بالعربي.', f'''
<section class="hero">
<div class="intro"><h1>تثبيت ترددات راوتر 5G و4G</h1>
<div><p>راوترك يختار التردد بنفسه، وقد يتنقّل بين ترددات بعضها أبطأ أو أكثر ازدحاماً. موجة تثبّته على التردد الذي تختاره، ثم تقيس لك الإشارة والبنق لتعرف هل تحسّن.</p>
{button('صفحة التحميل في GitHub')}
<p class="small">مجانية ومفتوحة المصدر، لويندوز 10 و11 والأندرويد.</p></div></div>
{scene('برج اتصالات يرسل ثلاث موجات بترددات مختلفة إلى راوتر في بيت، وواحدة منها هي المستخدمة')}
{tuner('اختر التردد', [
    ('auto', 'تلقائي', 'الراوتر يختار بنفسه، ويتنقّل بين الترددات.'),
    ('28', '700', 'مثبّت على 700 (B28): يصل إلى مسافة أبعد.'),
    ('3', '1800', 'مثبّت على 1800 (B3): نقطة بداية جيدة لبنق ثابت.'),
    ('78', '3500', 'مثبّت على 3500 (n78): تردد 5G، أسرع عادةً ومداه أقصر.')])}
</section>

<section class="tour">
<div class="row"><div><h2>تمسح الأبراج من مكانك</h2><p>تجرّب الترددات واحداً واحداً، وترتّبها حسب الإشارة والبنق والازدحام. أوقف المسح متى شئت، فترجع تردداتك كما كانت.</p></div>
{shot('towers.webp', 752, 342, 'جدول رادار الأبراج: كل تردد وإشارته وبنقه وازدحامه', 'رادار الأبراج في نسخة ويندوز، ببيانات تجريبية')}</div>
<div class="row"><div><h2>ترجّع تردداتك إذا انقطع الاتصال</h2><p>اختر الترددات واضغط تثبيت. وإذا لم يعد الإنترنت بعد القفل، فإن <b>قفل الأمان</b> يعيد الراوتر إلى ما كان عليه. ومعها توليفات جاهزة لشبكات السعودية.</p></div>
{shot('lock.webp', 562, 188, 'توليفة جاهزة لشبكة STC وتحتها مفتاح قفل الأمان مفعّلاً', 'التوليفات الجاهزة وقفل الأمان، ببيانات تجريبية')}</div>
<div class="row"><div><h2>تسجّل البنق طوال اليوم</h2><p>رسوم للإشارة والبنق والسرعة، وأسرع ساعات اليوم وأبطؤها، وسجل للانقطاعات. تعرف منها هل المشكلة في التردد أم في ازدحام المساء.</p></div>
{shot('monitor.webp', 753, 385, 'رسم قوة الإشارة خلال يوم، ومتوسط البنق لكل ساعة', 'تبويب المراقبة في نسخة ويندوز، ببيانات تجريبية')}</div>
</section>

<section class="trust"><h2>اعرف ما ستشغّله قبل أن تشغّله</h2>
<dl>
<div><dt>الكود كله منشور</dt><dd>كل سطر في البرنامج <a href="{REPO}">منشور في GitHub</a>، وتستطيع بناءه بنفسك بدل تحميله جاهزاً.</dd></div>
<div><dt>كلمة مرور الراوتر تبقى في جهازك</dt><dd>لا حساب ولا تسجيل. تُحفظ كلمة المرور مشفّرة على جهازك، ولا يستخدمها البرنامج إلا للدخول إلى راوترك.</dd></div>
<div><dt>ما الذي يتصل به؟</dt><dd>راوترك أولاً، ثم خوادم عامة مثل Cloudflare وGoogle لقياس البنق والسرعة، وGitHub لمعرفة هل نزل إصدار جديد. ويرسل حزماً صغيرة إلى Cloudflare لإبقاء دمج الترددات نشطاً، وتستطيع إيقافها. تقارير الأعطال مغلقة ما لم تفعّلها.</dd></div>
<div><dt>لماذا قد يحذّرك ويندوز؟</dt><dd>لأن الملف بلا توقيع رقمي مدفوع. للتأكد من أنه الملف الأصلي، قارن بصمته بالبصمة المكتوبة في ملف <span dir="ltr">SHA256SUMS.txt</span> في صفحة الإصدار.</dd></div>
</dl></section>

<section class="steps"><h2>التحميل من GitHub</h2>
<ol>
<li><b>افتح صفحة آخر إصدار</b><span>هي الصفحة الرسمية الوحيدة للتحميل.</span></li>
<li><b>انزل إلى قسم <span dir="ltr">Assets</span></b><span>فيه ملفات الإصدار كلها.</span></li>
<li><b>اختر ملف جهازك</b><span><span dir="ltr">Mawja.exe</span> لويندوز، أو <span dir="ltr">Mawja.apk</span> للأندرويد.</span></li>
</ol>
{button('صفحة آخر إصدار في GitHub')}
<p class="small">نسخة الأندرويد للإشارة وتثبيت التردد وقفل الأمان والرسائل وفحص البنق والسرعة. مسح الأبراج وسجل المراقبة في نسخة ويندوز.</p>
</section>

<section class="reads"><h2>قبل أن تبدأ</h2>
<a href="routers.html"><b>هل راوترك مدعوم؟</b><span>موديلات هواوي وBrovi وZTE وTP-Link، وما يعمل على كل منها.</span></a>
<a href="lock.html"><b>طريقة تثبيت التردد</b><span>الخطوات، وأي تردد تختار، وكيف ترجع إلى الوضع التلقائي.</span></a>
<a href="ping.html"><b>البنق عالٍ على 5G؟</b><span>خمسة فحوصات تعرف بها السبب قبل أن تغيّر شيئاً.</span></a>
<p class="small">جُرّبت موجة على الشبكات السعودية فقط. القفل اليدوي ومسح الأبراج يعملان مع أي تردد يدعمه راوترك.</p>
</section>
{TUNER_JS}''')

page('lock', 'طريقة تثبيت التردد في راوتر 5G (هواوي، ZTE، TP-Link)', 'خطوات تثبيت تردد 4G و5G في الراوتر من الكمبيوتر، وكيف تختار التردد، وكيف ترجع إلى الوضع التلقائي.', f'''
<div class="title"><h1>طريقة تثبيت التردد في راوتر 5G</h1>
<p>تثبيت التردد يمنع الراوتر من اختيار التردد بنفسه. يفيدك حين يقفز بين ترددين أحدهما أسوأ من الآخر، ولا يفيدك إذا كان البرج مزدحماً على كل تردداته.</p></div>
<article>
<h2>قبل أن تبدأ</h2>
<ul>
<li>جهّز كلمة مرور صفحة الراوتر، وهي غير كلمة مرور الواي فاي.</li>
<li>أغلق صفحة الراوتر في المتصفح، فأغلب الراوترات لا تقبل إلا جلسة دخول واحدة.</li>
<li>تأكد أن راوترك في <a href="routers.html">قائمة الراوترات المدعومة</a>.</li>
</ul>
<h2>الخطوات</h2>
<ol class="walk">
<li><b>حمّل البرنامج وشغّله.</b> من <a href="{LATEST}">صفحة آخر إصدار في GitHub</a>. نسخة ويندوز ملف واحد لا يحتاج إلى تثبيت.</li>
<li><b>اتصل بالراوتر.</b> اختر الموديل من أعلى النافذة، واكتب كلمة المرور، ثم اتصل.</li>
<li><b>سجّل وضعك الحالي.</b> قِس البنق والسرعة الآن، حتى يكون عندك ما تقارن به.</li>
<li><b>امسح الأبراج.</b> من تبويب «رادار الأبراج وقفل الخلية» اضغط «بدء مسح الأبراج».</li>
<li><b>ثبّت التردد.</b> من تبويب «الترددات والدمج» فعّل «قفل الأمان»، وحدّد الترددات، ثم اضغط «تثبيت الترددات المحددة».</li>
<li><b>قِس مرة ثانية.</b> ينقطع الاتصال ثوانيَ ثم يعود. قارن بالقياس الأول، وأبقِ القفل إذا تحسّن.</li>
</ol>
{shot('towers.webp', 752, 342, 'جدول رادار الأبراج مرتباً من الأفضل', 'نتيجة المسح ترتّب الترددات في مكانك، ببيانات تجريبية')}
<h2>أي تردد أختار؟</h2>
<p>لا يوجد تردد أفضل للجميع، فالنتيجة تختلف من حيّ إلى حيّ ومن ساعة إلى ساعة. هذه نقاط بداية من التوليفات الجاهزة في البرنامج:</p>
<div class="scroll"><table>
<tr><th>التوليفة</th><th>متى تجرّبها</th></tr>
<tr><td><span dir="ltr">B3</span></td><td>تريد أثبت بنق (1800 وحده)</td></tr>
<tr><td><span dir="ltr">B1 + B3</span></td><td>توازن بين البنق والسرعة للألعاب</td></tr>
<tr><td><span dir="ltr">B3 + n77 + n78</span></td><td>أسرع تحميل 5G على STC</td></tr>
<tr><td><span dir="ltr">B28</span></td><td>البرج بعيد (700، مداه أطول)</td></tr>
</table></div>
<h2>انقطع الإنترنت بعد القفل؟</h2>
<p>مع «قفل الأمان» ترجع تردداتك السابقة وحدها. وإن لم ترجع، فاضغط «إزالة القفل» في تبويب «الترددات والدمج»، فيعود الراوتر إلى الاختيار التلقائي.</p>
{END}</article>''')

page('ping', 'البنق عالي على 5G في السعودية: كيف تعرف السبب', 'خمسة فحوصات لمعرفة سبب البنق العالي أو المتذبذب على راوتر 5G: السلك، وبُعد السيرفر، والضغط على الخط، والتردد، وازدحام البرج.', f'''
<div class="title"><h1>البنق عالٍ على 5G؟ اعرف السبب أولاً</h1>
<p>للبنق العالي أكثر من سبب، وتثبيت التردد يعالج بعضها فقط. افحص بهذا الترتيب، وغيّر شيئاً واحداً في كل مرة.</p></div>
<article>
<ol class="walk">
<li><b>وصّل الجهاز بسلك.</b> إذا استقر البنق، فالمشكلة في الواي فاي لا في الشبكة.</li>
<li><b>قِس إلى أكثر من سيرفر.</b> بنق منخفض إلى الشرق الأوسط وعالٍ إلى أوروبا سببه المسافة، ولا يغيّره أي قفل.</li>
<li><b>قِس أثناء التحميل.</b> إذا قفز البنق حين يحمّل أحد في البيت، فالخط مضغوط، وهذا ما يسمى <span dir="ltr">Bufferbloat</span>.</li>
<li><b>ثبّت تردداً واحداً.</b> ابدأ بـ<span dir="ltr">B3</span> وحده، ثم جرّب <span dir="ltr">B1 + B3</span>، وقارن. الخطوات في <a href="lock.html">صفحة تثبيت التردد</a>.</li>
<li><b>قارن بين ساعات اليوم.</b> إذا ساء البنق كل مساء على كل الترددات، فالأغلب أن البرج مزدحم، والتثبيت لا يحل الازدحام.</li>
</ol>
<h2>كيف تفحص بموجة</h2>
<p>تبويب «اختبار السرعة» يقيس البنق إلى سيرفرات قريبة وبعيدة، ويفحصه والخط مضغوط:</p>
{shot('ping.webp', 561, 206, 'بنق خمسة سيرفرات في الشرق الأوسط وأوروبا', 'السيرفر البعيد بنقه أعلى مهما كان ترددك، ببيانات تجريبية')}
<p>وتبويب «المراقبة» يسجّل البنق ما دام البرنامج مفتوحاً، ويبيّن أسرع الساعات وأبطأها:</p>
{shot('monitor.webp', 753, 385, 'رسم الإشارة خلال يوم ومتوسط البنق لكل ساعة', 'أسرع الساعات وأبطؤها خلال أسبوع، ببيانات تجريبية')}
{END}</article>''')

MODELS = [
    ('هواوي', '192.168.8.1', 'H138-380 (CPE Pro 3)|H122-373 (CPE Pro 2)|H112-370 / H112-372 (CPE Pro)|H312-371|B818-263|B628 / B535 / B715'),
    ('Brovi', '192.168.8.1', 'H155-383|H155-381|H155-382|H153-381|H158-381'),
    ('ZTE', '192.168.0.1', 'MC801A|MC888 / MC888 Pro|MC889|MU5001 / MU5120'),
    ('TP-Link', '192.168.1.1', 'Archer NX600|Archer NX200 / NX210|Archer NX510v|Deco X50-5G|Archer MR600 / MR400'),
]
models = ''.join(f'<section class="maker"><h2>{n}</h2><p>صفحة الراوتر: <span dir="ltr">{ip}</span></p><ul dir="ltr">' + ''.join(f'<li>{m}</li>' for m in ms.split('|')) + '</ul></section>' for n, ip, ms in MODELS)
page('routers', 'راوترات 5G و4G المدعومة في موجة: هواوي، Brovi، ZTE، TP-Link', 'قائمة الراوترات التي تعمل مع موجة، وما يدعمه كل منها من تثبيت التردد وقفل الخلية.', f'''
<div class="title"><h1>هل راوترك مدعوم؟</h1>
<p>ستجد رقم الموديل على الملصق أسفل الراوتر أو خلفه.</p></div>
<article>
<div class="makers">{models}</div>
<h2>ما الذي يعمل على كل شركة؟</h2>
<div class="scroll"><table class="can">
<tr><th>الميزة</th><th>هواوي وBrovi</th><th>ZTE</th><th>TP-Link</th></tr>
<tr><td>تثبيت التردد</td><td>نعم</td><td>نعم</td><td>نعم</td></tr>
<tr><td>الرسائل والأجهزة المتصلة</td><td>نعم</td><td>نعم</td><td>نعم</td></tr>
<tr><td>قفل الخلية</td><td>حسب نظام الراوتر</td><td>نعم</td><td class="no">لا</td></tr>
<tr><td>مسح الراوتر وفحص الدمج</td><td class="no">لا</td><td class="no">لا</td><td>نعم</td></tr>
<tr><td>أكواد USSD</td><td>نعم</td><td class="no">لا</td><td class="no">لا</td></tr>
</table></div>
<h2>انتبه لهذه النقاط</h2>
<ul>
<li>أنظمة هواوي وBrovi القديمة تقفل ترددات 4G فقط. يسأل البرنامج راوترك عمّا يقبله، ويخبرك إذا لم يقبل قفل 5G.</li>
<li>لم يُجرَّب كل موديل في القائمة. إذا لم يعمل راوترك، <a href="{REPO}/issues">فأبلغني في GitHub</a>.</li>
<li>نسخة الأندرويد تدعم من TP-Link موديلي <span dir="ltr">NX600</span> و<span dir="ltr">NX200</span> فقط.</li>
<li>موجة لا تفك قفل الشبكة عن المودم.</li>
</ul>
{END}</article>''')

page('en', 'Mawja: band and cell lock for 4G/5G routers (Huawei, Brovi, ZTE, TP-Link)', 'Free open-source Windows and Android app to lock 4G/5G bands and cells on home routers, scan towers and measure ping.', f'''
<section class="hero">
<div class="intro"><h1>Lock the bands on your 4G/5G router</h1>
<div><p>Your router picks a band by itself and may hop between ones that are slower or busier. Mawja locks it to the band you choose, then measures signal and ping so you can see whether it helped.</p>
{button('Get it from GitHub')}
<p class="small">Free and open source, for Windows 10 and 11 and Android.</p></div></div>
{scene('A cell tower sending three waves of different frequency to a router in a house, one of them in use')}
{tuner('Choose a band', [
    ('auto', 'Auto', 'The router chooses, and hops between bands.'),
    ('28', '700', 'Locked to 700 (B28): reaches further.'),
    ('3', '1800', 'Locked to 1800 (B3): a good first try for steady ping.'),
    ('78', '3500', 'Locked to 3500 (n78): 5G, usually faster with a shorter reach.')])}
</section>
<section class="tour">
<div class="row"><div><h2>Puts your bands back if the lock fails</h2><p>Tick the bands and lock. If the internet does not come back, Safe-Lock restores what the router had before. A tower scan on Windows ranks the bands where you are.</p></div>
{shot('lock-en.webp', 562, 185, 'A ready preset with the Safe-Lock switch turned on', 'Presets and Safe-Lock, with demo data')}</div>
</section>
<section class="trust"><h2>Know what you run</h2>
<dl>
<div><dt>All of the code is public</dt><dd>Read it <a href="{REPO}">on GitHub</a>, or build the app yourself.</dd></div>
<div><dt>Your router password stays with you</dt><dd>No account and no sign-up. The password is stored encrypted on your device.</dd></div>
<div><dt>What it connects to</dt><dd>Your router, public servers such as Cloudflare and Google for ping and speed tests, and GitHub to check for a new version. It sends a few tiny packets to Cloudflare to keep carrier aggregation active, which you can turn off. Crash reports are off unless you turn them on.</dd></div>
<div><dt>Why Windows may warn you</dt><dd>The file has no paid code signature. To check it is the original, compare its hash with SHA256SUMS.txt on the release page.</dd></div>
</dl></section>
<section class="steps"><h2>Supported routers and download</h2>
<p>Huawei, Brovi, ZTE and TP-Link. See the <a href="{REPO}#supported-routers">full model list</a>. Tested on Saudi networks only; manual lock and tower scan work with any band your router supports. On the release page, open <b>Assets</b> and pick Mawja.exe or Mawja.apk.</p>
{button('Latest release on GitHub')}
</section>
{TUNER_JS}''', 'en')

(DOCS / 'logo.svg').write_text(LOGO.replace('<svg ', '<svg xmlns="http://www.w3.org/2000/svg" ', 1), encoding='utf-8', newline='\n')
(DOCS / 'sitemap.xml').write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                  + ''.join(f'<url><loc>{SITE}{p}</loc></url>\n' for p in ['', 'lock.html', 'ping.html', 'routers.html', 'en.html']) + '</urlset>\n', encoding='utf-8', newline='\n')

for f in DOCS.glob('*.html'):
    text = f.read_text(encoding='utf-8')
    assert '/releases/latest/download' not in text, f'{f.name}: direct download link'
    for link in re.findall(r'(?:href|src)="([^":#]+)"', text):
        assert link == './' or (DOCS / link).exists(), f'{f.name}: missing {link}'
print('built', len(list(DOCS.glob('*.html'))), 'pages')
