import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scale_svg

OUT = r"C:\Users\Ankit\Pictures\Marico\docs\presentations"

CSS = r"""
:root{--ink:#0d1838;--ink2:#2a3656;--muted:#66728c;--line:#e2e7f1;--soft:#f4f7fc;--blue:#0b5fff;--blue2:#e8f0ff;--violet:#6a4dff;--teal:#0e9f8e;--teal2:#e3f6f3;--amber:#d97706;--amber2:#fff5e0;--green:#0f9d6b;--green2:#e2f6ee;--red:#dc2626}
*{box-sizing:border-box;margin:0;padding:0}
html,body{height:100%;background:#0a1124;font-family:"Segoe UI",system-ui,-apple-system,Arial,sans-serif;color:var(--ink);overflow:hidden;-webkit-print-color-adjust:exact;print-color-adjust:exact}
.stage{position:absolute;left:50%;top:50%;width:1280px;height:720px;transform-origin:center center}
.slide{position:absolute;inset:0;background:#fff;padding:40px 56px 56px;display:none;flex-direction:column;overflow:hidden}
.slide.on{display:flex}
.slide:not(.dark)::before{content:"";position:absolute;left:0;top:0;right:0;height:6px;background:linear-gradient(90deg,var(--blue),var(--violet))}
.kick{font-size:13px;font-weight:800;letter-spacing:.16em;text-transform:uppercase;color:var(--blue)}
h2{font-size:33px;line-height:1.12;letter-spacing:-.015em;margin:6px 0 18px}
.foot{position:absolute;left:56px;right:56px;bottom:18px;display:flex;justify-content:space-between;font-size:12.5px;color:var(--muted);border-top:1px solid var(--line);padding-top:9px}
.foot b{color:var(--ink2)}
.fill{flex:1;display:flex;flex-direction:column;justify-content:center;min-height:0}
.mono{font-family:Consolas,"Cascadia Mono","Courier New",monospace}
.pill{display:inline-block;font-size:11.5px;font-weight:800;letter-spacing:.04em;text-transform:uppercase;border-radius:999px;padding:3px 9px}
.p-built{background:var(--green2);color:#0a7a52}.p-mock{background:var(--blue2);color:var(--blue)}.p-prod{background:var(--amber2);color:#a15c07}

/* title slide */
.dark{background:radial-gradient(1200px 700px at 85% 20%,#1d3a8a 0%,#0e1a42 45%,#0a1230 100%);color:#fff}
.dark .kick{color:#8fb4ff}
.hero{display:grid;grid-template-columns:1.05fr .95fr;gap:44px;flex:1;align-items:center}
.hero h1{font-size:54px;line-height:1.04;letter-spacing:-.025em;margin:10px 0 16px}
.feat{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.feat>div{display:flex;gap:12px;align-items:flex-start;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.14);border-radius:14px;padding:12px 14px}
.feat .ico{width:40px;height:40px;border-radius:11px;flex:none;display:flex;align-items:center;justify-content:center;font-size:20px;background:linear-gradient(135deg,#0b5fff,#6a4dff)}
.feat b{display:block;font-size:16px;color:#fff;margin-bottom:2px}
.feat small{font-size:13.2px;color:#b9c6e6;line-height:1.35}
.sig{margin-top:22px;font-size:13.5px;color:#8fa2cc;letter-spacing:.02em}
.hero h1 span{color:#a7bfff}
.hero .tagline{font-size:23px;line-height:1.35;color:#d5def5;margin-bottom:26px}
.chips{display:flex;flex-wrap:wrap;gap:9px}
.chips span{font-size:15px;font-weight:600;color:#e6ecff;background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.16);border-radius:999px;padding:7px 14px}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-top:4px}
.stats div{background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.14);border-radius:14px;padding:14px 16px}
.stats b{display:block;font-size:30px;letter-spacing:-.02em;color:#fff}
.stats small{font-size:13.5px;color:#b9c6e6}
.phone{background:#f6f8fd;border-radius:28px;padding:18px 18px 16px;box-shadow:0 30px 80px rgba(0,0,0,.45);color:var(--ink);border:8px solid #1c2747}
.phone .top{display:flex;align-items:center;gap:10px;padding-bottom:12px;border-bottom:1px solid var(--line);margin-bottom:12px}
.phone .av{width:38px;height:38px;border-radius:50%;background:linear-gradient(135deg,var(--blue),var(--violet));color:#fff;display:flex;align-items:center;justify-content:center;font-weight:800}
.phone .top b{font-size:16px}.phone .top small{display:block;font-size:12.5px;color:var(--green);font-weight:700}
.msg{max-width:84%;font-size:14.5px;line-height:1.35;padding:9px 12px;border-radius:14px;margin:7px 0}
.msg.a{background:#fff;border:1px solid var(--line);border-bottom-left-radius:4px}
.msg.r{background:var(--blue);color:#fff;margin-left:auto;border-bottom-right-radius:4px}
.msg i{display:block;font-style:normal;font-size:11px;font-weight:800;letter-spacing:.06em;text-transform:uppercase;opacity:.6;margin-bottom:2px}
.done{margin-top:12px;background:var(--green2);border:1px solid #b6e6d2;border-radius:12px;padding:10px 12px;font-size:13.5px;color:#0a6b47}
.done b{font-size:14.5px}

/* architecture diagram */
.arch{display:grid;grid-template-columns:1fr 128px 1.12fr 128px 1fr;align-items:stretch}
.blk{border-radius:16px;border:2px solid;background:#fff;padding:14px 16px;position:relative}
.blk h4{font-size:18px;margin-bottom:6px;display:flex;align-items:center;gap:8px}
.blk ul{list-style:none}
.blk li{font-size:14.5px;line-height:1.5;color:var(--ink2)}
.blk li::before{content:"•";color:var(--muted);margin-right:7px}
.b-teal{border-color:var(--teal)}.b-blue{border-color:var(--blue)}.b-violet{border-color:var(--violet)}
.b-amber{border-color:var(--amber);background:#fffaf0}.b-green{border-color:var(--green)}
.tagc{font-size:11px;font-weight:800;letter-spacing:.08em;text-transform:uppercase;border-radius:6px;padding:2px 7px;color:#fff}
.link{display:flex;flex-direction:column;justify-content:center;gap:22px;padding:0 10px}
.ln{position:relative;font-size:12.5px;line-height:1.25;color:var(--muted);text-align:center;padding-bottom:6px;border-bottom:2px solid #8ea3cc}
.ln.r::after{content:"";position:absolute;right:-3px;bottom:-7px;border:6px solid transparent;border-left:9px solid #8ea3cc;border-right:0}
.ln.l::after{content:"";position:absolute;left:-3px;bottom:-7px;border:6px solid transparent;border-right:9px solid #8ea3cc;border-left:0}
.vlink{display:flex;align-items:center;justify-content:center;gap:10px;height:42px;font-size:12.5px;color:var(--muted)}
.vlink .bar{width:2px;height:100%;background:#8ea3cc;position:relative}
.vlink .bar::before,.vlink .bar::after{content:"";position:absolute;left:-5px;border:6px solid transparent}
.vlink .bar::before{top:-4px;border-bottom:8px solid #8ea3cc;border-top:0}
.vlink .bar::after{bottom:-4px;border-top:8px solid #8ea3cc;border-bottom:0}
.outs{display:flex;align-items:center;gap:8px;margin-top:14px;background:var(--green2);border-radius:16px;padding:12px}
.outs .o{flex:1;background:#fff;border:2px solid var(--green);border-radius:12px;padding:9px 12px}
.outs .o b{display:block;font-size:15.5px}.outs .o small{font-size:13px;color:var(--muted)}
.outs .ar{color:var(--green);font-weight:800;font-size:20px}
.outs .lab{writing-mode:vertical-rl;transform:rotate(180deg);font-size:11px;font-weight:800;letter-spacing:.12em;color:var(--green);text-transform:uppercase}

/* stage track */
.track{display:flex;gap:4px;margin-bottom:18px}
.track div{flex:1;background:var(--blue2);color:var(--blue);font-weight:700;font-size:14.5px;text-align:center;padding:12px 4px 12px 14px;clip-path:polygon(0 0,calc(100% - 14px) 0,100% 50%,calc(100% - 14px) 100%,0 100%,14px 50%)}
.track div:first-child{clip-path:polygon(0 0,calc(100% - 14px) 0,100% 50%,calc(100% - 14px) 100%,0 100%);padding-left:8px}
.track div.hot{background:var(--blue);color:#fff}
.track div.end{background:var(--green);color:#fff}
.groups{display:grid;grid-template-columns:repeat(5,1fr);gap:12px}
.grp{border:1px solid var(--line);border-radius:14px;background:var(--soft);padding:14px 14px 12px;border-top:5px solid}
.grp h4{font-size:16.5px;margin-bottom:3px}
.grp p{font-size:13px;color:var(--muted);margin-bottom:8px;min-height:34px;line-height:1.3}
.grp code{display:block;font-family:Consolas,"Courier New",monospace;font-size:12.6px;color:var(--ink2);background:#fff;border:1px solid var(--line);border-radius:6px;padding:3px 7px;margin:4px 0}
.guard{margin-top:16px;background:var(--ink);color:#fff;border-radius:14px;padding:13px 18px;display:grid;grid-template-columns:auto repeat(5,1fr);gap:14px;align-items:center}
.guard .t{font-size:12px;font-weight:800;letter-spacing:.12em;text-transform:uppercase;color:#8fb4ff}
.guard div{font-size:13.5px;line-height:1.3;color:#e3e9fb}
.guard div b{display:block;color:#fff;font-size:14.5px}

/* stack */
.stack{display:grid;grid-template-columns:190px 1fr 1fr;gap:0;border:1px solid var(--line);border-radius:16px;overflow:hidden}
.stack .h{background:var(--ink);color:#fff;font-size:12.5px;font-weight:800;letter-spacing:.1em;text-transform:uppercase;padding:10px 16px}
.stack .lay{font-weight:800;font-size:15.5px;padding:10px 16px;display:flex;align-items:center;gap:10px;border-top:1px solid var(--line);background:var(--soft)}
.stack .lay i{width:10px;height:10px;border-radius:3px;display:inline-block;flex:none}
.stack .c{padding:9px 16px;border-top:1px solid var(--line);display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.stack .c.p{background:#fbfcff}
.tk{font-size:14px;font-weight:600;border-radius:8px;padding:4px 10px;background:var(--blue2);color:#0b3fb0}
.tk.g{background:#eef1f6;color:var(--ink2);font-weight:500}
.tk.k{background:var(--ink);color:#fff}

/* integrations */
.hub{display:grid;grid-template-columns:1fr 1.15fr 1fr;gap:22px;align-items:center}
.col{display:flex;flex-direction:column;gap:12px}
.col .hdr{font-size:12px;font-weight:800;letter-spacing:.14em;text-transform:uppercase;color:var(--muted)}
.ic{border:1px solid var(--line);border-radius:14px;padding:12px 14px;background:#fff;box-shadow:0 2px 0 rgba(13,24,56,.03);position:relative}
.ic b{font-size:15.5px;display:block;margin-bottom:2px}
.ic small{font-size:13px;color:var(--muted);line-height:1.35;display:block}
.ic .pill{position:absolute;top:11px;right:11px}
.ic.in{border-left:5px solid var(--teal)}.ic.out{border-left:5px solid var(--violet)}
.core{background:linear-gradient(160deg,#0b5fff,#5a3ff0);border-radius:20px;padding:18px 18px 14px;color:#fff;box-shadow:0 18px 40px rgba(11,95,255,.25)}
.core h4{font-size:22px}.core p{font-size:13.5px;color:#dbe6ff;margin:3px 0 10px}
.core pre{background:rgba(5,12,40,.55);border-radius:12px;padding:10px 12px;font-family:Consolas,"Courier New",monospace;font-size:12.2px;line-height:1.42;color:#e3ebff;white-space:pre}
.core pre .k{color:#9ec2ff}.core pre .s{color:#b9f3d6}
.flowtag{font-size:22px;color:var(--muted);text-align:center}

/* scale */
.size{display:grid;grid-template-columns:repeat(5,1fr);gap:0;background:var(--blue2);border-radius:14px;overflow:hidden;margin-bottom:12px}
.diag{flex:1;min-height:0;display:flex;align-items:center;justify-content:center}
.diag svg{width:100%;height:100%;max-height:452px}
.size div{padding:8px 16px;border-right:1px solid #cfdcfb;color:var(--ink)}
.size div:last-child{border-right:0}
.size b{display:block;font-size:21px;letter-spacing:-.01em;color:var(--blue)}.size small{font-size:12.5px;color:var(--muted)}
.lanes{display:grid;grid-template-columns:1fr 34px 1.65fr 34px 1fr;align-items:stretch}
.lane{border-radius:16px;padding:12px;border:1px solid}
.lane>h5{font-size:12px;font-weight:800;letter-spacing:.12em;text-transform:uppercase;margin:0 2px 8px}
.l-plan{background:#eef4ff;border-color:#c9dafd}.l-plan>h5{color:var(--blue)}
.l-voice{background:#e9f8f5;border-color:#bfe8e0}.l-voice>h5{color:#0b7d70}
.l-dom{background:#fff7e8;border-color:#f6dcae}.l-dom>h5{color:#a15c07}
.n2{background:#fff;border-radius:11px;padding:8px 11px;margin-bottom:8px;border:1px solid var(--line)}
.n2:last-child{margin-bottom:0}
.n2 b{font-size:14.5px;display:block}.n2 small{font-size:12.4px;color:var(--muted);line-height:1.3;display:block}
.n2.em{border:2px solid var(--teal)}
.workers{border:2px dashed var(--teal);border-radius:12px;padding:8px;margin-bottom:8px;background:rgba(255,255,255,.55)}
.workers .wt{font-size:12.5px;font-weight:700;color:#0b7d70;margin:0 2px 6px}
.workers .row3{display:grid;grid-template-columns:repeat(3,1fr);gap:7px}
.workers .n2{margin:0}
.gap{display:flex;align-items:center;justify-content:center;color:#8ea3cc;font-size:22px;font-weight:800}
.plat{margin-top:12px;display:grid;grid-template-columns:auto repeat(6,1fr);gap:8px;align-items:stretch;background:var(--green2);border:1px solid #bfe6d4;border-radius:14px;padding:9px}
.plat .lab{writing-mode:vertical-rl;transform:rotate(180deg);font-size:11px;font-weight:800;letter-spacing:.1em;color:#0a7a52;text-transform:uppercase;text-align:center}
.plat .n2{margin:0}
.cards{display:grid;grid-template-columns:repeat(4,1fr);gap:14px}
.pc{border:1px solid var(--line);border-radius:16px;overflow:hidden;display:flex;flex-direction:column;background:#fff}
.pc .q{background:var(--soft);padding:12px 15px;border-bottom:1px solid var(--line)}
.pc .q small{font-size:11.5px;font-weight:800;letter-spacing:.12em;text-transform:uppercase;color:var(--red)}
.pc .q b{display:block;font-size:17px;margin-top:2px;line-height:1.2}
.pc .a{padding:12px 15px;font-size:14.2px;line-height:1.42;color:var(--ink2);flex:1}
.pc .a small{display:block;font-size:11.5px;font-weight:800;letter-spacing:.12em;text-transform:uppercase;color:var(--green);margin-bottom:3px}
.timeline{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin-bottom:16px}
.ph{border-radius:16px;padding:14px 18px;color:#fff;position:relative}
.ph small{font-size:12px;font-weight:800;letter-spacing:.12em;text-transform:uppercase;opacity:.85}
.ph b{display:block;font-size:27px;letter-spacing:-.01em;margin:2px 0 4px}
.ph div{font-size:14px;line-height:1.45;opacity:.95}
.regions{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}
.rg{border:1px solid var(--line);border-radius:14px;padding:12px 14px;background:#fff;border-top:5px solid}
.rg h4{font-size:16px}.rg .hub2{font-size:12.5px;color:var(--muted);margin-bottom:7px}
.rg .langs{display:flex;flex-wrap:wrap;gap:5px;margin-bottom:6px}
.rg .langs span{font-size:12.5px;font-weight:700;border-radius:999px;padding:2px 9px;background:var(--blue2);color:#0b3fb0}
.rg .st{font-size:12.5px;color:var(--ink2);line-height:1.35}
.rg .when{margin-top:6px}
.lp{margin-top:14px;display:flex;align-items:center;gap:12px;background:var(--soft);border:1px solid var(--line);border-radius:14px;padding:11px 16px}
.lp b{font-size:15px;white-space:nowrap}
.lp span{font-size:13.5px;background:#fff;border:1px solid var(--line);border-radius:8px;padding:4px 10px;color:var(--ink2)}
.lp .ar{border:0;background:none;color:var(--muted);padding:0}

.nav{position:fixed;bottom:8px;left:0;right:0;text-align:center;color:#8b97ad;font-size:13px;z-index:5}
.nav button{background:#1b2740;color:#e2e8f0;border:0;border-radius:8px;padding:5px 14px;margin:0 6px;cursor:pointer;font-size:14px}
@media print{
 @page{size:1280px 720px;margin:0}
 html,body{overflow:visible;background:#fff;height:auto}
 .stage{position:static;transform:none!important;width:1280px;height:auto}
 .slide{display:flex!important;position:relative;width:1280px;height:720px;page-break-after:always;break-after:page}
 .nav{display:none}
}
"""

