#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
昱成資產管理顧問有限公司 — 報告書自動產生系統
Flask Web App: 表單填寫 → PDF 下載（無資料庫，stateless）

需求：pip install flask weasyprint jinja2
啟動：python3 app.py
"""

import io, base64, re, os, hmac, secrets
from pathlib import Path
from flask import Flask, render_template_string, request, send_file, Response, session, redirect
from jinja2 import Template
import weasyprint

app = Flask(__name__)
SCRIPT_DIR = Path(__file__).parent

# ──────────────────────────────────────────────────────────
# 存取保護
# 客戶必須使用管理者提供的秘密連結進入：/?access=<APP_ACCESS_TOKEN>
# 驗證成功後以安全 session cookie 維持本次瀏覽器的使用權限。
# ──────────────────────────────────────────────────────────
ACCESS_TOKEN = os.environ.get('APP_ACCESS_TOKEN', '').strip()
app.secret_key = os.environ.get('SECRET_KEY') or secrets.token_hex(32)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
    SESSION_COOKIE_SECURE=os.environ.get('SESSION_COOKIE_SECURE', '').lower() in {'1', 'true', 'yes'},
)


@app.before_request
def require_access_token():
    if request.endpoint == 'healthz':
        return None

    if not ACCESS_TOKEN:
        return '服務尚未設定存取連結', 503

    if session.get('authorized') is True:
        return None

    supplied_token = request.args.get('access', '')
    if supplied_token and hmac.compare_digest(supplied_token, ACCESS_TOKEN):
        session.clear()
        session['authorized'] = True
        return redirect(request.path)

    # 未授權時刻意回傳 404，不透露服務是否存在。
    return 'Not Found', 404


@app.route('/healthz')
def healthz():
    return {'status': 'ok'}

# ──────────────────────────────────────────────────────────
# Logo 載入（啟動時讀取一次）
# ──────────────────────────────────────────────────────────
def load_logo():
    p = SCRIPT_DIR / 'logo_gold.png'
    if p.exists():
        return base64.b64encode(p.read_bytes()).decode()
    return ''

LOGO_B64 = load_logo()
LOGO_DATA_URI = f"data:image/png;base64,{LOGO_B64}" if LOGO_B64 else ""

@app.route('/logo')
def serve_logo():
    p = SCRIPT_DIR / 'logo_gold.png'
    if p.exists():
        return Response(p.read_bytes(), mimetype='image/png')
    return '', 404


# ══════════════════════════════════════════════════════════
# 共用 CSS（封面 + 內頁 + 封底）
# ══════════════════════════════════════════════════════════
PDF_COMMON_CSS = """
* { margin:0; padding:0; box-sizing:border-box; }
@page { size: A4; margin: 0; }
@page content {
  size: A4;
  margin-top: 22mm; margin-bottom: 18mm;
  margin-left: 18mm; margin-right: 18mm;
  @top-left   { content: element(header-left); }
  @top-right  { content: element(header-right); }
  @bottom-center { content: element(footer); }
}
:root {
  --navy-dark: #152C28;
  --navy:      #1E3632;
  --navy-mid:  #2C4A45;
  --slate:     #3A5C55;
  --gold:      #C4A96A;
  --gold-light:#D4BC84;
  --gold-bg:   #F9F5EC;
  --text-dark: #1A2520;
  --text-mid:  #4A5850;
  --text-light:#7A8C86;
  --bg-light:  #F4F8F7;
  --table-alt: #ECF2F0;
  --divider:   #C8D8D4;
  --white:     #FFFFFF;
}
body {
  font-family: "Noto Sans TC","PingFang TC","Microsoft JhengHei","Heiti TC",sans-serif;
  font-size: 9.5pt; color: var(--text-dark); line-height: 1.6;
}
/* ── COVER ── */
.cover { page:cover; width:210mm; height:297mm; background:var(--navy-dark);
  position:relative; overflow:hidden; page-break-after:always; }
