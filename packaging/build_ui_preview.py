"""Build an offline visual preview using the real UI files and explicitly simulated responses."""
import base64
import json
import mimetypes
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / 'mingo' / 'ui'
OUT = ROOT / 'ui-preview' / 'index.html'

MOCK = r'''
const preview = parent.MingoPreview;
const originalSrc = Object.getOwnPropertyDescriptor(HTMLImageElement.prototype, 'src');
Object.defineProperty(HTMLImageElement.prototype, 'src', {
  get() { return originalSrc.get.call(this); },
  set(value) { originalSrc.set.call(this, parent.MingoPreview.assets[value] || value); }
});
window.fetch = async (path, options = {}) => {
  const data = options.body ? JSON.parse(options.body) : null;
  let result = {};
  if (path === '/api/appearance') {
    if (data) { preview.prefs = data; try { parent.localStorage.setItem('mingo-ui-preview', JSON.stringify(data)); } catch {} }
    result = preview.prefs;
  } else if (path === '/api/island') {
    if (data) {
      if (data.op === 'chat' || data.op === 'more') preview.openChat();
      if (data.op === 'menu') preview.openMenu();
      if (data.op === 'size') parent.document.getElementById('island-frame').style.width = (data.wide ? 470 : 140) + 'px';
      if (data.op === 'talk') { preview.kind = preview.kind === 'mic' ? 'idle' : 'mic'; preview.text = preview.kind === 'mic' ? 'Ti ascolto…' : ''; }
    }
    result = { kind: preview.kind, text: preview.text, skin: preview.skin, busy: preview.kind === 'mic', appearance: preview.prefs };
  } else if (path === '/api/gaze') result = preview.gaze;
  else if (path === '/api/status') result = preview.status;
  else if (path === '/api/home') result = { ...preview.status, tasks: preview.tasks, news: [] };
  else if (path === '/api/settings') result = { items: [], appearance: preview.prefs };
  else if (path.startsWith('/api/events')) result = [];
  else if (path === '/api/bar') {
    if (data.op === 'resize') parent.document.getElementById('chat-frame').style.height = Math.min(620, Math.max(180, data.height)) + 'px';
    if (data.op === 'hide') preview.closeChat();
    if (data.op === 'blur') { /* The offline preview remains open while using its toolbar. */ }
    if (data.op === 'show') preview.openChat(data);
    result = { ok: true, shell: true };
  } else if (path === '/api/menu') {
    if (data.op === 'resize') parent.document.getElementById('menu-frame').style.height = Math.min(620, Math.max(180, data.height)) + 'px';
    if (data.op === 'hide') parent.document.getElementById('menu-frame').hidden = true;
  } else if (path === '/api/chat' || path === '/api/action') {
    const command = (data.text || data.action || '').toLowerCase();
    let skin = /sicuro|sicurezza|download/.test(command) ? 'security' : /lento|prestazioni/.test(command) ? 'performance' : /spazio|pulizia/.test(command) ? 'clean' : /ordine/.test(command) ? 'organize' : /correggi/.test(command) ? 'modify' : 'search';
    preview.setSkin(skin, true);
    result = skin === 'search' ? { text: 'Ecco i file che cercavi.', blocks: [{ type: 'list', items: [
      { icon: 'file', title: 'Bolletta luce · novembre.pdf', subtitle: 'Documenti / Bollette' },
      { icon: 'file', title: 'Bolletta luce · ottobre.pdf', subtitle: 'Documenti / Bollette' }
    ] }] } : skin === 'performance' ? { text: 'Diamo un’occhiata al tuo PC.', blocks: [{ type: 'stats', items: [
      { label: 'Memoria', value: '4,2 / 8 GB', level: 'ok' }, { label: 'Disco libero', value: '128 GB', level: 'ok' }
    ] }] } : { text: 'Sono qui per darti una mano.', blocks: [{ type: 'tips', items: [{ text: 'Questa è una risposta dimostrativa. Nessuna operazione viene eseguita sul computer.', level: 'info' }] }] };
    await new Promise(r => setTimeout(r, 450));
  }
  return { ok: true, status: 200, json: async () => result };
};
'''