JS = r"""<div class="nav"><button id="prev">◀</button><span id="count"></span><button id="next">▶</button> &nbsp; Arrow keys · Ctrl+P to save as PDF</div>
<script>
const slides=[...document.querySelectorAll('.slide')];let i=0;
const stage=document.getElementById('stage');
function fit(){const s=Math.min(innerWidth/1280,(innerHeight-30)/720);stage.style.transform='translate(-50%,-50%) scale('+s+')'}
function show(n){i=Math.max(0,Math.min(slides.length-1,n));slides.forEach((s,k)=>s.classList.toggle('on',k===i));document.getElementById('count').textContent=(i+1)+' / '+slides.length;history.replaceState(null,'','#'+(i+1))}
document.getElementById('prev').onclick=()=>show(i-1);
document.getElementById('next').onclick=()=>show(i+1);
addEventListener('keydown',e=>{if(['ArrowRight','PageDown',' '].includes(e.key))show(i+1);if(['ArrowLeft','PageUp'].includes(e.key))show(i-1)});
addEventListener('resize',fit);fit();show((parseInt(location.hash.slice(1))||1)-1);
</script>"""


def page(title, slides):
    return ("<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            f"<title>{title}</title>\n<style>{CSS}</style>\n</head>\n<body>\n<div class=\"stage\" id=\"stage\">\n"
            + "\n".join(slides) + "\n</div>\n" + JS + "\n</body>\n</html>\n")