@page cover { margin:0; }
.cover-left-bar { position:absolute; left:0; top:0; width:5mm; height:100%;
  background:linear-gradient(180deg,var(--gold) 0%,#7A6030 100%); }
.cover-top-band { position:absolute; top:0; left:0; right:0; height:72mm;
  background:var(--navy-mid); overflow:hidden; }
.cover-top-band::after { content:''; position:absolute; bottom:-1px; left:0; right:0;
  height:12mm; background:var(--navy-dark); clip-path:polygon(0 100%,100% 0,100% 100%); }
.cover-grid { position:absolute; top:0; left:0; right:0; bottom:0;
  background-image:
    repeating-linear-gradient(90deg,rgba(255,255,255,0.04) 0,rgba(255,255,255,0.04) 1px,transparent 1px,transparent 14mm),
    repeating-linear-gradient(0deg, rgba(255,255,255,0.04) 0,rgba(255,255,255,0.04) 1px,transparent 1px,transparent 12mm); }
.cover-logo-block { position:absolute; top:10mm; left:12mm; display:flex; align-items:center; gap:4mm; }
.cover-logo-img { height:34mm; width:auto; }
.cover-logo-text { border-left:0.4mm solid rgba(196,169,106,0.4); padding-left:4mm; }
.cover-logo-en  { font-size:13pt; font-weight:900; color:var(--gold); letter-spacing:3px; display:block; }
.cover-logo-cn  { font-size:9pt; color:rgba(255,255,255,0.7); letter-spacing:2px; display:block; margin-top:1mm; }
.cover-logo-sub { font-size:7pt; color:rgba(255,255,255,0.35); letter-spacing:1px; display:block; margin-top:1mm; }
.cover-divider  { position:absolute; top:58mm; left:12mm; right:12mm; height:0.4mm;
  background:linear-gradient(90deg,var(--gold) 0%,transparent 100%); }
.cover-type-badge { position:absolute; top:68mm; left:12mm;
  background:var(--gold); color:var(--navy-dark); font-size:7pt; font-weight:700;
  letter-spacing:2px; padding:1.5mm 5mm; border-radius:0.5mm; }
.cover-title-block { position:absolute; top:82mm; left:12mm; right:12mm; }
.cover-report-badge { display:inline-block; border:0.5mm solid var(--gold); color:var(--gold);
  font-size:7pt; letter-spacing:2.5px; padding:1.5mm 4mm; border-radius:0.5mm; margin-bottom:5mm; }
.cover-main-title { font-size:36pt; font-weight:900; color:var(--white); letter-spacing:4px;
  line-height:1.1; margin-bottom:2mm; }
.cover-main-title .gold { color:var(--gold); }
.cover-sub-title { font-size:11pt; color:rgba(196,169,106,0.75); letter-spacing:4px;
  margin-top:3mm; padding-top:3mm; border-top:0.3mm solid rgba(196,169,106,0.25); }
.cover-client-card { position:absolute; bottom:48mm; left:12mm; right:12mm;
  border:0.6mm solid var(--gold); border-radius:2mm; overflow:hidden; }
.cover-card-header { background:var(--gold); padding:2.5mm 6mm; font-size:7.5pt;
  font-weight:700; color:var(--navy-dark); letter-spacing:3px; }
.cover-card-body { background:rgba(21,44,40,0.95); padding:5mm 6mm 4mm; }
.cover-client-name { font-size:20pt; font-weight:900; color:var(--white); letter-spacing:2px; margin-bottom:2mm; }
.cover-client-rep  { font-size:10pt; color:rgba(196,169,106,0.8); margin-bottom:3mm; }
.cover-client-meta { border-top:0.3mm solid rgba(255,255,255,0.1); padding-top:3mm;
  font-size:8pt; color:#7A9E96; display:flex; gap:8mm; }
.cover-footer { position:absolute; bottom:0; left:0; right:0; height:20mm; background:var(--navy); }
.cover-footer-gold-bar { position:absolute; left:0; top:0; width:5mm; height:100%;
  background:linear-gradient(180deg,var(--gold) 0%,#7A6030 100%); }
.cover-footer-content { position:absolute; top:0; left:0; right:0; bottom:0;
  display:flex; align-items:center; justify-content:center; flex-direction:column; gap:1.5mm; }
.cover-footer-main { font-size:8pt; color:rgba(255,255,255,0.45); letter-spacing:0.5px; text-align:center; }
.cover-confidential { font-size:6.5pt; color:rgba(255,255,255,0.2); text-align:center; }
/* ── CONTENT HEADER/FOOTER ── */
.page-header-left { position:running(header-left); font-size:8pt; font-weight:700;
  color:var(--navy); border-bottom:1.5pt solid var(--gold); padding-bottom:1mm; }
.page-header-right { position:running(header-right); font-size:8pt; color:var(--text-light);
  border-bottom:0.5pt solid var(--divider); padding-bottom:1mm; text-align:right; }
.page-footer { position:running(footer); background:transparent; color:#AAAAAA;
  font-size:7.5pt; text-align:center; padding:2mm 0;
  border-top:0.4pt solid var(--divider); width:100%; }
/* ── SECTION HEADERS ── */
.section { margin-top:6mm; margin-bottom:4mm; page-break-inside:avoid; }
.section-eyebrow { font-size:7.5pt; font-weight:700; color:var(--gold); letter-spacing:2px; margin-bottom:1mm; }
.section-title { font-size:15pt; font-weight:900; color:var(--navy); margin-bottom:2mm; line-height:1.2; }
.section-rule { border:none; height:0; border-top:1.5pt solid var(--gold); margin-bottom:4mm; }
.sub-title { font-size:10.5pt; font-weight:700; color:var(--navy); margin:4mm 0 2mm;
  padding-left:3mm; border-left:2.5pt solid var(--gold); }
/* ── HIGHLIGHT BOXES ── */
.highlight-row { display:flex; gap:3mm; margin:3mm 0 5mm; }
.highlight-box { flex:1; background:var(--gold-bg); border:0.8pt solid var(--gold);
  border-radius:2mm; text-align:center; padding:4mm 2mm; }
.highlight-label { font-size:7.5pt; color:var(--text-light); margin-bottom:1.5mm; }
.highlight-value { font-size:15pt; font-weight:900; color:var(--navy); line-height:1.15; }
.highlight-unit  { font-size:7.5pt; color:var(--text-mid); margin-top:0.5mm; }
/* ── TABLES ── */
table { width:100%; border-collapse:collapse; margin-bottom:3mm; font-size:9pt; }
.table-navy thead tr { background:var(--navy); color:var(--white); }
.table-navy thead th { padding:4pt 6pt; text-align:center; font-weight:700; border-bottom:1.5pt solid var(--gold); }
.table-navy tbody tr:nth-child(even) { background:var(--table-alt); }
.table-navy tbody tr:nth-child(odd)  { background:var(--white); }
.table-navy tbody td { padding:4pt 6pt; text-align:center; border:0.4pt solid var(--divider); }
.table-navy tbody td.left { text-align:left; }
.table-navy tbody td.gold { color:var(--gold); font-weight:700; }
.table-info { width:100%; border-collapse:collapse; margin-bottom:3mm; }
.table-info tr:nth-child(even) { background:var(--bg-light); }
.table-info tr:nth-child(odd)  { background:var(--white); }
.table-info td { padding:4pt 6pt; border:0.4pt solid var(--divider); font-size:9pt; }
.table-info td.info-label { width:42mm; background:var(--bg-light); color:var(--text-mid); font-weight:700; }
/* ── NOTICE / BULLET ── */
.notice { background:var(--bg-light); border:0.4pt solid var(--divider);
  border-left:2pt solid var(--gold); padding:2.5mm 4mm; font-size:8.5pt;
  color:var(--text-mid); margin:2mm 0 3mm; border-radius:0 1mm 1mm 0; }
p { margin-bottom:3mm; text-align:justify; line-height:1.7; }
.bullet-list { list-style:none; padding:0; margin:1mm 0 3mm; }
.bullet-list li { padding-left:5mm; position:relative; margin-bottom:1.5mm; line-height:1.6; }
.bullet-list li::before { content:"▸"; position:absolute; left:0; color:var(--gold); font-weight:700; }
/* ── FLOW STEPS ── */
.flow-steps { display:flex; gap:0; margin:3mm 0 4mm; align-items:center; flex-wrap:wrap; }
.flow-step { background:var(--navy); color:var(--white); padding:2mm 4mm;
  font-size:8pt; border-radius:1mm; text-align:center; flex:1; min-width:15mm; }
.flow-arrow { color:var(--gold); font-size:10pt; padding:0 1mm; flex-shrink:0; }
/* ── SIGN PAGE ── */
.sign-grid { display:flex; gap:5mm; margin-top:4mm; }
.sign-card { flex:1; border:1pt solid; border-radius:2mm; overflow:hidden; }
.sign-card.party-a { border-color:var(--navy); }
.sign-card.party-b { border-color:var(--gold); }
.sign-card-header { padding:3mm 5mm; font-weight:700; font-size:10pt; color:var(--white); }
.party-a .sign-card-header { background:var(--navy); }
.party-b .sign-card-header { background:var(--gold); color:var(--navy-dark); }
.sign-row { display:flex; border-top:0.4pt solid var(--divider); }
.sign-label { width:22mm; padding:3.5mm 4mm; background:var(--bg-light);
  font-size:8.5pt; color:var(--text-light); font-weight:700; flex-shrink:0; }
.sign-value { padding:3.5mm 4mm; font-size:9pt; color:var(--text-dark); flex:1; }
.sign-witnesses { border-collapse:collapse; width:100%; }
.sign-witnesses th { background:var(--navy); color:var(--white); padding:3.5mm 4mm;
  font-size:9pt; text-align:center; border-bottom:1.5pt solid var(--gold); }
.sign-witnesses td { padding:6mm 4mm 3mm; text-align:center;
  border:0.4pt solid var(--divider); font-size:9pt; color:var(--text-mid); }
.legal { font-size:8.5pt; color:var(--text-mid); line-height:1.7; text-align:justify; margin-bottom:3mm; }
.page-break { page-break-after:always; }
.avoid-break { page-break-inside:avoid; }
/* ── BACK COVER ── */
.back-cover { page:cover; width:210mm; height:297mm; background:var(--navy-dark);
  position:relative; overflow:hidden; page-break-before:always; }
.back-left-bar { position:absolute; left:0; top:0; width:5mm; height:100%;
  background:linear-gradient(180deg,var(--gold) 0%,#7A6030 100%); }
.back-right-deco { position:absolute; right:0; bottom:0; width:40mm; height:40mm;
  background:var(--navy-mid); clip-path:polygon(100% 0,100% 100%,0 100%); opacity:0.6; }
.back-cover::before { content:''; position:absolute; top:0; left:0; right:0; bottom:0;
  background-image:
    repeating-linear-gradient(90deg,rgba(255,255,255,0.02) 0,rgba(255,255,255,0.02) 1px,transparent 1px,transparent 18mm),
    repeating-linear-gradient(0deg, rgba(255,255,255,0.02) 0,rgba(255,255,255,0.02) 1px,transparent 1px,transparent 18mm); }
.back-top-line { position:absolute; top:18mm; left:12mm; right:12mm; height:0.5mm;
  background:linear-gradient(90deg,var(--gold) 0%,rgba(196,169,106,0.1) 100%); }
.back-center { position:absolute; top:50%; left:0; right:0; transform:translateY(-62%); text-align:center; }
.back-logo { height:42mm; width:auto; margin-bottom:5mm; }
.back-company-en { font-size:22pt; font-weight:900; color:var(--gold); letter-spacing:8px; margin-bottom:2mm; }
.back-company-cn { font-size:11pt; color:rgba(255,255,255,0.75); letter-spacing:4px; margin-bottom:6mm; }
.back-gold-rule { width:28mm; height:0.5mm; background:var(--gold); margin:0 auto 6mm; }
.back-tagline { font-size:10.5pt; color:rgba(196,169,106,0.85); letter-spacing:3px; margin-bottom:2mm; }
.back-sub-tagline { font-size:8.5pt; color:rgba(255,255,255,0.35); letter-spacing:1px; }
.back-services { position:absolute; bottom:72mm; left:14mm; right:14mm;
  display:flex; align-items:center; justify-content:center;
  border-top:0.3mm solid rgba(196,169,106,0.2); border-bottom:0.3mm solid rgba(196,169,106,0.2); padding:5mm 0; }
.back-service-item { flex:1; text-align:center; }
.back-service-icon { font-size:10pt; color:var(--gold); margin-bottom:2mm; }
.back-service-name { font-size:9pt; color:rgba(255,255,255,0.7); letter-spacing:1px; }
.back-service-divider { width:0.3mm; height:10mm; background:rgba(196,169,106,0.25); }
.back-contact-card { position:absolute; bottom:28mm; left:14mm; right:14mm;
  border:0.5mm solid rgba(196,169,106,0.3); border-radius:2mm; padding:4mm 6mm;
  background:rgba(44,74,69,0.4); }
.back-contact-row { display:flex; align-items:baseline; gap:4mm; margin-bottom:2mm; font-size:8.5pt; }
.back-contact-row:last-child { margin-bottom:0; }
.back-contact-label { color:var(--gold); font-weight:700; letter-spacing:1px; width:10mm; flex-shrink:0; }
.back-contact-value { color:rgba(255,255,255,0.65); letter-spacing:0.5px; }
.back-copyright { position:absolute; bottom:10mm; left:0; right:0;
  text-align:center; font-size:7pt; color:rgba(255,255,255,0.2); letter-spacing:0.5px; }
"""

# Shared back-cover HTML snippet
BACK_COVER_HTML = """
<div class="back-cover">
  <div class="back-left-bar"></div>
  <div class="back-right-deco"></div>
  <div class="back-top-line"></div>
  <div class="back-center">
    <img class="back-logo" src="{{ logo_gold }}" alt="YU CHENG Logo">
    <div class="back-company-en">YU CHENG</div>
    <div class="back-company-cn">昱 成 資 產 管 理 顧 問 有 限 公 司</div>
    <div class="back-gold-rule"></div>
    <div class="back-tagline">資金調度　×　財務優化　×　成長佈局</div>
    <div class="back-sub-tagline">讓您的企業與家庭穩健經營、持續成長</div>
  </div>
  <div class="back-services">
    <div class="back-service-item"><div class="back-service-icon">◈</div><div class="back-service-name">財務結構優化</div></div>
    <div class="back-service-divider"></div>
    <div class="back-service-item"><div class="back-service-icon">◈</div><div class="back-service-name">取得營運資金</div></div>
    <div class="back-service-divider"></div>
    <div class="back-service-item"><div class="back-service-icon">◈</div><div class="back-service-name">掌握政府資源</div></div>
    <div class="back-service-divider"></div>
    <div class="back-service-item"><div class="back-service-icon">◈</div><div class="back-service-name">提升企業競爭力</div></div>
  </div>
  <div class="back-contact-card">
    <div class="back-contact-row"><span class="back-contact-label">地址</span><span class="back-contact-value">114061 台北市內湖區文湖街 82 號 2 樓</span></div>
    <div class="back-contact-row"><span class="back-contact-label">電話</span><span class="back-contact-value">02-2657-9693</span></div>
    <div class="back-contact-row"><span class="back-contact-label">Email</span><span class="back-contact-value">wealth@yuchengpro.com</span></div>
    <div class="back-contact-row"><span class="back-contact-label">統編</span><span class="back-contact-value">00002952</span></div>
  </div>
  <div class="back-copyright">© 昱成資產管理顧問有限公司　All Rights Reserved　｜　本報告書屬商業機密，未經授權不得轉載</div>
</div>
"""


# ══════════════════════════════════════════════════════════
# 自然人版 PDF 模板
# ══════════════════════════════════════════════════════════
HTML_TEMPLATE_NATURAL = """<!DOCTYPE html>
<html lang="zh-TW">
<head>
<meta charset="UTF-8">
<style>
""" + PDF_COMMON_CSS + """
</style>
</head>
<body>

<div class="page-header-left">昱成資產管理顧問有限公司</div>
<div class="page-header-right">財 務 規 劃 報 告 書</div>
<div class="page-footer">本報告書屬商業機密　｜　wealth@yuchengpro.com</div>

<!-- 封面 -->
<div class="cover">
  <div class="cover-left-bar"></div>
  <div class="cover-top-band"><div class="cover-grid"></div></div>
  <div class="cover-logo-block">
    <img class="cover-logo-img" src="{{ logo_gold }}" alt="YU CHENG Logo">
    <div class="cover-logo-text">
      <span class="cover-logo-en">YU CHENG</span>
      <span class="cover-logo-cn">昱 成 資 產 管 理 顧 問</span>
      <span class="cover-logo-sub">Asset Management Consultants</span>
    </div>
  </div>
  <div class="cover-divider"></div>
  <div class="cover-title-block">
    <div class="cover-report-badge">FINANCIAL PLANNING REPORT</div>
    <div class="cover-main-title">財務<span class="gold">規劃</span><br>報告書</div>
    <div class="cover-sub-title">不動產增貸 × 現金流規劃</div>
  </div>
  <div class="cover-client-card">
    <div class="cover-card-header">委 託 客 戶　COMMISSIONED BY</div>
    <div class="cover-card-body">
      <div class="cover-client-name">{{ client_name }}　先生／女士</div>
      <div class="cover-client-meta">
        <span>報告日期：中華民國 {{ year }} 年 {{ month }} 月 {{ day }} 日</span>
        <span>服務單位：昱成資產管理顧問有限公司</span>
      </div>
    </div>
  </div>
  <div class="cover-footer">
    <div class="cover-footer-gold-bar"></div>
    <div class="cover-footer-content">
      <div class="cover-footer-main">114061 台北市內湖區文湖街82號2樓　｜　TEL 02-2657-9693　｜　wealth@yuchengpro.com</div>
      <div class="cover-confidential">本報告書屬商業機密文件，僅供委託客戶及昱成顧問團隊使用，未經授權不得轉載或揭露</div>
    </div>
  </div>
</div>

<!-- 第一頁：服務總覽 -->
<div class="content-page">
<div class="section avoid-break">
  <div class="section-eyebrow">OVERVIEW</div>
  <div class="section-title">服務委任總覽</div>
  <hr class="section-rule">
</div>
<p>茲昱成資產管理顧問有限公司（以下簡稱「乙方」）受 <strong>{{ client_name }}</strong> 先生／女士（以下簡稱「甲方」）專屬委任，提供個人及家庭全方位財富管理顧問服務，協助甲方建立完善的資產配置架構，依據不同人生階段、財務目標與風險屬性，規劃適合的資產配置策略，提升資產長期穩健成長的機會。</p>
<p>服務內容涵蓋財富建置規劃、資產配置優化、現金流管理、不動產與金融資產活化、退休金規劃、資產保全及風險管理。透過整合各類金融工具與財務策略，協助客戶提升資產運用效率，創造持續性現金流，打造可延續至下一世代的財富傳承架構。</p>

<div class="highlight-row avoid-break">
  <div class="highlight-box">
    <div class="highlight-label">不動產增貸額度</div>
    <div class="highlight-value">{{ loan_amount }}</div>
    <div class="highlight-unit">萬元</div>
  </div>
  <div class="highlight-box">
    <div class="highlight-label">預估可運用資金</div>
    <div class="highlight-value">{{ available_funds }}</div>
    <div class="highlight-unit">萬元</div>
  </div>
  <div class="highlight-box">
    <div class="highlight-label">投資規劃金額</div>
    <div class="highlight-value">{{ invest_amount }}</div>
    <div class="highlight-unit">萬元</div>
  </div>
  <div class="highlight-box">
    <div class="highlight-label">每月正向現金流</div>
    <div class="highlight-value">{{ cashflow_after }}</div>
    <div class="highlight-unit">萬元／月（寬限期後）</div>
  </div>
</div>

<div class="sub-title">本次委任規劃項目</div>
<table class="table-navy avoid-break">
  <thead><tr><th style="width:18mm">條次</th><th>規劃項目</th></tr></thead>
  <tbody>
    <tr><td class="gold">第壹條</td><td class="left">{{ client_name }} 名下不動產增貸規劃</td></tr>
    <tr><td class="gold">第貳條</td><td class="left">保單現金流規劃（基金配息 × 保單借款）</td></tr>
    <tr><td class="gold">第參條</td><td class="left">年度財務顧問費支付</td></tr>
  </tbody>
</table>
</div>
<div class="page-break"></div>

<!-- 第壹條：不動產增貸 -->
<div class="content-page">
<div class="section avoid-break">
  <div class="section-eyebrow">ARTICLE 1　｜　第 壹 條</div>
  <div class="section-title">{{ client_name }} 名下不動產增貸規劃</div>
  <hr class="section-rule">
</div>

<div class="sub-title">(A)　增貸標的</div>
<table class="table-info avoid-break">
  <tr><td class="info-label">增貸標的不動產</td><td>{{ property_addr }}</td></tr>
</table>

<div class="sub-title">(B)　額度評估</div>
<table class="table-info avoid-break">
  <tr><td class="info-label">預估不動產淨值</td><td>約新台幣 {{ net_value }} 萬元</td></tr>
  <tr><td class="info-label">預估可申請房貸額度</td><td>約新台幣 {{ loan_amount }} 萬元</td></tr>
  <tr><td class="info-label">最高可貸成數</td><td>{{ max_ltv }}</td></tr>
  <tr><td class="info-label">寬限期</td><td>{{ grace_period }}</td></tr>
  <tr><td class="info-label">最長還款年限</td><td>{{ max_term }}</td></tr>
  <tr><td class="info-label">參考利率（房貸）</td><td>{{ mtg_rate }}</td></tr>
  <tr><td class="info-label">裝潢貸款額度</td><td>約新台幣 {{ reno_amount }} 萬元</td></tr>
  <tr><td class="info-label">裝潢貸年限</td><td>{{ reno_term }}</td></tr>
  <tr><td class="info-label">裝潢貸參考利率</td><td>{{ reno_rate }}</td></tr>
</table>

<div class="sub-title">(C)　可運用資金試算</div>
<table class="table-navy avoid-break">
  <thead><tr><th>項目</th><th>金額</th></tr></thead>
  <tbody>
    <tr><td class="left">房貸額度</td><td>{{ loan_amount }} 萬</td></tr>
    <tr><td class="left">裝潢貸款額度</td><td>{{ reno_amount }} 萬</td></tr>
    <tr><td class="left">合計核貸額度</td><td>{{ total_loan }} 萬</td></tr>
    <tr><td class="left">扣除現有房貸餘額</td><td>（{{ existing_loan }} 萬）</td></tr>
    <tr>
      <td class="left" style="font-weight:700;color:var(--navy)">預估可運用資金</td>
      <td class="gold" style="font-weight:900;font-size:11pt">約 {{ available_funds }} 萬</td>
    </tr>
  </tbody>
</table>
<div class="notice">※ 實際核貸額度、利率及條件仍以銀行最終審核結果為準</div>

<div class="sub-title">(D)　每月還款試算</div>
<table class="table-navy avoid-break">
  <thead>
    <tr><th>還款期間</th><th>房貸月付</th><th>裝潢貸月付</th><th>每月合計</th></tr>
  </thead>
  <tbody>
    <tr>
      <td>寬限期內（利息期）</td>
      <td>NT$ {{ mtg_grace }}</td>
      <td>NT$ {{ reno_monthly }}</td>
      <td class="gold">約 NT$ {{ total_grace }} / 月</td>
    </tr>
    <tr>
      <td>寬限期後（本利攤）</td>
      <td>NT$ {{ mtg_full }}</td>
      <td>NT$ {{ reno_monthly }}</td>
      <td class="gold">約 NT$ {{ total_full }} / 月</td>
    </tr>
  </tbody>
</table>
<div class="notice">銀行建置費用：代書費 NT$6,000–8,000（一次性）　｜　設定費 每萬元NT$12（一次性）　｜　房屋火險地震險 NT$1,000–3,000/年</div>
</div>
<div class="page-break"></div>

<div class="content-page">
<div class="sub-title">(E)　顧問服務內容</div>
<ul class="bullet-list">
  <li>銀行方案評估與比較</li>
  <li>貸款條件優化建議</li>
  <li>財力與財務結構規劃</li>
  <li>銀行送件及融資策略協助</li>
  <li>資金活化與後續資產配置建議</li>
</ul>

<div class="sub-title">(F)　收費標準</div>
<p>以最終核准撥款總金額為計算基礎，<strong>收取 1% 顧問服務費</strong>，於銀行核准並完成撥款後收取。</p>

<!-- 第貳條：保單現金流 -->
<div class="section avoid-break" style="margin-top:7mm">
  <div class="section-eyebrow">ARTICLE 2　｜　第 貳 條</div>
  <div class="section-title">保單現金流規劃</div>
  <hr class="section-rule">
</div>

<div class="sub-title">一、基金配息規劃</div>
<table class="table-info avoid-break">
  <tr><td class="info-label">規劃投資金額</td><td>新台幣 {{ invest_amount }} 萬元</td></tr>
  <tr><td class="info-label">投資標的一</td><td>安達人壽—富貴大贏家變額萬能壽險（安聯收益成長 AMG7，美元現金）</td></tr>
  <tr><td class="info-label">投資標的二</td><td>施洛德環球收益（美元現金）</td></tr>
</table>

<table class="table-navy avoid-break">
  <thead>
    <tr><th>投入金額（台幣）</th><th>年配息率</th><th>配息次數</th><th>年配息金額</th></tr>
  </thead>
  <tbody>
    <tr>
      <td>{{ invest_amount }} 萬</td>
      <td>{{ dividend_rate }}</td>
      <td>每年配息 1 次</td>
      <td class="gold">{{ div_once }} 萬 左右</td>
    </tr>
    <tr>
      <td>{{ invest_amount }} 萬</td>
      <td>{{ dividend_rate }}</td>
      <td>每年配息 2 次</td>
      <td class="gold">{{ div_twice }} 萬 左右</td>
    </tr>
  </tbody>
</table>
</div>
<div class="page-break"></div>

<div class="content-page">
<div class="highlight-row avoid-break">
  <div class="highlight-box">
    <div class="highlight-label">每月正向現金流（寬限期內）</div>
    <div class="highlight-value">{{ cashflow_grace }}</div>
    <div class="highlight-unit">萬元／月，扣除房貸利息後</div>
  </div>
  <div class="highlight-box">
    <div class="highlight-label">每月正向現金流（寬限期後）</div>
    <div class="highlight-value">{{ cashflow_after }}</div>
    <div class="highlight-unit">萬元／月，扣除房貸本利攤後</div>
  </div>
  <div class="highlight-box">
    <div class="highlight-label">壽險保障（身故保底）</div>
    <div class="highlight-value">{{ life_insure }}</div>
    <div class="highlight-unit">萬元 資產傳承保障</div>
  </div>
</div>

<div class="sub-title">二、現金流服務收費</div>
<p>依乙方協助之每月現金流收取比例服務費：<strong>每月現金流金額之 10%</strong>。</p>

<div class="sub-title">三、保單資金活用規劃</div>
<ul class="bullet-list">
  <li>依保單現金價值申請保單借款，一般可貸額度約為現金價值之 40%～60%</li>
  <li>參考年利率約 3%～4%（依保險公司公告條件為準）</li>
  <li>申辦流程相對簡便，撥款速度快，無須出售既有資產</li>
  <li>可作為緊急預備金、投資機會資金或資產配置調整之運用工具</li>
</ul>

<div class="sub-title">四、壽險保障規劃</div>
<p>{{ client_name }} 先生／女士透過本次資產配置，預計提升身故壽險保障至新台幣至少保底 <strong>{{ life_insure }} 萬元</strong>，確保不動產借款負債無虞，完整建置資產傳承保障。</p>
<div class="notice avoid-break">投資型保單優勢：享有額外身故保障（保本傳承）、轉換標的免手續費、靈活活用保單貸款機制</div>

<!-- 第參條：顧問費 -->
<div class="section avoid-break" style="margin-top:7mm">
  <div class="section-eyebrow">ARTICLE 3　｜　第 參 條</div>
  <div class="section-title">年度財務顧問費支付</div>
  <hr class="section-rule">
</div>

<table class="table-navy avoid-break">
  <thead><tr><th>項目</th><th>金額</th><th>付款期限</th></tr></thead>
  <tbody>
    <tr>
      <td>年度財務顧問年費</td>
      <td class="gold" style="font-weight:700">新台幣 {{ annual_fee }} 元</td>
      <td>{{ annual_fee_due }}</td>
    </tr>
  </tbody>
</table>

<div class="sub-title">匯款資訊</div>
<table class="table-info avoid-break" style="width:80%">
  <tr><td class="info-label">銀行</td><td>國泰世華商業銀行 建成分行</td></tr>
  <tr><td class="info-label">戶名</td><td>昱成資產管理顧問有限公司</td></tr>
  <tr><td class="info-label">帳號</td><td>031-03-5012004</td></tr>
</table>
</div>
<div class="page-break"></div>

<!-- 第肆條 & 第伍條 -->
<div class="content-page">
<div class="section avoid-break">
  <div class="section-eyebrow">ARTICLE 4　｜　第 肆 條</div>
  <div class="section-title">保密條款</div>
  <hr class="section-rule">
</div>
<p class="legal">甲乙雙方對於因履行本合約而知悉或持有之他方任何資訊，均應負保密義務，非經他方書面同意，不得向任何第三人揭露或用於本合約以外之目的。此保密義務於本合約終止或屆滿後仍然有效。</p>

<div class="section avoid-break" style="margin-top:6mm">
  <div class="section-eyebrow">ARTICLE 5　｜　第 伍 條</div>
  <div class="section-title">其他條款</div>
  <hr class="section-rule">
</div>
<p class="legal">（一）乙方依本契約所為之著作及相關智慧財產權，均歸屬乙方所有，非經乙方書面同意，不得任意使用。</p>
<p class="legal">（二）本契約若有未盡事宜，應由雙方另以書面議定並依相關法令規定辦理；就本契約之修改或增訂，需經雙方當事人簽署後始生效力。</p>
<p class="legal">（三）若本契約內容之一部執行無效，不影響本約其他條件之履行時，其他法律行為，仍為有效。</p>

<!-- 簽署頁 -->
<div class="section avoid-break" style="margin-top:8mm">
  <div class="section-eyebrow">SIGNATURE PAGE</div>
  <div class="section-title">合約簽署頁</div>
  <hr class="section-rule">
</div>
<p>立合約書人茲同意並確認上述各條款，於中華民國 {{ year }} 年 {{ month }} 月 {{ day }} 日簽署。</p>

<div class="sign-grid avoid-break">
  <div class="sign-card party-a">
    <div class="sign-card-header">甲　方（委任人）</div>
    <div class="sign-row"><div class="sign-label">姓名</div><div class="sign-value">{{ client_name }}</div></div>
    <div class="sign-row"><div class="sign-label">身分證字號</div><div class="sign-value">{{ client_id }}</div></div>
    <div class="sign-row"><div class="sign-label">戶籍地址</div><div class="sign-value">{{ client_addr }}</div></div>
    <div class="sign-row"><div class="sign-label">手機</div><div class="sign-value">{{ client_phone }}</div></div>
    <div class="sign-row"><div class="sign-label">簽章</div><div class="sign-value" style="height:14mm"></div></div>
    <div class="sign-row"><div class="sign-label">日期</div><div class="sign-value">中華民國 {{ year }} 年　　月　　日</div></div>
  </div>
  <div class="sign-card party-b">
    <div class="sign-card-header">乙　方（受任人）</div>
    <div class="sign-row"><div class="sign-label">公司名稱</div><div class="sign-value">昱成資產管理顧問有限公司</div></div>
    <div class="sign-row"><div class="sign-label">地址</div><div class="sign-value">114061 台北市內湖區文湖街82號2樓</div></div>
    <div class="sign-row"><div class="sign-label">電話</div><div class="sign-value">02-2657-9693</div></div>
    <div class="sign-row"><div class="sign-label">統一編號</div><div class="sign-value">00002952</div></div>
    <div class="sign-row"><div class="sign-label">代表人</div><div class="sign-value">吳冠緯</div></div>
    <div class="sign-row"><div class="sign-label">日期</div><div class="sign-value">中華民國 {{ year }} 年　　月　　日</div></div>
  </div>
</div>

<table class="sign-witnesses avoid-break" style="margin-top:5mm">
  <thead><tr><th>執行專案顧問　簽章</th><th>備注</th></tr></thead>
  <tbody>
    <tr><td style="height:14mm">{{ advisor }}</td><td></td></tr>
  </tbody>
</table>
</div>

""" + BACK_COVER_HTML + """

</body>
</html>
"""


# ══════════════════════════════════════════════════════════
# 法人版 PDF 模板
# ══════════════════════════════════════════════════════════
HTML_TEMPLATE_CORPORATE = """<!DOCTYPE html>
<html lang="zh-TW">
<head>
<meta charset="UTF-8">
<style>
""" + PDF_COMMON_CSS + """
</style>
</head>
<body>

<div class="page-header-left">昱成資產管理顧問有限公司</div>
<div class="page-header-right">法 人 財 務 顧 問 報 告 書</div>
<div class="page-footer">本報告書屬商業機密　｜　wealth@yuchengpro.com</div>

<!-- 封面 -->
<div class="cover">
  <div class="cover-left-bar"></div>
  <div class="cover-top-band"><div class="cover-grid"></div></div>
  <div class="cover-logo-block">
    <img class="cover-logo-img" src="{{ logo_gold }}" alt="YU CHENG Logo">
    <div class="cover-logo-text">
      <span class="cover-logo-en">YU CHENG</span>
      <span class="cover-logo-cn">昱 成 資 產 管 理 顧 問</span>
      <span class="cover-logo-sub">Asset Management Consultants</span>
    </div>
  </div>
  <div class="cover-divider"></div>
  <div class="cover-type-badge">CORPORATE ADVISORY REPORT　法 人 版</div>
  <div class="cover-title-block">
    <div class="cover-report-badge">FINANCIAL ADVISORY REPORT</div>
    <div class="cover-main-title">法人<span class="gold">財務</span><br>顧問報告書</div>
    <div class="cover-sub-title">{{ service_scope }}</div>
  </div>
  <div class="cover-client-card">
    <div class="cover-card-header">委 託 法 人　COMMISSIONED ENTITY</div>
    <div class="cover-card-body">
      <div class="cover-client-name">{{ company_name }}</div>
      <div class="cover-client-rep">負責人：{{ rep_name }}　｜　統編：{{ company_tax }}</div>
      <div class="cover-client-meta">
        <span>報告日期：中華民國 {{ year }} 年 {{ month }} 月 {{ day }} 日</span>
        <span>服務單位：昱成資產管理顧問有限公司</span>
      </div>
    </div>
  </div>
  <div class="cover-footer">
    <div class="cover-footer-gold-bar"></div>
    <div class="cover-footer-content">
      <div class="cover-footer-main">114061 台北市內湖區文湖街82號2樓　｜　TEL 02-2657-9693　｜　wealth@yuchengpro.com</div>
      <div class="cover-confidential">本報告書屬商業機密文件，僅供委託客戶及昱成顧問團隊使用，未經授權不得轉載或揭露</div>
    </div>
  </div>
</div>

<!-- 服務總覽 -->
<div style="page:content">
<div class="section avoid-break">
  <div class="section-eyebrow">OVERVIEW</div>
  <div class="section-title">服務委任總覽</div>
  <hr class="section-rule">
</div>
<p>茲昱成資產管理顧問有限公司（以下簡稱「乙方」）受 <strong>{{ company_name }}</strong>（以下簡稱「甲方」）專屬委任，協助甲方客戶進行年度財稅規劃與融資計畫相關事宜，經雙方同意條款如下，以資共同遵守。</p>

<div class="highlight-row avoid-break">
  {% if need_setup %}
  <div class="highlight-box">
    <div class="highlight-label">設立有限公司</div>
    <div class="highlight-value" style="font-size:13pt">✓ 規劃中</div>
    <div class="highlight-unit">15~30 天完成</div>
  </div>
  {% endif %}
  {% if need_tax %}
  <div class="highlight-box">
    <div class="highlight-label">稅務最適化</div>
    <div class="highlight-value" style="font-size:13pt">✓ 規劃中</div>
    <div class="highlight-unit">進銷項優化</div>
  </div>
  {% endif %}
  {% if need_loan %}
  <div class="highlight-box">
    <div class="highlight-label">融資申請目標</div>
    <div class="highlight-value">{{ loan_target }}</div>
    <div class="highlight-unit">萬元</div>
  </div>
  {% endif %}
  {% if need_office %}
  <div class="highlight-box">
    <div class="highlight-label">外聘財務室</div>
    <div class="highlight-value" style="font-size:13pt">✓ 規劃中</div>
    <div class="highlight-unit">月費 NT$ {{ monthly_fee }}</div>
  </div>
  {% endif %}
</div>

<div class="sub-title">本次委任規劃項目</div>
<table class="table-navy avoid-break">
  <thead><tr><th style="width:18mm">條次</th><th>規劃項目</th><th style="width:25mm">狀態</th></tr></thead>
  <tbody>
    <tr><td class="gold">第壹條</td><td class="left">年度財務顧問服務（稅務規劃、設立、融資、財務室）</td><td>委任中</td></tr>
    <tr><td class="gold">第貳條</td><td class="left">年度財務顧問費支付</td><td>委任中</td></tr>
    <tr><td class="gold">第參條</td><td class="left">保密條款</td><td>適用</td></tr>
  </tbody>
</table>
</div>
<div class="page-break"></div>

<!-- 第壹條細項 -->
<div style="page:content">
<div class="section avoid-break">
  <div class="section-eyebrow">ARTICLE 1　｜　第 壹 條</div>
  <div class="section-title">年度財務顧問服務內容</div>
  <hr class="section-rule">
</div>

<div class="sub-title">A　稅務最適化佈局與風險管理</div>
<p>提供從企業營運、個人資產到家族傳承的全方位稅務優化方案。服務內容包含法人與個人的稅務規劃與優化、處理未稅資產與金流合規問題，並透過完整的節稅解決方案，目標最大化合法節稅空間並有效規避稅務風險。</p>

<div class="sub-title">B　企業營運健檢與商業模式優化</div>
<p>從企業主角度出發，提供專業的商業與營運建議。透過深入分析客製化財務報表，協助企業進行成本管理、優化進銷存、找出提升利潤的空間，並設計適合企業現況的商業模式。</p>

{% if need_setup %}
<div class="sub-title">C　設立有限公司（建置流程時程 15~30 天）</div>
<p>所有營業收入轉由新設「有限公司」開發票入帳，建立正式法人架構，強化融資可信度。</p>
<table class="table-navy avoid-break">
  <thead>
    <tr><th style="width:22mm">步驟</th><th>項目</th><th style="width:28mm">預計執行日期</th><th>備註</th><th style="width:16mm">狀態</th></tr>
  </thead>
  <tbody>
    {{ steps_rows }}
  </tbody>
</table>
{% endif %}
</div>
<div class="page-break"></div>

<div style="page:content">
{% if need_tax %}
<div class="sub-title">D　{{ tax_year }} 年度進銷項稅務優化</div>
<ul class="bullet-list">
  <li>導入行業別與上下游廠商架構，合理提高成本、降低淨利，壓低營業所得稅</li>
  <li>利用查帳申報營業所得稅</li>
  <li>利用存貨調整與進項發票控制毛利率</li>
</ul>
<div class="notice avoid-break">
  收費標準：依乙方協助之進銷項額度收取服務費 <strong>{{ tax_fee_rate }}</strong>
</div>
{% endif %}

{% if need_loan %}
<div class="sub-title">E　啟動銀行授信與融資規劃</div>
<ul class="bullet-list">
  <li>尋找銀行可認列的報表、營收結構，取得授信額度</li>
  <li>協助設計「報表＋融資」的可持續模型</li>
  <li>新設有限公司完成 3~4 期申報後，預計申請總營收 8 成融資額度</li>
</ul>
<table class="table-navy avoid-break">
  <thead><tr><th>項次</th><th>貸款類型</th><th>參考利率</th><th>融資目標金額</th></tr></thead>
  <tbody>
    <tr><td>1</td><td>青創貸款</td><td>{{ qing_rate }}</td><td class="gold">最高 {{ qing_amount }} 萬元</td></tr>
    <tr><td>2</td><td>企業貸款</td><td>{{ corp_rate }}</td><td class="gold">{{ corp_amount }} 萬元</td></tr>
  </tbody>
</table>
<div class="sub-title" style="margin-top:4mm">※ 青創企貸作業流程</div>
<div class="flow-steps avoid-break">
  <div class="flow-step">申請送件</div><div class="flow-arrow">›</div>
  <div class="flow-step">初審</div><div class="flow-arrow">›</div>
  <div class="flow-step">授信審查</div><div class="flow-arrow">›</div>
  <div class="flow-step">擔保品設定</div><div class="flow-arrow">›</div>
  <div class="flow-step">簽約對保</div><div class="flow-arrow">›</div>
  <div class="flow-step">撥款</div>
</div>
<div class="notice">融資服務費：以最終核准貸款額度之 <strong>{{ loan_fee_rate }}</strong> 為服務報酬，於核准撥款後收取</div>
{% endif %}

{% if need_office %}
<div class="sub-title">F　外聘財務室服務</div>
<ul class="bullet-list">
  <li>財務秘書支援：日常記帳、收支處理、營業所得稅申報等行政業務</li>
  <li>協助企業建立完整帳務 SOP 與金流管理機制</li>
  <li>定期財務報表編製與分析建議</li>
</ul>
<div class="notice">外帳基本服務月費：新台幣 <strong>{{ monthly_fee }}</strong> 元 / 月</div>
{% endif %}

{% if need_bank %}
<div class="sub-title">G　銀行開戶與金流結構規劃</div>
<p>建立完整金流作業 SOP，協助企業梳理資金流向與交易邏輯，並依據不同金融機構之審核偏好，進行往來銀行配置與開戶規劃，同時透過多帳戶分工強化金流透明度，為後續融資審核奠定基礎。</p>
{% endif %}
</div>
<div class="page-break"></div>

<!-- 報價 -->
<div style="page:content">
<div class="sub-title">服務報價一覽表</div>
<table class="table-navy avoid-break">
  <thead>
    <tr><th style="width:14mm">項次</th><th>服務項目</th><th style="width:36mm">金額</th><th>付款日期／條件</th></tr>
  </thead>
  <tbody>
    {{ pricing_rows }}
  </tbody>
</table>

<!-- 第貳條：顧問費 -->
<div class="section avoid-break" style="margin-top:7mm">
  <div class="section-eyebrow">ARTICLE 2　｜　第 貳 條</div>
  <div class="section-title">年度財務顧問費支付</div>
  <hr class="section-rule">
</div>
<p>雙方約定本案之服務報酬，甲方同意依服務報價一覽表所列金額與時程完成支付。</p>
<div class="sub-title">匯款資訊</div>
<table class="table-info avoid-break" style="width:80%">
  <tr><td class="info-label">銀行</td><td>國泰世華商業銀行 建成分行</td></tr>
  <tr><td class="info-label">戶名</td><td>昱成資產管理顧問有限公司</td></tr>
  <tr><td class="info-label">帳號</td><td>031-03-5012004</td></tr>
</table>

<!-- 第參條：保密 -->
<div class="section avoid-break" style="margin-top:6mm">
  <div class="section-eyebrow">ARTICLE 3　｜　第 參 條</div>
  <div class="section-title">保密條款</div>
  <hr class="section-rule">
</div>
<p class="legal">甲乙雙方對於因履行本合約而知悉或持有之他方任何資訊，均應負保密義務，非經他方書面同意，不得向任何第三人揭露或用於本合約以外之目的。此保密義務於本合約終止或屆滿後仍然有效。</p>

<!-- 第肆條：其他 -->
<div class="section avoid-break" style="margin-top:5mm">
  <div class="section-eyebrow">ARTICLE 4　｜　第 肆 條</div>
  <div class="section-title">其他條款</div>
  <hr class="section-rule">
</div>
<p class="legal">（一）乙方依本契約所為之著作及相關智慧財產權，均歸屬乙方所有，非經乙方書面同意，不得任意使用。</p>
<p class="legal">（二）本契約若有未盡事宜，應由雙方另以書面議定並依相關法令規定辦理；就本契約之修改或增訂，需經雙方當事人簽署後始生效力。</p>
<p class="legal">（三）若本契約內容之一部執行無效，不影響本約其他條件之履行時，其他法律行為，仍為有效。</p>
</div>
<div class="page-break"></div>

<!-- 簽署頁 -->
<div style="page:content">
<div class="section avoid-break">
  <div class="section-eyebrow">SIGNATURE PAGE</div>
  <div class="section-title">合約簽署頁</div>
  <hr class="section-rule">
</div>
<p>立合約書人茲同意並確認上述各條款，於中華民國 {{ year }} 年 {{ month }} 月 {{ day }} 日簽署。</p>

<div class="sign-grid avoid-break">
  <div class="sign-card party-a">
    <div class="sign-card-header">甲　方（委任人）</div>
    <div class="sign-row"><div class="sign-label">公司名稱</div><div class="sign-value">{{ company_name }}</div></div>
    <div class="sign-row"><div class="sign-label">負責人</div><div class="sign-value">{{ rep_name }}</div></div>
    <div class="sign-row"><div class="sign-label">統一編號</div><div class="sign-value">{{ company_tax }}</div></div>
    <div class="sign-row"><div class="sign-label">地址</div><div class="sign-value">{{ company_addr }}</div></div>
    <div class="sign-row"><div class="sign-label">電話</div><div class="sign-value">{{ company_phone }}</div></div>
    <div class="sign-row"><div class="sign-label">Email</div><div class="sign-value">{{ company_email }}</div></div>
    <div class="sign-row"><div class="sign-label">簽章</div><div class="sign-value" style="height:14mm"></div></div>
    <div class="sign-row"><div class="sign-label">日期</div><div class="sign-value">中華民國 {{ year }} 年　　月　　日</div></div>
  </div>
  <div class="sign-card party-b">
    <div class="sign-card-header">乙　方（受任人）</div>
    <div class="sign-row"><div class="sign-label">公司名稱</div><div class="sign-value">昱成資產管理顧問有限公司</div></div>
    <div class="sign-row"><div class="sign-label">代表人</div><div class="sign-value">吳冠緯</div></div>
    <div class="sign-row"><div class="sign-label">統一編號</div><div class="sign-value">00002952</div></div>
    <div class="sign-row"><div class="sign-label">地址</div><div class="sign-value">114061 台北市內湖區文湖街82號2樓</div></div>
    <div class="sign-row"><div class="sign-label">電話</div><div class="sign-value">02-2657-9693</div></div>
    <div class="sign-row"><div class="sign-label">簽章</div><div class="sign-value" style="height:14mm"></div></div>
    <div class="sign-row"><div class="sign-label">日期</div><div class="sign-value">中華民國 {{ year }} 年　　月　　日</div></div>
  </div>
</div>

<table class="sign-witnesses avoid-break" style="margin-top:5mm">
  <thead><tr><th>執行專案顧問　簽章</th><th>客戶關係經理　簽章</th></tr></thead>
  <tbody>
    <tr><td style="height:14mm">{{ advisor }}</td><td>{{ crm }}</td></tr>
  </tbody>
</table>
</div>

""" + BACK_COVER_HTML + """

</body>
</html>
"""


# ══════════════════════════════════════════════════════════
# 法人版：設立步驟 & 報價表 HTML 生成
# ══════════════════════════════════════════════════════════
STEP_KEYS = [
    '步驟：設立營業項目（日期）', '步驟：公司名稱確認（日期）',
    '步驟：預查核准（日期）',     '步驟：開設銀行籌備戶（日期）',
    '步驟：營業地址登記（日期）', '步驟：資本額匯入（日期）',
    '步驟：市政府設立申請（日期）', '步驟：國稅局登記（日期）',
    '步驟：負責人國稅局簽名（日期）', '步驟：購票卡申請（日期）',
    '步驟：發票購買（日期）',     '步驟：銀行轉正式戶（日期）',
]
STEP_NAMES = [
    '設立營業項目', '公司名稱確認', '預查核准', '開設銀行籌備戶',
    '營業地址登記（商辦 NT$2,000/月）', '資本額匯入籌備戶', '市政府設立申請',
    '國稅局登記', '負責人國稅局簽名', '購票卡申請', '發票購買', '銀行轉正式戶',
]
STEP_NOTES = [
    '確認所有營業項目', '公司名稱預查', '費用 NT$9,000~12,000（一次性）',
    '籌備戶審核 3~4 天', '登記於商辦', '由股東匯款至籌備戶',
    '提供相關文件', '提供相關文件', '', '', '', '',
]

def make_steps_html(form_data: dict) -> str:
    rows = ""
    for i, (key, name, note) in enumerate(zip(STEP_KEYS, STEP_NAMES, STEP_NOTES)):
        date = form_data.get(key, "").strip()
        status = "完成" if date else "待定"
        tag_color = "#C4A96A" if date else "#7A9E96"
        rows += f"""<tr>
          <td>步驟 {i+1:02d}</td>
          <td class="left">{name}</td>
          <td>{date or "—"}</td>
          <td class="left" style="font-size:8pt;color:#7A8C86">{note}</td>
          <td><span style="color:{tag_color};font-weight:700">{status}</span></td>
        </tr>"""
    return rows

def make_pricing_html(form_data: dict) -> str:
    rows = ""
    deposit       = form_data.get('年度財務顧問費-訂金（元）', '').strip()
    deposit_date  = form_data.get('訂金付款日期', '').strip()
    balance       = form_data.get('年度財務顧問費-尾款（元）', '').strip()
    balance_cond  = form_data.get('尾款付款條件', '銀行帳戶完成開立後1個工作天匯款').strip()
    monthly       = form_data.get('外帳基本服務月費（元）', '').strip()
    months_count  = form_data.get('服務月數', '12').strip()
    start_month   = form_data.get('服務起始月份', '').strip()
    account_fee   = form_data.get('帳管費月費（元）', '').strip()
    account_start = form_data.get('帳管費起始月份', '').strip()
    account_months= form_data.get('帳管費月數', '12').strip()

    if deposit:
        rows += f"<tr><td>（一）</td><td class='left'>年度財務顧問服務—訂金</td><td class='gold'>NT$ {deposit}</td><td class='left'>{deposit_date}</td></tr>"
    if balance:
        rows += f"<tr><td>（二）</td><td class='left'>年度財務顧問服務—尾款</td><td class='gold'>NT$ {balance}</td><td class='left'>{balance_cond}</td></tr>"

    if monthly and start_month:
        try:
            m_count = int(re.search(r'(\d+)', months_count).group(1)) if re.search(r'(\d+)', months_count) else 12
            m2 = re.search(r'(\d+)[年/](\d+)', start_month)
            if m2:
                yr, mo = int(m2.group(1)), int(m2.group(2))
                for i in range(m_count):
                    cur_mo = ((mo - 1 + i) % 12) + 1
                    cur_yr = yr + (mo - 1 + i) // 12
                    rows += f"<tr><td>（{i+3}）</td><td class='left'>外帳服務月費（{cur_yr}/{cur_mo:02d}）</td><td class='gold'>NT$ {monthly}</td><td class='left'>每月月初3號</td></tr>"
            else:
                rows += f"<tr><td>（三）</td><td class='left'>外帳服務月費</td><td class='gold'>NT$ {monthly}</td><td class='left'>每月月初3號</td></tr>"
        except Exception:
            rows += f"<tr><td>（三）</td><td class='left'>外帳服務月費</td><td class='gold'>NT$ {monthly}</td><td class='left'>每月月初3號</td></tr>"
    elif monthly:
        rows += f"<tr><td>（三）</td><td class='left'>外帳服務月費</td><td class='gold'>NT$ {monthly}</td><td class='left'>每月月初3號</td></tr>"

    if account_fee:
        detail = f"自 {account_start} 起，共 {account_months} 個月" if account_start else f"共 {account_months} 個月"
        rows += f"<tr><td>（帳管）</td><td class='left'>銀行開戶帳管服務月費</td><td class='gold'>NT$ {account_fee}</td><td class='left'>{detail}</td></tr>"

    return rows or "<tr><td colspan='4' style='text-align:center;color:#999'>（依實際服務項目另行報價）</td></tr>"


# ══════════════════════════════════════════════════════════
# Web UI — 共用樣式
# ══════════════════════════════════════════════════════════
WEB_CSS = """
<style>
  :root {
    --navy-dark: #152C28;
    --navy:      #1E3632;
    --navy-mid:  #2C4A45;
    --gold:      #C4A96A;
    --gold-light:#D4BC84;
    --bg-light:  #F4F8F7;
    --divider:   #C8D8D4;
    --text-dark: #1A2520;
    --text-mid:  #4A5850;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: "PingFang TC", "Microsoft JhengHei", "Noto Sans TC", sans-serif;
    color: var(--text-dark);
    background: var(--bg-light);
    min-height: 100vh;
  }
  /* ── LANDING ── */
  .landing {
    background: var(--navy-dark);
    min-height: 100vh;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    padding: 40px 24px;
    text-align: center;
  }
  .landing-logo { max-height: 90px; margin-bottom: 28px; }
  .landing-en { font-size: 28px; font-weight: 900; color: var(--gold); letter-spacing: 6px; margin-bottom: 6px; }
  .landing-cn { font-size: 16px; color: rgba(255,255,255,0.7); letter-spacing: 3px; margin-bottom: 4px; }
  .landing-sub { font-size: 12px; color: rgba(255,255,255,0.35); letter-spacing: 1px; margin-bottom: 48px; }
  .landing-gold-rule { width: 48px; height: 2px; background: var(--gold); margin: 0 auto 32px; }
  .landing-title { font-size: 18px; color: rgba(255,255,255,0.6); letter-spacing: 2px; margin-bottom: 40px; }
  .btn-row { display: flex; gap: 20px; flex-wrap: wrap; justify-content: center; }
  .btn-main {
    display: inline-block;
    background: var(--gold);
    color: var(--navy-dark);
    font-size: 18px;
    font-weight: 700;
    letter-spacing: 3px;
    padding: 18px 48px;
    border-radius: 4px;
    text-decoration: none;
    border: 2px solid var(--gold);
    transition: background 0.2s, color 0.2s;
    min-width: 200px;
  }
  .btn-main:hover { background: transparent; color: var(--gold); }
  .btn-outline {
    display: inline-block;
    background: transparent;
    color: var(--gold);
    font-size: 18px;
    font-weight: 700;
    letter-spacing: 3px;
    padding: 18px 48px;
    border-radius: 4px;
    text-decoration: none;
    border: 2px solid var(--gold);
    transition: background 0.2s, color 0.2s;
    min-width: 200px;
  }
  .btn-outline:hover { background: var(--gold); color: var(--navy-dark); }
  .landing-footer { margin-top: 60px; font-size: 12px; color: rgba(255,255,255,0.2); letter-spacing: 0.5px; }

  /* ── FORM PAGE ── */
  .form-header {
    background: var(--navy);
    padding: 20px 32px;
    display: flex;
    align-items: center;
    gap: 16px;
    border-bottom: 2px solid var(--gold);
  }
  .form-header img { height: 48px; }
  .form-header-text h1 { font-size: 18px; font-weight: 900; color: var(--gold); letter-spacing: 2px; }
  .form-header-text p  { font-size: 12px; color: rgba(255,255,255,0.5); margin-top: 2px; }

  .form-container { max-width: 860px; margin: 40px auto; padding: 0 24px 60px; }

  .form-section {
    background: #fff;
    border-radius: 8px;
    margin-bottom: 24px;
    overflow: hidden;
    box-shadow: 0 1px 4px rgba(0,0,0,0.06);
  }
  .section-header {
    background: var(--navy);
    color: #fff;
    padding: 14px 24px;
    font-size: 15px;
    font-weight: 700;
    letter-spacing: 1px;
    border-left: 4px solid var(--gold);
  }
  .section-body { padding: 24px; }

  .field-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
  .field-grid.three { grid-template-columns: 1fr 1fr 1fr; }
  .field-grid.one   { grid-template-columns: 1fr; }

  .field-group { display: flex; flex-direction: column; gap: 6px; }
  .field-group label {
    font-size: 13px;
    font-weight: 600;
    color: var(--text-mid);
  }
  .field-group label .req { color: #c0392b; margin-left: 2px; }
  .field-group input,
  .field-group select,
  .field-group textarea {
    border: 1.5px solid var(--divider);
    border-radius: 4px;
    padding: 10px 12px;
    font-size: 14px;
    color: var(--text-dark);
    background: #fff;
    transition: border-color 0.2s;
    width: 100%;
  }
  .field-group input:focus,
  .field-group select:focus,
  .field-group textarea:focus {
    outline: none;
    border-color: var(--gold);
    box-shadow: 0 0 0 3px rgba(196,169,106,0.15);
  }
  .field-group input::placeholder { color: #aaa; }

  .checkbox-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
  .checkbox-item { display: flex; align-items: center; gap: 10px; cursor: pointer; }
  .checkbox-item input[type="checkbox"] {
    width: 18px; height: 18px;
    accent-color: var(--gold);
    cursor: pointer;
    flex-shrink: 0;
  }
  .checkbox-item span { font-size: 14px; color: var(--text-dark); }

  .collapsible { display: none; }
  .collapsible.active { display: block; }

  .btn-submit {
    display: block;
    width: 100%;
    padding: 18px;
    background: var(--gold);
    color: var(--navy-dark);
    font-size: 18px;
    font-weight: 700;
    letter-spacing: 3px;
    border: none;
    border-radius: 6px;
    cursor: pointer;
    margin-top: 8px;
    transition: opacity 0.2s;
  }
  .btn-submit:hover { opacity: 0.88; }
  .btn-submit:active { opacity: 0.75; }

  .report-actions {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 16px;
    margin-top: 8px;
  }
  .report-actions .btn-submit { margin: 0; }
  .report-actions .btn-corporate {
    background: var(--navy);
    color: #fff;
    border: 2px solid var(--gold);
  }
  .form-intro {
    background: #fff;
    border: 1px solid var(--divider);
    border-left: 4px solid var(--gold);
    border-radius: 6px;
    padding: 16px 18px;
    margin-bottom: 24px;
    color: var(--text-mid);
    font-size: 13px;
    line-height: 1.8;
  }
  .optional-note { font-size: 12px; color: #777; margin-bottom: 16px; }

  .back-link {
    display: inline-block;
    margin-bottom: 20px;
    color: var(--gold);
    text-decoration: none;
    font-size: 14px;
    font-weight: 600;
  }
  .back-link:hover { text-decoration: underline; }

  .note { font-size: 12px; color: #888; margin-top: 4px; }

  @media (max-width: 640px) {
    .field-grid { grid-template-columns: 1fr; }
    .field-grid.three { grid-template-columns: 1fr; }
    .checkbox-grid { grid-template-columns: 1fr; }
    .btn-row { flex-direction: column; align-items: center; }
    .report-actions { grid-template-columns: 1fr; }
  }
</style>
"""


# ══════════════════════════════════════════════════════════
# 首頁
# ══════════════════════════════════════════════════════════
LANDING_HTML = """<!DOCTYPE html>
<html lang="zh-TW">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>昱成資產管理顧問｜報告書產生系統</title>
""" + WEB_CSS + """
</head>
<body>
<div class="landing">
  <img class="landing-logo" src="/logo" alt="昱成 Logo">
  <div class="landing-en">YU CHENG</div>
  <div class="landing-cn">昱 成 資 產 管 理 顧 問 有 限 公 司</div>
  <div class="landing-sub">Asset Management Consultants</div>
  <div class="landing-gold-rule"></div>
  <div class="landing-title">綜合版客戶資料輸入</div>
  <div class="btn-row">
    <a href="/綜合版" class="btn-main">開始填寫綜合版</a>
  </div>
  <div style="margin-top:22px;font-size:13px;color:rgba(255,255,255,0.45);line-height:1.8">
    客戶資料只需填寫一次，完成後可分別下載<br>自然人財務規劃報告書與法人財務顧問報告書
  </div>
  <div class="landing-footer">
    114061 台北市內湖區文湖街82號2樓　｜　02-2657-9693　｜　wealth@yuchengpro.com
  </div>
</div>
</body>
</html>
"""

# ══════════════════════════════════════════════════════════
# 自然人版 表單頁
# ══════════════════════════════════════════════════════════
NATURAL_FORM_HTML = """<!DOCTYPE html>
<html lang="zh-TW">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>自然人版｜昱成報告書系統</title>
""" + WEB_CSS + """
</head>
<body>
<div class="form-header">
  <img src="/logo" alt="昱成 Logo">
  <div class="form-header-text">
    <h1>自然人財務規劃報告書</h1>
    <p>填寫完成後點擊「產生 PDF 報告書」自動下載</p>
  </div>
</div>

<div class="form-container">
  <a href="/" class="back-link">← 返回首頁</a>
  <form method="POST" action="/generate/自然人">

    <!-- 基本資料 -->
    <div class="form-section">
      <div class="section-header">基本資料</div>
      <div class="section-body">
        <div class="field-grid">
          <div class="field-group">
            <label>客戶姓名<span class="req">*</span></label>
            <input type="text" name="客戶姓名" placeholder="例：陳大明" required>
          </div>
          <div class="field-group">
            <label>執行專案顧問<span class="req">*</span></label>
            <input type="text" name="執行專案顧問" placeholder="顧問姓名" required>
          </div>
          <div class="field-group">
            <label>合約年份（民國）<span class="req">*</span></label>
            <input type="text" name="合約年份（民國）" placeholder="例：114" required>
          </div>
          <div class="field-group">
            <label>合約月份<span class="req">*</span></label>
            <input type="text" name="合約月份" placeholder="例：06" required>
          </div>
          <div class="field-group">
            <label>合約日期<span class="req">*</span></label>
            <input type="text" name="合約日期" placeholder="例：15" required>
          </div>
        </div>
      </div>
    </div>

    <!-- 不動產增貸 -->
    <div class="form-section">
      <div class="section-header">不動產增貸</div>
      <div class="section-body">
        <div class="field-grid one" style="margin-bottom:16px">
          <div class="field-group">
            <label>不動產地址<span class="req">*</span></label>
            <input type="text" name="不動產地址" placeholder="完整地址" required>
          </div>
        </div>
        <div class="field-grid three">
          <div class="field-group">
            <label>預估不動產淨值（萬元）<span class="req">*</span></label>
            <input type="text" name="預估不動產淨值（萬元）" placeholder="例：1,500" required>
          </div>
          <div class="field-group">
            <label>預估最高可貸額度（萬元）<span class="req">*</span></label>
            <input type="text" name="預估最高可貸額度（萬元）" placeholder="例：1,200" required>
          </div>
          <div class="field-group">
            <label>裝潢貸款額度（萬元）</label>
            <input type="text" name="裝潢貸款額度（萬元）" placeholder="例：100">
          </div>
          <div class="field-group">
            <label>合計核貸額度（萬元）<span class="req">*</span></label>
            <input type="text" name="合計核貸額度（萬元）" placeholder="例：1,300" required>
          </div>
          <div class="field-group">
            <label>現有房貸餘額（萬元）<span class="req">*</span></label>
            <input type="text" name="現有房貸餘額（萬元）" placeholder="例：300" required>
          </div>
          <div class="field-group">
            <label>預估可運用資金（萬元）<span class="req">*</span></label>
            <input type="text" name="預估可運用資金（萬元）" placeholder="例：1,000" required>
          </div>
        </div>
      </div>
    </div>

    <!-- 月還款試算 -->
    <div class="form-section">
      <div class="section-header">月還款試算</div>
      <div class="section-body">
        <div class="field-grid">
          <div class="field-group">
            <label>房貸月還款（寬限期內，元）<span class="req">*</span></label>
            <input type="text" name="房貸月還款（寬限期內，元）" placeholder="例：22,400" required>
          </div>
          <div class="field-group">
            <label>裝潢貸月還款（元）</label>
            <input type="text" name="裝潢貸月還款（元）" placeholder="例：7,600">
          </div>
          <div class="field-group">
            <label>總月付（寬限期內，元）<span class="req">*</span></label>
            <input type="text" name="總月付（寬限期內，元）" placeholder="例：30,000" required>
          </div>
          <div class="field-group">
            <label>房貸月還款（寬限期後，元）<span class="req">*</span></label>
            <input type="text" name="房貸月還款（寬限期後，元）" placeholder="例：52,300" required>
          </div>
          <div class="field-group">
            <label>總月付（寬限期後，元）<span class="req">*</span></label>
            <input type="text" name="總月付（寬限期後，元）" placeholder="例：59,900" required>
          </div>
        </div>
      </div>
    </div>

    <!-- 保單現金流 -->
    <div class="form-section">
      <div class="section-header">保單現金流</div>
      <div class="section-body">
        <div class="field-grid">
          <div class="field-group">
            <label>規劃投資金額（萬元）<span class="req">*</span></label>
            <input type="text" name="規劃投資金額（萬元）" placeholder="例：500" required>
          </div>
          <div class="field-group">
            <label>年配息金額（一次配，萬元）</label>
            <input type="text" name="年配息金額（一次配，萬元）" placeholder="例：47.5">
          </div>
          <div class="field-group">
            <label>年配息金額（二次配，萬元）</label>
            <input type="text" name="年配息金額（二次配，萬元）" placeholder="例：23.75">
          </div>
          <div class="field-group">
            <label>每月正向現金流（寬限期內）<span class="req">*</span></label>
            <input type="text" name="每月正向現金流（寬限期內）" placeholder="例：+$9,583" required>
          </div>
          <div class="field-group">
            <label>每月正向現金流（寬限期後）<span class="req">*</span></label>
            <input type="text" name="每月正向現金流（寬限期後）" placeholder="例：-$19,983" required>
          </div>
        </div>
      </div>
    </div>

    <!-- 其他 -->
    <div class="form-section">
      <div class="section-header">其他</div>
      <div class="section-body">
        <div class="field-grid">
          <div class="field-group">
            <label>身故壽險保底金額（萬元）</label>
            <input type="text" name="身故壽險保底金額（萬元）" placeholder="例：1,200">
          </div>
          <div class="field-group">
            <label>年度財務顧問費（元）<span class="req">*</span></label>
            <input type="text" name="年度財務顧問費（元）" placeholder="例：60,000" required>
          </div>
        </div>
      </div>
    </div>

    <button type="submit" class="btn-submit">產生 PDF 報告書並下載</button>
  </form>
</div>
</body>
</html>
"""

# ══════════════════════════════════════════════════════════
# 法人版 表單頁
# ══════════════════════════════════════════════════════════
CORPORATE_FORM_HTML = """<!DOCTYPE html>
<html lang="zh-TW">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>法人版｜昱成報告書系統</title>
""" + WEB_CSS + """
<style>
  .step-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
  @media (max-width: 640px) { .step-grid { grid-template-columns: 1fr; } }
</style>
</head>
<body>
<div class="form-header">
  <img src="/logo" alt="昱成 Logo">
  <div class="form-header-text">
    <h1>法人財務顧問報告書</h1>
    <p>填寫完成後點擊「產生 PDF 報告書」自動下載</p>
  </div>
</div>

<div class="form-container">
  <a href="/" class="back-link">← 返回首頁</a>
  <form method="POST" action="/generate/法人">

    <!-- 基本資料 -->
    <div class="form-section">
      <div class="section-header">基本資料</div>
      <div class="section-body">
        <div class="field-grid">
          <div class="field-group">
            <label>公司名稱（委託方）<span class="req">*</span></label>
            <input type="text" name="公司名稱（委託方）" placeholder="例：昱成股份有限公司" required>
          </div>
          <div class="field-group">
            <label>負責人姓名<span class="req">*</span></label>
            <input type="text" name="負責人姓名" placeholder="例：王大明" required>
          </div>
          <div class="field-group">
            <label>公司統一編號<span class="req">*</span></label>
            <input type="text" name="公司統一編號" placeholder="例：12345678" required>
          </div>
          <div class="field-group">
            <label>聯絡電話<span class="req">*</span></label>
            <input type="text" name="聯絡電話" placeholder="例：0912-345-678" required>
          </div>
          <div class="field-group">
            <label>聯絡 Email</label>
            <input type="email" name="聯絡Email" placeholder="例：info@company.com">
          </div>
          <div class="field-group">
            <label>執行專案顧問<span class="req">*</span></label>
            <input type="text" name="執行專案顧問" placeholder="顧問姓名" required>
          </div>
          <div class="field-group">
            <label>客戶關係經理</label>
            <input type="text" name="客戶關係經理" placeholder="選填">
          </div>
        </div>
        <div class="field-grid one" style="margin-top:16px">
          <div class="field-group">
            <label>公司地址<span class="req">*</span></label>
            <input type="text" name="公司地址" placeholder="完整地址" required>
          </div>
        </div>
      </div>
    </div>

    <!-- 服務範圍 -->
    <div class="form-section">
      <div class="section-header">服務範圍</div>
      <div class="section-body">
        <div class="checkbox-grid">
          <label class="checkbox-item">
            <input type="checkbox" name="設立有限公司" value="✓" id="cb_setup">
            <span>設立有限公司</span>
          </label>
          <label class="checkbox-item">
            <input type="checkbox" name="稅務最適化規劃" value="✓" id="cb_tax">
            <span>稅務最適化規劃</span>
          </label>
          <label class="checkbox-item">
            <input type="checkbox" name="企業融資申請" value="✓" id="cb_loan">
            <span>企業融資申請</span>
          </label>
          <label class="checkbox-item">
            <input type="checkbox" name="外聘財務室服務" value="✓" id="cb_office">
            <span>外聘財務室服務</span>
          </label>
          <label class="checkbox-item">
            <input type="checkbox" name="銀行開戶與金流規劃" value="✓" id="cb_bank">
            <span>銀行開戶與金流規劃</span>
          </label>
        </div>
      </div>
    </div>

    <!-- 設立時程 (動態顯示) -->
    <div class="form-section collapsible" id="section_setup">
      <div class="section-header">設立時程</div>
      <div class="section-body">
        <p style="font-size:13px;color:#666;margin-bottom:16px">輸入各步驟預計執行日期（格式：114/07/01），未填寫顯示為「待定」</p>
        <div class="step-grid">
          <div class="field-group">
            <label>步驟1：設立營業項目</label>
            <input type="text" name="步驟：設立營業項目（日期）" placeholder="114/07/01">
          </div>
          <div class="field-group">
            <label>步驟2：公司名稱確認</label>
            <input type="text" name="步驟：公司名稱確認（日期）" placeholder="114/07/03">
          </div>
          <div class="field-group">
            <label>步驟3：預查核准</label>
            <input type="text" name="步驟：預查核准（日期）" placeholder="114/07/05">
          </div>
          <div class="field-group">
            <label>步驟4：開設銀行籌備戶</label>
            <input type="text" name="步驟：開設銀行籌備戶（日期）" placeholder="114/07/08">
          </div>
          <div class="field-group">
            <label>步驟5：營業地址登記</label>
            <input type="text" name="步驟：營業地址登記（日期）" placeholder="114/07/10">
          </div>
          <div class="field-group">
            <label>步驟6：資本額匯入</label>
            <input type="text" name="步驟：資本額匯入（日期）" placeholder="114/07/12">
          </div>
          <div class="field-group">
            <label>步驟7：市政府設立申請</label>
            <input type="text" name="步驟：市政府設立申請（日期）" placeholder="114/07/15">
          </div>
          <div class="field-group">
            <label>步驟8：國稅局登記</label>
            <input type="text" name="步驟：國稅局登記（日期）" placeholder="114/07/18">
          </div>
          <div class="field-group">
            <label>步驟9：負責人國稅局簽名</label>
            <input type="text" name="步驟：負責人國稅局簽名（日期）" placeholder="114/07/20">
          </div>
          <div class="field-group">
            <label>步驟10：購票卡申請</label>
            <input type="text" name="步驟：購票卡申請（日期）" placeholder="114/07/22">
          </div>
          <div class="field-group">
            <label>步驟11：發票購買</label>
            <input type="text" name="步驟：發票購買（日期）" placeholder="114/07/24">
          </div>
          <div class="field-group">
            <label>步驟12：銀行轉正式戶</label>
            <input type="text" name="步驟：銀行轉正式戶（日期）" placeholder="114/07/28">
          </div>
        </div>
      </div>
    </div>

    <!-- 稅務 (動態顯示) -->
    <div class="form-section collapsible" id="section_tax">
      <div class="section-header">稅務規劃</div>
      <div class="section-body">
        <div class="field-grid">
          <div class="field-group">
            <label>協助年度</label>
            <input type="text" name="協助年度" placeholder="例：115" value="">
          </div>
          <div class="field-group">
            <label>稅務服務費率</label>
            <input type="text" name="稅務服務費率" placeholder="預設：1~3%" value="1~3%">
          </div>
        </div>
      </div>
    </div>

    <!-- 融資 (動態顯示) -->
    <div class="form-section collapsible" id="section_loan">
      <div class="section-header">融資規劃</div>
      <div class="section-body">
        <div class="field-grid">
          <div class="field-group">
            <label>融資目標金額（萬元）</label>
            <input type="text" name="融資目標金額（萬元）" placeholder="例：1,100">
          </div>
          <div class="field-group">
            <label>青創貸款目標額度（萬元）</label>
            <input type="text" name="青創貸款目標額度（萬元）" placeholder="預設：600" value="600">
          </div>
          <div class="field-group">
            <label>青創參考利率</label>
            <input type="text" name="青創參考利率" placeholder="預設：2.295%" value="2.295%">
          </div>
          <div class="field-group">
            <label>企業貸款目標額度（萬元）</label>
            <input type="text" name="企業貸款目標額度（萬元）" placeholder="預設：500" value="500">
          </div>
          <div class="field-group">
            <label>企業貸款參考利率</label>
            <input type="text" name="企業貸款參考利率" placeholder="預設：2.2%～4%" value="2.2%～4%">
          </div>
          <div class="field-group">
            <label>融資服務費率（%）</label>
            <input type="text" name="融資服務費率（%）" placeholder="預設：2%" value="2%">
          </div>
        </div>
      </div>
    </div>

    <!-- 外聘財務室 (動態顯示) -->
    <div class="form-section collapsible" id="section_office">
      <div class="section-header">外聘財務室</div>
      <div class="section-body">
        <div class="field-grid">
          <div class="field-group">
            <label>外帳基本服務月費（元）</label>
            <input type="text" name="外帳基本服務月費（元）" placeholder="預設：25,000" value="25000">
          </div>
          <div class="field-group">
            <label>服務起始月份</label>
            <input type="text" name="服務起始月份" placeholder="例：114年7月 或 114/07">
          </div>
          <div class="field-group">
            <label>服務月數</label>
            <input type="text" name="服務月數" placeholder="預設：12" value="12">
          </div>
        </div>
      </div>
    </div>

    <!-- 報價 -->
    <div class="form-section">
      <div class="section-header">報價</div>
      <div class="section-body">
        <div class="field-grid">
          <div class="field-group">
            <label>年度財務顧問費—訂金（元）<span class="req">*</span></label>
            <input type="text" name="年度財務顧問費-訂金（元）" placeholder="例：30,000" required>
          </div>
          <div class="field-group">
            <label>訂金付款日期<span class="req">*</span></label>
            <input type="text" name="訂金付款日期" placeholder="例：114/07/10" required>
          </div>
          <div class="field-group">
            <label>年度財務顧問費—尾款（元）<span class="req">*</span></label>
            <input type="text" name="年度財務顧問費-尾款（元）" placeholder="例：30,000" required>
          </div>
          <div class="field-group">
            <label>尾款付款條件</label>
            <input type="text" name="尾款付款條件" value="銀行帳戶完成開立後1個工作天">
          </div>
        </div>
      </div>
    </div>

    <!-- 合約 -->
    <div class="form-section">
      <div class="section-header">合約日期</div>
      <div class="section-body">
        <div class="field-grid three">
          <div class="field-group">
            <label>合約年份（民國）<span class="req">*</span></label>
            <input type="text" name="合約年份（民國）" placeholder="例：114" required>
          </div>
          <div class="field-group">
            <label>合約月份<span class="req">*</span></label>
            <input type="text" name="合約月份" placeholder="例：07" required>
          </div>
          <div class="field-group">
            <label>合約日期<span class="req">*</span></label>
            <input type="text" name="合約日期" placeholder="例：01" required>
          </div>
        </div>
      </div>
    </div>

    <button type="submit" class="btn-submit">產生 PDF 報告書並下載</button>
  </form>
</div>

<script>
// 勾選服務範圍時顯示/隱藏對應欄位
function toggleSection(checkboxId, sectionId) {
  const cb = document.getElementById(checkboxId);
  const sec = document.getElementById(sectionId);
  if (!cb || !sec) return;
  function update() {
    sec.classList.toggle('active', cb.checked);
  }
  cb.addEventListener('change', update);
  update();
}
toggleSection('cb_setup',  'section_setup');
toggleSection('cb_tax',    'section_tax');
toggleSection('cb_loan',   'section_loan');
toggleSection('cb_office', 'section_office');
</script>
</body>
</html>
"""


# ══════════════════════════════════════════════════════════
# 綜合版表單：單一資料來源，產出自然人與法人兩份報告
# 欄位與「客戶資料輸入表_綜合版.xlsx」一致。
# ══════════════════════════════════════════════════════════
def form_field(label, name=None, placeholder='', default='', required=False, input_type='text', kind='input', field_id=''):
    return {
        'label': label,
        'name': name or label,
        'placeholder': placeholder,
        'default': default,
        'required': required,
        'input_type': input_type,
        'kind': kind,
        'id': field_id,
    }


COMPREHENSIVE_SECTIONS = [
    {
        'title': '一、個人基本資料',
        'note': '星號（＊）為必填欄位，將用於報告封面與合約簽署頁。',
        'fields': [
            form_field('姓名（委託人）', placeholder='例：王大明', required=True),
            form_field('身分證字號', placeholder='例：A123456789', required=True),
            form_field('戶籍地址', placeholder='完整戶籍地址', required=True),
            form_field('手機', placeholder='例：0912-345-678', required=True),
            form_field('聯絡 Email', name='聯絡Email', placeholder='例：info@email.com', input_type='email'),
            form_field('執行專案顧問', placeholder='顧問姓名', required=True),
            form_field('客戶關係經理', placeholder='選填'),
        ],
    },
    {
        'title': '二、法人資料',
        'note': '已有公司或本次要設立公司時填寫；若尚未成立，可先填預定公司名稱。',
        'fields': [
            form_field('公司名稱', placeholder='例：昱成股份有限公司'),
            form_field('公司統一編號', placeholder='例：12345678'),
            form_field('公司地址', placeholder='公司登記地址'),
            form_field('公司電話', placeholder='例：02-1234-5678'),
        ],
    },
    {
        'title': '三、服務範圍',
        'note': '請勾選本案需要的服務；未勾選的項目不會列為本次法人服務範圍。',
        'kind': 'checkboxes',
        'fields': [
            form_field('不動產增貸規劃', kind='checkbox', field_id='service_property'),
            form_field('保單現金流規劃', kind='checkbox', field_id='service_insurance'),
            form_field('設立有限公司', kind='checkbox', field_id='service_setup'),
            form_field('稅務最適化規劃', kind='checkbox', field_id='service_tax'),
            form_field('企業融資申請', kind='checkbox', field_id='service_loan'),
            form_field('外聘財務室服務', kind='checkbox', field_id='service_office'),
            form_field('銀行金流服務', kind='checkbox', field_id='service_cashflow'),
            form_field('銀行開戶服務', kind='checkbox', field_id='service_bank'),
        ],
    },
    {
        'title': '四、不動產增貸規劃',
        'note': '不需要此服務可整區留空。',
        'fields': [
            form_field('增貸標的不動產', placeholder='房屋完整地址'),
            form_field('預估不動產淨值（萬元）', placeholder='例：1,500'),
            form_field('最高可貸成數（成）', placeholder='例：8', default='8'),
            form_field('預估房貸額度（萬元）', placeholder='例：1,200'),
            form_field('寬限期', placeholder='例：3年', default='3年'),
            form_field('最長還款年限', placeholder='例：30年', default='30年'),
            form_field('房貸參考利率', placeholder='例：2.06%～2.3%', default='2.06%～2.3%'),
            form_field('裝潢貸款額度（萬元）', placeholder='例：100'),
            form_field('裝潢貸年限', placeholder='例：5年', default='5年'),
            form_field('裝潢貸參考利率', placeholder='例：3%～4%', default='3%～4%'),
            form_field('合計核貸額度（萬元）', placeholder='例：1,300'),
            form_field('現有房貸餘額（萬元）', placeholder='例：500'),
            form_field('預估可運用資金（萬元）', placeholder='例：800'),
            form_field('寬限期房貸月付（元）', placeholder='例：20,600'),
            form_field('還款期房貸月付（元）', placeholder='例：45,200'),
            form_field('裝潢貸月付（元）', placeholder='例：19,600'),
            form_field('寬限期每月合計（元）', placeholder='例：40,200'),
            form_field('還款期每月合計（元）', placeholder='例：64,800'),
        ],
    },
    {
        'title': '五、保單現金流規劃',
        'note': '不需要此服務可整區留空。',
        'fields': [
            form_field('規劃投資金額（萬元）', placeholder='例：500'),
            form_field('年配息率', placeholder='例：8%', default='8%'),
            form_field('年配息一次（萬元）', placeholder='例：40'),
            form_field('年配息兩次（萬元）', placeholder='例：20'),
            form_field('寬限期每月現金流（萬元）', placeholder='例：1.9'),
            form_field('還款期每月現金流（萬元）', placeholder='例：0.5'),
            form_field('壽險保障（萬元）', placeholder='例：1,200'),
        ],
    },
    {
        'title': '六、設立有限公司時程',
        'note': '不需要設立公司可整區留空；日期格式建議使用 YYYY/MM/DD。',
        'fields': [
            form_field('步驟：設立營業項目（日期）', placeholder='YYYY/MM/DD'),
            form_field('步驟：公司名稱確認（日期）', placeholder='YYYY/MM/DD'),
            form_field('步驟：預查核准（日期）', placeholder='YYYY/MM/DD'),
            form_field('步驟：開設銀行籌備戶（日期）', placeholder='YYYY/MM/DD'),
            form_field('步驟：營業地址登記（日期）', placeholder='YYYY/MM/DD'),
            form_field('步驟：資本額匯入（日期）', placeholder='YYYY/MM/DD'),
            form_field('步驟：市政府設立申請（日期）', placeholder='YYYY/MM/DD'),
            form_field('步驟：國稅局登記（日期）', placeholder='YYYY/MM/DD'),
            form_field('步驟：負責人國稅局簽名（日期）', placeholder='YYYY/MM/DD'),
            form_field('步驟：購票卡申請（日期）', placeholder='YYYY/MM/DD'),
            form_field('步驟：發票購買（日期）', placeholder='YYYY/MM/DD'),
            form_field('步驟：銀行轉正式戶（日期）', placeholder='YYYY/MM/DD'),
        ],
    },
    {
        'title': '七、法人財務規劃參數',
        'note': '請依已勾選的法人服務填寫相關欄位。',
        'fields': [
            form_field('協助年度', placeholder='例：116年', default='116年'),
            form_field('稅務服務費率', placeholder='例：1~3%', default='1~3%'),
            form_field('融資目標金額（萬元）', placeholder='例：1,200'),
            form_field('青創貸款目標額度（萬元）', placeholder='例：600', default='600'),
            form_field('青創參考利率', placeholder='例：2.295%', default='2.295%'),
            form_field('企業貸款目標額度（萬元）', placeholder='例：500', default='500'),
            form_field('企業貸款參考利率', placeholder='例：2.2%～4%', default='2.2%～4%'),
            form_field('融資服務費率（%）', placeholder='例：2%', default='2%'),
            form_field('外帳基本服務月費（元）', placeholder='例：25,000'),
            form_field('服務起始月份', placeholder='例：2026年4月'),
            form_field('服務月數', placeholder='例：12', default='12'),
            form_field('帳管費月費（元）', placeholder='例：5,000'),
            form_field('帳管費起始月份', placeholder='例：115年7月'),
            form_field('帳管費月數', placeholder='例：12', default='12'),
        ],
    },
    {
        'title': '八、服務報價',
        'note': '有個人服務請填自然人顧問費；有法人服務請填訂金與尾款。',
        'fields': [
            form_field('自然人年度顧問費（元）', placeholder='例：60,000'),
            form_field('自然人顧問費付款日期', placeholder='付款期限或條件', default='合約簽訂後3個工作日內'),
            form_field('年度財務顧問費-訂金（元）', placeholder='例：50,000'),
            form_field('訂金付款日期', placeholder='例：2026/03/23'),
            form_field('年度財務顧問費-尾款（元）', placeholder='例：150,000'),
            form_field('尾款付款條件', placeholder='付款條件', default='銀行帳戶完成開立後1個工作天匯款'),
        ],
    },
    {
        'title': '九、合約簽署資訊',
        'note': '請填民國年、月、日。',
        'fields': [
            form_field('合約年份（民國）', placeholder='例：115', required=True),
            form_field('合約月份', placeholder='例：6', required=True),
            form_field('合約日期', placeholder='例：1', required=True),
        ],
    },
]


COMPREHENSIVE_FORM_HTML = """<!DOCTYPE html>
<html lang="zh-TW">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>綜合版客戶資料｜昱成報告書系統</title>
""" + WEB_CSS + """
</head>
<body>
<div class="form-header">
  <img src="/logo" alt="昱成 Logo">
  <div class="form-header-text">
    <h1>綜合版客戶資料輸入</h1>
    <p>一份資料，同時產出自然人與法人兩種報告書</p>
  </div>
</div>

<div class="form-container">
  <a href="/" class="back-link">← 返回首頁</a>
  <div class="form-intro">
    <strong>填寫方式：</strong>星號（＊）為全案必填；其餘欄位依客戶需要的服務填寫即可。<br>
    填寫完成後，可在頁面最下方分別下載兩種 PDF，資料不會儲存在網站中。
  </div>
  <form method="POST" autocomplete="off">
    {% for section in sections %}
    <div class="form-section">
      <div class="section-header">{{ section.title }}</div>
      <div class="section-body">
        {% if section.note %}<div class="optional-note">{{ section.note }}</div>{% endif %}
        {% if section.kind == 'checkboxes' %}
        <div class="checkbox-grid">
          {% for field in section.fields %}
          <label class="checkbox-item" for="{{ field.id }}">
            <input type="checkbox" id="{{ field.id }}" name="{{ field.name }}" value="✓">
            <span>{{ field.label }}</span>
          </label>
          {% endfor %}
        </div>
        {% else %}
        <div class="field-grid">
          {% for field in section.fields %}
          <div class="field-group">
            <label>{{ field.label }}{% if field.required %}<span class="req">＊</span>{% endif %}</label>
            <input type="{{ field.input_type }}" name="{{ field.name }}"
                   placeholder="{{ field.placeholder }}" value="{{ field.default }}" {% if field.required %}required{% endif %}>
          </div>
          {% endfor %}
        </div>
        {% endif %}
      </div>
    </div>
    {% endfor %}

    <div class="form-intro">
      按下下載後會在新分頁產生 PDF。Render 免費主機產生一份報告約需 2～3 分鐘，處理期間請勿重複點擊。
    </div>
    <div class="report-actions">
      <button type="submit" class="btn-submit" formaction="/generate/自然人" formtarget="_blank">下載自然人報告書</button>
      <button type="submit" class="btn-submit btn-corporate" formaction="/generate/法人" formtarget="_blank">下載法人報告書</button>
    </div>
  </form>
</div>
</body>
</html>
"""


# ══════════════════════════════════════════════════════════
# 路由
# ══════════════════════════════════════════════════════════
@app.route('/')
def index():
    return render_template_string(LANDING_HTML)


@app.route('/自然人')
def form_natural():
    return redirect('/綜合版')


@app.route('/法人')
def form_corporate():
    return redirect('/綜合版')


@app.route('/綜合版')
def form_comprehensive():
    return render_template_string(COMPREHENSIVE_FORM_HTML, sections=COMPREHENSIVE_SECTIONS)


@app.route('/generate/自然人', methods=['POST'])
def generate_natural():
    f = request.form

    def fv(*keys, default='—'):
        for key in keys:
            value = f.get(key, '').strip()
            if value:
                return value
        return default

    def fv_with_unit(*keys, unit, default='—'):
        value = fv(*keys, default=default)
        return value if value == '—' or unit in value else f'{value} {unit}'

    tpl = Template(HTML_TEMPLATE_NATURAL)
    html = tpl.render(
        logo_gold      = LOGO_DATA_URI,
        client_name    = fv('姓名（委託人）', '客戶姓名', default='客戶'),
        client_id      = fv('身分證字號'),
        client_addr    = fv('戶籍地址'),
        client_phone   = fv('手機', '聯絡電話'),
        year           = fv('合約年份（民國）'),
        month          = fv('合約月份'),
        day            = fv('合約日期'),
        # 不動產
        property_addr  = fv('增貸標的不動產', '不動產地址'),
        net_value      = fv('預估不動產淨值（萬元）'),
        max_ltv        = fv_with_unit('最高可貸成數（成）', unit='成', default='8 成'),
        loan_amount    = fv('預估房貸額度（萬元）', '預估最高可貸額度（萬元）'),
        grace_period   = fv('寬限期', default='3 年'),
        max_term       = fv('最長還款年限', default='30 年'),
        mtg_rate       = fv('房貸參考利率', default='2.06%～2.3%'),
        reno_amount    = fv('裝潢貸款額度（萬元）', default='0'),
        reno_term      = fv('裝潢貸年限', default='5 年'),
        reno_rate      = fv('裝潢貸參考利率', default='3%～4%'),
        total_loan     = fv('合計核貸額度（萬元）'),
        existing_loan  = fv('現有房貸餘額（萬元）'),
        available_funds= fv('預估可運用資金（萬元）'),
        # 月還款
        mtg_grace      = fv('寬限期房貸月付（元）', '房貸月還款（寬限期內，元）'),
        reno_monthly   = fv('裝潢貸月付（元）', '裝潢貸月還款（元）', default='0'),
        total_grace    = fv('寬限期每月合計（元）', '總月付（寬限期內，元）'),
        mtg_full       = fv('還款期房貸月付（元）', '房貸月還款（寬限期後，元）'),
        total_full     = fv('還款期每月合計（元）', '總月付（寬限期後，元）'),
        # 現金流
        invest_amount  = fv('規劃投資金額（萬元）'),
        dividend_rate  = fv('年配息率', default='8%'),
        div_once       = fv('年配息一次（萬元）', '年配息金額（一次配，萬元）'),
        div_twice      = fv('年配息兩次（萬元）', '年配息金額（二次配，萬元）'),
        cashflow_grace = fv('寬限期每月現金流（萬元）', '每月正向現金流（寬限期內）'),
        cashflow_after = fv('還款期每月現金流（萬元）', '每月正向現金流（寬限期後）'),
        life_insure    = fv('壽險保障（萬元）', '身故壽險保底金額（萬元）'),
        # 費用
        annual_fee     = fv('自然人年度顧問費（元）', '年度財務顧問費（元）'),
        annual_fee_due = fv('自然人顧問費付款日期', default='合約簽訂後3個工作日內'),
        advisor        = fv('執行專案顧問'),
    )

    pdf_bytes = weasyprint.HTML(string=html).write_pdf()
    client_name = fv('姓名（委託人）', '客戶姓名', default='客戶')
    filename = f"{client_name}_財務規劃報告書.pdf"

    return send_file(
        io.BytesIO(pdf_bytes),
        mimetype='application/pdf',
        as_attachment=True,
        download_name=filename,
    )


@app.route('/generate/法人', methods=['POST'])
def generate_corporate():
    f = request.form
    form_data = {k: v for k, v in f.items()}

    def fv(*keys, default='—'):
        for key in keys:
            value = form_data.get(key, '').strip()
            if value:
                return value
        return default

    # 服務範圍 flags
    need_setup  = bool(f.get('設立有限公司'))
    need_tax    = bool(f.get('稅務最適化規劃'))
    need_loan   = bool(f.get('企業融資申請'))
    need_office = bool(f.get('外聘財務室服務'))
    need_bank_flow = bool(f.get('銀行金流服務'))
    need_bank_open = bool(f.get('銀行開戶服務'))
    need_bank   = need_bank_flow or need_bank_open or bool(f.get('銀行開戶與金流規劃'))

    scopes = []
    if need_setup:  scopes.append('設立有限公司')
    if need_tax:    scopes.append('稅務規劃')
    if need_loan:   scopes.append('企業融資')
    if need_office: scopes.append('外聘財務室')
    if need_bank_flow: scopes.append('銀行金流')
    if need_bank_open: scopes.append('銀行開戶')
    service_scope = '　×　'.join(scopes) if scopes else '財務顧問服務'

    steps_rows   = make_steps_html(form_data)
    pricing_rows = make_pricing_html(form_data)

    tpl = Template(HTML_TEMPLATE_CORPORATE)
    html = tpl.render(
        logo_gold     = LOGO_DATA_URI,
        company_name  = fv('公司名稱', '公司名稱（委託方）', default='公司名稱待確認'),
        rep_name      = fv('姓名（委託人）', '負責人姓名'),
        company_tax   = fv('公司統一編號'),
        company_addr  = fv('公司地址', '戶籍地址'),
        company_phone = fv('公司電話', '手機', '聯絡電話'),
        company_email = fv('聯絡Email', default=''),
        advisor       = fv('執行專案顧問'),
        crm           = fv('客戶關係經理', default=''),
        year          = fv('合約年份（民國）'),
        month         = fv('合約月份'),
        day           = fv('合約日期'),
        service_scope = service_scope,
        # flags
        need_setup    = need_setup,
        need_tax      = need_tax,
        need_loan     = need_loan,
        need_office   = need_office,
        need_bank     = need_bank,
        # financing
        loan_target   = fv('融資目標金額（萬元）', default='1,200'),
        qing_amount   = fv('青創貸款目標額度（萬元）', default='600'),
        qing_rate     = fv('青創參考利率', default='2.295%'),
        corp_amount   = fv('企業貸款目標額度（萬元）', default='500'),
        corp_rate     = fv('企業貸款參考利率', default='2.2%～4%'),
        loan_fee_rate = fv('融資服務費率（%）', default='2%'),
        # tax
        tax_year      = re.sub(r'年$', '', fv('協助年度', default='116年')),
        tax_fee_rate  = fv('稅務服務費率', default='1~3%'),
        # office
        monthly_fee   = fv('外帳基本服務月費（元）', default='25,000'),
        # dynamic tables
        steps_rows    = steps_rows,
        pricing_rows  = pricing_rows,
    )

    pdf_bytes = weasyprint.HTML(string=html).write_pdf()
    company = fv('公司名稱', '公司名稱（委託方）', default='法人客戶')
    filename = f"{company}_法人財務顧問報告書.pdf"

    return send_file(
        io.BytesIO(pdf_bytes),
        mimetype='application/pdf',
        as_attachment=True,
        download_name=filename,
    )


# ══════════════════════════════════════════════════════════
if __name__ == '__main__':
    app.run(debug=False, host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))