def build():
    assets = {}
    for p in UI.rglob('*'):
        if p.is_file() and p.suffix in ('.png', '.webp', '.svg'):
            mime = mimetypes.guess_type(p.name)[0] or 'image/webp'
            assets['/ui/' + p.relative_to(UI).as_posix()] = 'data:' + mime + ';base64,' + base64.b64encode(p.read_bytes()).decode()
    def inline_url(match):
        path = match.group(1)
        return 'url("' + assets.get(path, path) + '")'
    def document(name):
        text = (UI / name).read_text()
        text = re.sub(r'<link rel="stylesheet" href="/ui/([^"]+)">', lambda m: '<style>' + re.sub(r'url\([\"\']?(/ui/[^\"\')]+)[\"\']?\)', inline_url, (UI / m[1]).read_text()) + '</style>', text)
        text = text.replace('</head>', '<script>' + MOCK + '</script></head>')
        text = re.sub(r'<script src="/ui/([^"]+)"></script>', lambda m: '<script>' + (UI / m[1]).read_text() + '</script>', text)
        for path, uri in assets.items():
            text = text.replace('src="' + path + '"', 'src="' + uri + '"').replace('href="' + path + '"', 'href="' + uri + '"')
        return text
    docs = {key: document(name) for key, name in (('chat', 'index.html'), ('menu', 'menu.html'), ('island', 'island.html'))}
    shell = '''<!doctype html><html lang="it"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Mingo — anteprima grafica</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#30333c;color:#eeeef4;font:14px/1.5 system-ui,sans-serif;min-height:100vh}header{padding:18px 28px;display:flex;align-items:center;justify-content:space-between;gap:20px;border-bottom:1px solid #ffffff15}header strong{font-size:16px}header p{margin:2px 0 0;color:#b9bdca;font-size:12px}.toolbar{display:flex;gap:8px;flex-wrap:wrap}button,select{font:inherit;color:inherit;background:#20232c;border:1px solid #ffffff26;border-radius:8px;padding:7px 10px;cursor:pointer}main{position:relative;padding:24px;display:flex;align-items:flex-start;justify-content:center;gap:28px;min-height:700px}.workspace{width:640px;max-width:100%;display:flex;align-items:center;flex-direction:column;gap:12px}iframe{display:block;border:0;color-scheme:dark}#island-frame{width:140px;height:30px;border-radius:99px;box-shadow:0 6px 18px #0004}#chat-frame{width:100%;height:230px;border-radius:20px;box-shadow:0 20px 70px #0005}#menu-frame{width:300px;height:590px;border-radius:16px;box-shadow:0 20px 70px #0004;flex:none;margin-top:42px}[hidden]{display:none!important}button:focus-visible,select:focus-visible{outline:2px solid #f38bb5;outline-offset:2px}@media(max-width:900px){main{flex-wrap:wrap}#menu-frame{margin-top:0}header{align-items:flex-start;flex-direction:column}}footer{padding:20px 28px;color:#c0c3cd;font-size:12px}
</style>
<header><div><strong>Mingo · anteprima grafica</strong><p>Interfaccia reale, risposte dimostrative. Nessuna azione sul PC.</p></div><div class="toolbar"><button id="open-chat">Apri chat</button><button id="close-chat">Chiudi chat</button><button id="open-menu">Personalizza</button><select id="skin" aria-label="Anteprima delle skin"></select><select id="chat-width" aria-label="Larghezza chat"><option value="640">Chat normale</option><option value="390">Chat compatta</option></select></div></header>
<main><div class="workspace"><iframe id="island-frame" title="Barra compatta"></iframe><iframe id="chat-frame" title="Chat di Mingo"></iframe></div><iframe id="menu-frame" title="Impostazioni di Mingo"></iframe></main>
<footer>Usa i controlli della chat e le preferenze per provare colori, nomi, dimensioni e animazioni. I dati di questa anteprima sono separati dall’app.</footer>
<script>const assets = __ASSETS__; const documents = __DOCUMENTS__;
const defaults = { user_name: 'Pietro', call_me: 'signore', assistant_name: 'Mingo', color: 'rose', theme: 'dark', size: 'medium', animations: true, voice: 'Leo' };
let saved; try { saved = JSON.parse(localStorage.getItem('mingo-ui-preview')); } catch {}
const engine = { state:'ready', download:{active:false}, size:'1 GB' };
window.MingoPreview = { assets, prefs:{...defaults,...saved}, gaze:{x:0,y:0}, kind:'idle', text:'', skin:'idle', status:{llm:engine,voice:engine,version:'anteprima'}, tasks:[{icon:'search',label:'Trova un file',text:'trova '},{icon:'gauge',label:'Il PC è lento?',text:'il pc è lento'},{icon:'disk',label:'Libera spazio',text:'libera spazio'}],
openChat(opts={}) {clearTimeout(this.closeTimer);this.closeRevision=(this.closeRevision||0)+1;const f=document.getElementById('chat-frame');f.hidden=false;f.contentWindow.MingoUI?.update({skin:this.skin,appearance:this.prefs});f.contentWindow.mingo?.onShow(opts);},
closeChat(){clearTimeout(this.closeTimer);const revision=this.closeRevision=(this.closeRevision||0)+1;const f=document.getElementById('chat-frame');const delay=f.contentWindow.mingo?.onHide?.()||0;this.closeTimer=setTimeout(()=>{if(this.closeRevision===revision)f.hidden=true},delay);},
openMenu(){const f=document.getElementById('menu-frame');f.hidden=false;f.contentWindow.renderAppearance?.();},
setSkin(skin,linger=false){clearTimeout(this.skinTimer);this.skin=skin;document.getElementById('skin').value=skin;for(const key of ['chat','menu','island'])document.getElementById(key+'-frame').contentWindow.MingoUI?.update({skin,appearance:this.prefs});if(linger&&skin!=='idle')this.skinTimer=setTimeout(()=>this.setSkin('idle'),20000);}};
function followPointer(event, frame) {
  const offset = frame ? frame.getBoundingClientRect() : {left:0,top:0};
  const island = document.getElementById('island-frame').getBoundingClientRect();
  const clamp = value => Math.max(-1,Math.min(1,value));
  MingoPreview.gaze = {x:clamp((event.clientX+offset.left-island.left-18)/240),y:clamp((event.clientY+offset.top-island.top-15)/180)};
}
document.addEventListener('pointermove', event => followPointer(event));
for(const key of ['chat','menu','island']) {
  const frame = document.getElementById(key+'-frame');
  frame.addEventListener('load',()=>frame.contentDocument.addEventListener('pointermove',event=>followPointer(event,frame)));
  frame.srcdoc=documents[key];
}
document.getElementById('menu-frame').addEventListener('load',()=>MingoPreview.openMenu());
document.getElementById('open-chat').onclick=()=>MingoPreview.openChat();document.getElementById('open-menu').onclick=()=>MingoPreview.openMenu();
document.getElementById('close-chat').onclick=()=>MingoPreview.closeChat();
document.getElementById('chat-width').onchange=e=>document.querySelector('.workspace').style.width=e.target.value+'px';
const skins={idle:'A riposo',search:'Ricerca file',security:'Sicurezza',organize:'Organizzazione',diagnostic:'Diagnostica',performance:'Prestazioni',modify:'Modifiche',backup:'Memoria e recupero',clean:'Pulizia',screenshot:'Screenshot',transfer:'Trasferimento'};
for(const [key,label] of Object.entries(skins)){const o=document.createElement('option');o.value=key;o.textContent=label;document.getElementById('skin').append(o);}document.getElementById('skin').onchange=e=>MingoPreview.setSkin(e.target.value);
</script></html>'''
    shell = shell.replace('__ASSETS__', json.dumps(assets).replace('</', '<\\/')).replace('__DOCUMENTS__', json.dumps(docs).replace('</', '<\\/'))
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(shell)
    print(OUT)


if __name__ == '__main__':
    build()