def foot(deck, n, total):
    return f'<div class="foot"><span><b>Marico</b> · AI Telecaller for General Trade · {deck}</span><span>{n} / {total}</span></div>'


S = "Solution Presentation"

sol = []

sol.append(f"""<section class="slide dark on">
  <div class="kick">Marico · AI Sales Transformation Taskforce · {S}</div>
  <div class="hero">
    <div>
      <h1>AI-Powered General Trade <span>Telecalling</span></h1>
      <p class="tagline">An <b style="color:#fff">AI calling agent</b> that calls kirana retailers in their own language, suggests what they need, and captures a confirmed order for the distributor.</p>
      <div class="feat">
        <div><span class="ico"><svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg></span><p><b>Talks like a sales rep</b><small>Natural voice in the retailer's language; can be interrupted</small></p></div>
        <div><span class="ico"><svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 9l2-5h14l2 5M4 9v11h16V9M3 9h18M9 20v-6h6v6"/></svg></span><p><b>Knows every shop</b><small>Purchase history and due items shape each suggestion</small></p></div>
        <div><span class="ico"><svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 7l9-4 9 4-9 4-9-4zM3 7v10l9 4 9-4V7M12 11v10"/></svg></span><p><b>Checks distributor stock</b><small>Never offers or accepts more than is available</small></p></div>
        <div><span class="ico"><svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M8 12l3 3 5-6"/></svg></span><p><b>Confirmed, structured order</b><small>Read back, a clear yes, then sent to the distributor</small></p></div>
      </div>
      <div class="sig">Working prototype · voice call · synthetic data from the challenge workbook</div>
    </div>
    <div class="phone">
      <div class="top"><div class="av">AI</div><div><b>AI Calling Agent · Marico</b><small>● Live call · Friends Provisions, Delhi</small></div></div>
      <div class="msg a"><i>Agent</i>Namaste! Main Marico se AI calling agent bol rahi hoon. Kya main Friends Provisions se baat kar rahi hoon?</div>
      <div class="msg r"><i>Retailer</i>Haan ji, bol raha hoon.</div>
      <div class="msg a"><i>Agent</i>Pichhli baar Parachute 500 ml ke 6 liye the. Is baar kitne bhejein?</div>
      <div class="msg r"><i>Retailer</i>10 bhej do.</div>
      <div class="msg a"><i>Agent</i>Parachute 500 ml ke 10 pieces, total ₹1,760. Confirm kar doon?</div>
      <div class="msg r"><i>Retailer</i>Haan, confirm kar do.</div>
      <div class="done"><b>✓ Order placed</b> · stock reserved at distributor D001 · order record sent to the distributor system</div>
    </div>
  </div>
</section>""")

sol.append(f"""<section class="slide">
  <div class="kick">Solution architecture</div>
  <h2>A live voice call, with every business decision made in our code</h2>
  <div class="fill">
    <div class="arch">
      <div class="blk b-teal"><h4><span class="tagc" style="background:var(--teal)">1</span>Retailer's phone</h4><ul>
        <li>Browser app (React) in the prototype</li><li>Mic always on, noise and echo control</li><li>Retailer can interrupt the agent</li><li>Live transcript, cart and order</li></ul></div>
      <div class="link"><div class="ln r">voice · 16 kHz</div><div class="ln l">agent's voice + live events</div></div>
      <div class="blk b-blue"><h4><span class="tagc" style="background:var(--blue)">2</span>Call server (FastAPI)</h4><ul>
        <li>Streams audio both ways</li><li>Runs every tool call</li><li>Checks read-back and the retailer's "yes"</li><li>Cuts off off-topic replies</li><li>Saves transcript and outcome</li></ul></div>
      <div class="link"><div class="ln r">voice + shop context</div><div class="ln l">speech + tool calls</div></div>
      <div class="blk b-violet"><h4><span class="tagc" style="background:var(--violet)">3</span>Gemini Live (Google)</h4><ul>
        <li>Hears and speaks in one model</li><li>Voice "Kore", multilingual</li><li>Detects end of turn</li><li>Chooses the tool to call</li></ul></div>
    </div>
    <div style="display:grid;grid-template-columns:1fr 128px 1.12fr 128px 1fr">
      <div></div><div></div><div class="vlink"><div class="bar"></div>tool call ⇄ result</div><div></div><div></div>
    </div>
    <div class="blk b-amber" style="margin:0 120px"><h4><span class="tagc" style="background:var(--amber)">4</span>17 guarded business tools: the AI cannot bypass them</h4>
      <div style="display:flex;gap:26px;font-size:14.5px;color:var(--ink2);line-height:1.5">
        <div>Identity check · product search · stock · recommendations<br>Quantity and unit rules · cart and billing price</div>
        <div>Read-back and confirm · callback · complaint<br>Human escalation · do-not-call · market insight</div>
      </div></div>
    <div class="outs">
      <div class="lab">Data · outputs</div>
      <div class="o"><b>Retailer data</b><small>Excel → SQLite: shops, SKUs, history, stock</small></div><div class="ar">→</div>
      <div class="o"><b>Call record</b><small>Transcript, tools used, outcome</small></div><div class="ar">→</div>
      <div class="o"><b>Order record</b><small>Confirmed orders only, idempotent</small></div><div class="ar">→</div>
      <div class="o"><b>Distributor system</b><small>Receives and acknowledges the order</small></div>
    </div>
  </div>
  {foot(S, 2, 5)}
</section>""")

sol.append(f"""<section class="slide">
  <div class="kick">Solution architecture · inside a call</div>
  <h2>The model talks. The code decides.</h2>
  <div class="fill">
    <div class="track">
      <div>Greet</div><div class="hot">Confirm shop</div><div>Recall history</div><div>Capture order</div>
      <div>One cross-sell</div><div class="hot">Read back</div><div class="hot">Clear "yes"</div><div class="end">Order placed</div>
    </div>
    <div class="groups">
      <div class="grp" style="border-top-color:var(--teal)"><h4>Identify</h4><p>No history shared until the shop is confirmed</p>
        <code>verify_identity</code><code>get_retailer_brief</code></div>
      <div class="grp" style="border-top-color:var(--blue)"><h4>Discover</h4><p>Products, price, stock at the mapped distributor</p>
        <code>search_products</code><code>check_stock</code><code>get_recommendations</code><code>get_alternatives</code></div>
      <div class="grp" style="border-top-color:var(--violet)"><h4>Capture</h4><p>"do darjan", "10 box", changes midway</p>
        <code>normalise_quantity</code><code>upsert_order_line</code><code>remove_order_line</code></div>
      <div class="grp" style="border-top-color:var(--green)"><h4>Confirm</h4><p>Full read-back, then an explicit yes</p>
        <code>get_order_summary</code><code>confirm_order</code></div>
      <div class="grp" style="border-top-color:var(--amber)"><h4>Exceptions</h4><p>Busy, complaint, wants a person, do not call</p>
        <code>schedule_callback</code><code>log_complaint</code><code>escalate_to_human</code><code>set_do_not_call</code><code>record_insight · end_call</code></div>
    </div>
    <div class="guard">
      <div class="t">Rules in<br>code</div>
      <div><b>Stock</b>Never above distributor stock</div>
      <div><b>Units</b>Boxes and vague amounts are asked, never guessed</div>
      <div><b>Products</b>Unclear pack size is clarified first</div>
      <div><b>Price</b>Billing price only, no invented discount</div>
      <div><b>Order</b>Idempotent, stock reserved atomically</div>
    </div>
  </div>
  {foot(S, 3, 5)}
</section>""")

rows = [
    ("var(--teal)", "Voice interface", ["Browser mic and speaker", "WebSocket, PCM audio"], ["SIP telephony", "2+ Indian CPaaS vendors"]),
    ("var(--violet)", "Speech to text · text to speech", ["Built into Gemini Live", "Voice: Kore"], ["Indic speech models", "as fallback"]),
    ("var(--violet)", "Language model", ["Gemini Live"], ["Model gateway", "routing and fallback"]),
    ("var(--blue)", "Conversation logic", ["System prompt", "Stage machine", "17 strict tools"], ["Versioned prompts", "canary releases"]),
    ("var(--blue)", "Recommendation engine", ["Due date and history", "Stock-aware", "Peer cross-sell"], ["Learned propensity", "and quantity models"]),
    ("var(--amber)", "Backend and data", ["Python", "FastAPI", "SQLite from Excel"], ["PostgreSQL", "Redis", "Kafka"]),
    ("var(--green)", "Frontend", ["React 19", "TypeScript", "Vite"], ["Ops console", "supervisor live-listen"]),
    ("var(--green)", "Quality", ["124 automated tests", "25 AI-simulated call scenarios"], ["CI regression", "AI judge on every call"]),
]
cells = ['<div class="h">Layer</div><div class="h">Prototype · built and running</div><div class="h">Production</div>']
for color, name, now, prod in rows:
    cells.append(f'<div class="lay"><i style="background:{color}"></i>{name}</div>'
                 f'<div class="c p">{"".join(f"<span class=tk>{x}</span>" for x in now)}</div>'
                 f'<div class="c">{"".join(f"<span class=\"tk g\">{x}</span>" for x in prod)}</div>')
sol.append(f"""<section class="slide">
  <div class="kick">Technology stack</div>
  <h2>A small, proven stack where every layer can be swapped</h2>
  <div class="fill">
    <div class="stack">{''.join(cells)}</div>
  </div>
  {foot(S, 4, 5)}
</section>""")

sol.append(f"""<section class="slide">
  <div class="kick">Key integrations</div>
  <h2>Data in, a confirmed order out, and the team kept in the loop</h2>
  <div class="fill">
    <div class="hub">
      <div class="col">
        <div class="hdr">Into the call</div>
        <div class="ic in"><span class="pill p-built">Built</span><b>Retailer master</b><small>Shop, city, language, distributor, calling window</small></div>
        <div class="ic in"><span class="pill p-built">Built</span><b>Purchase history</b><small>Last orders, due items, preferred brands</small></div>
        <div class="ic in"><span class="pill p-built">Built</span><b>Distributor stock</b><small>Checked before every suggestion and every line</small></div>
        <div class="ic in"><span class="pill p-prod">Production</span><b>Telephony (SIP)</b><small>Indian CPaaS, consent and do-not-call check</small></div>
      </div>
      <div class="core">
        <h4>AI calling agent</h4>
        <p>Every confirmed call produces one structured order</p>
<pre>{{
  <span class="k">"order_id"</span>: <span class="s">"ORD-20261120-R003-0001"</span>,
  <span class="k">"retailer_id"</span>: <span class="s">"R003"</span>,
  <span class="k">"distributor_id"</span>: <span class="s">"D001"</span>,
  <span class="k">"lines"</span>: [{{ <span class="k">"sku_id"</span>: <span class="s">"P001"</span>,
     <span class="k">"pack_size"</span>: <span class="s">"500 ml"</span>, <span class="k">"qty_units"</span>: 10,
     <span class="k">"unit_price"</span>: 176, <span class="k">"line_value"</span>: 1760 }}],
  <span class="k">"total_value"</span>: 1760,
  <span class="k">"price_basis"</span>: <span class="s">"DISTRIBUTOR_BILLING_PRICE"</span>,
  <span class="k">"confirmation"</span>: {{ <span class="k">"status"</span>: <span class="s">"CONFIRMED"</span> }},
  <span class="k">"stock_check"</span>: {{ <span class="k">"reserved"</span>: true }},
  <span class="k">"oms_ack"</span>: {{ <span class="k">"status"</span>: <span class="s">"RECEIVED"</span> }}
}}</pre>
      </div>
      <div class="col">
        <div class="hdr">Out of the call</div>
        <div class="ic out"><span class="pill p-mock">Mock built</span><b>Distributor order system</b><small>Order JSON with acknowledgement; real DMS adapters next</small></div>
        <div class="ic out"><span class="pill p-built">Built</span><b>Sales team desk</b><small>Callbacks, complaints, escalations with a summary</small></div>
        <div class="ic out"><span class="pill p-built">Built</span><b>Do-not-call registry</b><small>Updated during the call, honoured at once</small></div>
        <div class="ic out"><span class="pill p-built">Built</span><b>Market insights</b><small>Competitor offers and demand signals</small></div>
      </div>
    </div>
  </div>
  {foot(S, 5, 5)}
</section>""")

open(OUT + r"\solution-presentation.html", "w", encoding="utf-8").write(page("Marico AI Telecaller: Solution Presentation", sol))

# ---------------- scalability ----------------
C = "Scalability Approach"
sc = []
sc.append(f"""<section class="slide on">
  <div class="kick">{C} · production architecture</div>
  <h2>How one call flows through the system at 5 lakh calls a day</h2>
  <div class="size">
    <div><b>5 lakh</b><small>outlets engaged a day</small></div>
    <div><b>7–8 lakh</b><small>dial attempts a day</small></div>
    <div><b>~4,600</b><small>calls at the evening peak</small></div>
    <div><b>~7,000</b><small>channels provisioned</small></div>
    <div><b>~140</b><small>voice workers (50 calls each)</small></div>
  </div>
  <div class="diag">{scale_svg.svg()}</div>
  {foot(C, 1, 3)}
</section>""")

probs = [
    ("~4,600 calls at once", "Stateless voice workers scale out automatically, about 50 calls each, in three regions."),
    ("A server fails mid-call", "Call state lives in Redis, so another worker continues the same call."),
    ("Evening rush, 5 to 7 pm", "The overnight planner spreads calls across windows and regions; queues pace the dialer."),
    ("Voice model capacity", "A gateway pools sessions across projects and regions and switches to a fallback model."),
    ("Thousands of distributors", "One adapter per distributor system type, orders sent as events with retries."),
    ("Same stock sold twice", "Atomic stock reservation and idempotent orders. No oversell in our parallel test."),
    ("A new state or language", "Add a language pack and its test set. No change to the core code."),
    ("Quality at scale", "AI judge on every call, 1–5% canary releases, kill switch per region."),
]
cards = "".join(f'<div class="pc"><div class="q"><small>Challenge</small><b>{q}</b></div><div class="a"><small>Solution</small>{a}</div></div>' for q, a in probs)
sc.append(f"""<section class="slide">
  <div class="kick">{C} · how scale is handled</div>
  <h2>Every scale challenge has a built-in answer</h2>
  <div class="fill"><div class="cards">{cards}</div>
    <div class="lp" style="justify-content:center"><b>Measured today on one process:</b><span>85 full order flows a second</span><span>0 orders above stock</span><span>every order reached the order system</span></div>
  </div>
  {foot(C, 2, 3)}
</section>""")

sc.append(f"""<section class="slide">
  <div class="kick">{C} · pilot to national</div>
  <h2>Grow region by region, language by language</h2>
  <div class="fill">
    <div class="timeline">
      <div class="ph" style="background:linear-gradient(135deg,#3b82f6,#2563eb)"><small>Phase 1 · Pilot · 3 months</small><b>2,000 outlets</b><div>1–2 states · 2–3 languages · 5–10 distributors<br>Real telephony, one distributor system, A/B test vs human callers</div></div>
      <div class="ph" style="background:linear-gradient(135deg,#0b5fff,#4338ca)"><small>Phase 2 · Regional · 6–9 months</small><b>50,000 a day</b><div>5+ states · 6+ languages<br>Several distributor systems, learned recommendations, WhatsApp follow-up</div></div>
      <div class="ph" style="background:linear-gradient(135deg,#6a4dff,#4c1d95)"><small>Phase 3 · National · 12–18 months</small><b>5 lakh a day</b><div>All regions · 10+ languages<br>Multi-region failover, approved schemes, inbound ordering line</div></div>
    </div>
    <div class="regions">
      <div class="rg" style="border-top-color:#3b82f6"><h4>North</h4><div class="hub2">Region: Delhi NCR</div><div class="langs"><span>Hindi</span></div><div class="st">Delhi · Uttar Pradesh · Rajasthan · Madhya Pradesh · Bihar</div><div class="when"><span class="pill p-mock">Pilot</span></div></div>
      <div class="rg" style="border-top-color:#0b5fff"><h4>West</h4><div class="hub2">Region: Mumbai</div><div class="langs"><span>Marathi</span><span>Gujarati</span><span>Hindi</span></div><div class="st">Maharashtra (pilot) · Gujarat (regional)</div><div class="when"><span class="pill p-mock">Pilot</span></div></div>
      <div class="rg" style="border-top-color:#4338ca"><h4>South</h4><div class="hub2">Region: Hyderabad</div><div class="langs"><span>Tamil</span><span>Telugu</span><span>Kannada</span><span>Malayalam</span></div><div class="st">Tamil Nadu · Telangana · Andhra Pradesh · Karnataka · Kerala</div><div class="when"><span class="pill p-prod">Regional</span></div></div>
      <div class="rg" style="border-top-color:#6a4dff"><h4>East</h4><div class="hub2">Served from Delhi NCR, then its own region</div><div class="langs"><span>Bengali</span><span>Odia</span><span>Assamese</span></div><div class="st">West Bengal · Odisha · Assam</div><div class="when"><span class="pill p-built">National</span></div></div>
    </div>
    <div class="lp"><b>Adding a language:</b><span>Prompt phrasing</span><span class="ar">+</span><span>Number and unit words</span><span class="ar">+</span><span>Voice</span><span class="ar">+</span><span>Test set and quality score</span><span class="ar">→</span><span style="background:var(--ink);color:#fff;border-color:var(--ink)">Go live with a human fallback</span></div>
  </div>
  {foot(C, 3, 3)}
</section>""")

open(OUT + r"\scalability-approach.html", "w", encoding="utf-8").write(page("Marico AI Telecaller: Scalability Approach", sc))
print("ok")
