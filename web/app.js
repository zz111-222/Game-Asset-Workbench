'use strict';

const $ = id => document.getElementById(id);
const all = selector => Array.from(document.querySelectorAll(selector));
const html = (id, contents) => { $(id).innerHTML = contents; };
const text = value => String(value).replace(/[&<>"']/g, ch => ({
  '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'
})[ch]);
const t = (zh,en) => language === 'zh' ? zh : en;
const icon = name => `<i aria-hidden="true" class="ic" style="--icon:var(--ic-${name})"></i>`;
const spacer = '<span class="grow"></span>';
const divider = '<span class="sep"></span>';
const pair = (a,b) => `<div class="two">${a}${b}</div>`;
const button = (action, symbol, label, cls = '', title = label) =>
  `<button data-action="${action}" class="${cls}" title="${text(title)}" aria-label="${text(title)}">${symbol ? icon(symbol) : ''}${label ? `<span class="word">${text(label)}</span>` : ''}</button>`;
const tool = (action,symbol,title,active=false) => button(action,symbol,'','ico'+(active?' pressed':''),title);
const choice = (field, entries, current, cls='segments') =>
  `<div class="${cls}">${entries.map(([key,name,symbol]) =>
    `<button data-choice="${field}" data-value="${key}" aria-pressed="${key===current}" class="${key===current ? (cls==='segments'?'active':'pressed') : (cls==='segments'?'':'btn')}">${symbol?icon(symbol):''}${name}</button>`
  ).join('')}</div>`;
const clock = seconds => `${Math.floor(seconds/60).toString().padStart(2,'0')}:${(seconds%60).toFixed(2).padStart(5,'0')}`;
const dimension = (w,h) => `${w} × ${h}`;
const modules = ['sprite','art','audio'];
const moduleLabel = kind => ({
  sprite:t('精灵图集','Sprites'), art:t('贴图与 UI','Textures & UI'), audio:t('音频车间','Audio')
})[kind];

let language = 'zh', outputPath = '', version = '';
let assets = [], asset, opts, result, pictures = {};
const preferences = new Map(), lastAsset = new Map(), collapsed = new Set();
let index = 0, variant = 0, frame = 0, channel = 'tile';
let zoom = 1, panX = 0, panY = 0, zoomScale = 1, dragging;
let playing = false, repeating = true, onion = false, guides = true, sheet = false, tiled = true;
let original = false, sampling = false, busy = false, loading = false, dirty = false;
let previewId = 0, previewTimer, toastTimer, previousFrame = 0, spriteArea;
let audioContext, buffer, voice, audioStart = 0, audioPosition = 0, volume = 0.75, gain;

function message(content) {
  $('message').hidden = !content;
  html('message',content || '');
}

function toast(content) {
  clearTimeout(toastTimer);
  $('toast').textContent = content;
  $('toast').hidden = false;
  toastTimer = setTimeout(() => { $('toast').hidden = true; },3500);
}

function problem(error) {
  const detail = error.detail ? ' · ' + error.detail : '';
  return (error[language] || error.message || t('无法完成操作','Operation failed')) + detail;
}

async function api(path, payload) {
  const options = payload === undefined ? {} : {
    method:'POST', headers:{'Content-Type':'application/json','X-Workbench':'desktop'},
    body:JSON.stringify(payload)
  };
  const response = await fetch('/api/'+path,options);
  const data = await response.json();
  if (!response.ok) throw data;
  return data;
}

function header() {
  document.documentElement.lang = language === 'zh' ? 'zh-CN' : 'en';
  const nav = modules.map(id =>
    `<button data-module="${id}" class="${asset?.module===id?'active':''}">${icon(id)}${moduleLabel(id)}</button>`).join('');
  html('header', `<div class="brand"><img src="logo.png" alt="">Game Asset Workbench</div>
    <nav>${nav}</nav>
    <div class="header-tools">
      <button id="demo" data-action="demo">${icon('fx')}${t('生成演示素材','Generate demo')}</button>
      ${divider}
      <div class="segments lang">
        <button data-language="zh" class="${language==='zh'?'active':''}">中</button>
        <button data-language="en" class="${language==='en'?'active':''}">EN</button>
      </div>
      ${tool('help','help',t('使用帮助','Help'))}
    </div>`);
}

function badge(item) {
  if (item.kind==='audio') return `${item.options.mode.toUpperCase()} · ${item.duration.toFixed(2)} s`;
  const size = `${item.width} × ${item.height}`;
  if (item.kind==='video') return `${size} · ${item.duration.toFixed(1)} s`;
  if (item.kind==='sequence') {
    const unit = item.module==='sprite' ? t('帧','frames') : t('张','files');
    return `${item.count} ${unit} · ${size}`;
  }
  return size+' px';
}

function library() {
  const kind = asset?.module || 'sprite';
  const titles = {
    sprite:t('导入序列图或视频','Import an image sequence or video'),
    art:t('导入单图或批量图片','Import images or a batch'),
    audio:t('导入音频文件','Import audio files')
  };
  html('import',`<div class="title">${icon('library')}<h2>${t('素材库','Assets')}</h2>${spacer}<span class="count">${assets.length}</span></div>
    <div class="row" id="choose">${button('files','add',t('导入素材','Import'),'grow',titles[kind])}
    ${button('folder','folder','','btn ico',t('导入整个文件夹','Import folder'))}</div>`);
  const top = $('assets').scrollTop;
  html('assets',modules.map(module => {
    const group = assets.filter(item => item.module===module);
    const entries = group.map(item => {
      const active = asset?.id === item.id;
      const avatar = item.kind === 'audio'
        ? `<span class="thumb ${item.options.mode}">${icon(item.options.mode==='bgm'?'music':'audio')}</span>`
        : `<span class="thumb checker"><img src="${item.thumb}" alt="">${item.kind==='video'?`<span class="video">${icon('video')}</span>`:''}</span>`;
      return `<button data-asset="${item.id}" class="asset ${active?'current':''}" title="${text(item.name)}">
        ${avatar}<span class="details"><strong class="cut">${text(item.name)}</strong><span class="meta cut">${badge(item)}</span></span>
        ${active?icon('chevron'):''}</button>`;
    }).join('');
    return `<button class="section-label" data-fold="${module}">${icon(collapsed.has(module)?'chevron':'select')}${moduleLabel(module)}
      <span class="count">${group.length}</span></button>${collapsed.has(module)?'':entries}`;
  }).join(''));
  $('assets').scrollTop = top;
}

function bar() {
  let views = '';
  if (asset.module==='sprite') {
    views = choice('view',[['animation',t('动画','Motion'),'play'],['sheet',t('图集','Sheet'),'sprite']],sheet?'sheet':'animation');
  } else if (asset.module==='art' && opts.mode==='tile') {
    views = choice('view',[['single',t('单张','Single')],['tiles','3 × 3','grid']],tiled?'tiles':'single');
  } else if (asset.module==='art' && opts.mode==='slice') {
    views = choice('view',[['source',t('原始','Source')],['slice',t('拉伸','Stretch')]],channel);
  }
  const compare = asset.module==='art' ? tool('guides','ruler',t('切换辅助线','Toggle guides'),guides)
    : button('original','compare',t('原始','Original'),'compare'+(original?' pressed':''),t('对比原始素材','Compare with source'));
  html('bar',`<div class="title grow">${icon(asset.kind==='video'?'video':asset.module)}<strong class="cut" title="${text(asset.name)}">${text(asset.name)}</strong></div>
    <div class="row">${views}${views?divider:''}${compare}</div>`);
  html('overlay',asset.module==='audio' ? '' :
    tool('minus','minus',t('缩小','Zoom out'))+'<button id="zoom" data-action="actual">100%</button>'+
    tool('plus','add',t('放大','Zoom in'))+divider+tool('fit','expand',t('适应窗口','Fit to window')));
}

function block(label,symbol,body,extra='') {
  return `<section class="block"><div class="space"><h3 class="title">${icon(symbol)}${label}</h3>${extra}</div>${body}</section>`;
}
const toggle = (key,title) => `<input type="checkbox" class="switch" role="switch" aria-label="${title}" data-option="${key}" ${opts[key]?'checked':''}>`;
const switchRow = (key,title) => `<label class="label">${title}${toggle(key,title)}</label>`;
const number = (key,title,min,max,step=1) => `<label class="field">${title}
    <input type="number" data-option="${key}" min="${min}" max="${max}" step="${step}" value="${opts[key]}"></label>`;
const fill = (n,min,max) => `--p:${(n-min)/(max-min)*100}%`;
const range = (key,title,min,max,unit='',step=1) =>
  `<label class="field"><span class="label">${title}<output class="value">${opts[key]}${unit}</output></span>
  <input type="range" data-option="${key}" data-unit="${unit}" min="${min}" max="${max}" step="${step}" value="${opts[key]}" style="${fill(opts[key],min,max)}"></label>`;
const ticks = (key,items) => `<div class="ticks">${items.map(([id,title]) =>
  `<label><input type="checkbox" class="tick" data-list="${key}" value="${id}" ${opts[key].includes(id)?'checked':''}>${title}</label>`
).join('')}</div>`;
const hint = words => `<p class="hint">${words}</p>`;

function spriteControls() {
  const video = asset.kind==='video';
  const limits = video || asset.count>1 ? block(video?t('视频抽帧','Video extraction'):t('序列范围','Sequence range'),'video',
    pair(video?number('start',t('起点 (秒)','Start (s)'),0,86400,0.01):number('fps',t('帧率','FPS'),1,60,0.1),
      number('limit',t('最多帧数','Max frames'),1,240))+
    (video?number('fps',t('抽帧率 (FPS)','Sampling FPS'),1,60,0.1):'')) : '';
  const align = choice('align',[['feet',t('脚底','Feet')],['center',t('重心','Centroid')],['none',t('关闭','Off')]],opts.align);
  const keyLabel = t('纯色抠底','Color key');
  const snapLabel = t('像素重采样','Pixel resampling');
  const keys = block(keyLabel,'palette',opts.key ?
    `<div class="row"><label class="color grow"><input type="color" data-option="color" value="${opts.color}"><span>${opts.color.toUpperCase()}</span></label>
     ${button('eyedropper','eyedropper','',sampling?'ico pressed':'ico btn',t('从原图取色','Pick from source'))}</div>`+
    range('tolerance',t('容差','Tolerance'),0,240)+range('softness',t('羽化','Feather'),0,200)+
    range('despill',t('去白边与溢色','Decontaminate edges'),0,100,'%'):'',toggle('key',keyLabel));
  const snap = `<label class="label"><span>${snapLabel}<span class="small">${language==='zh'?' · Pixel Snap':''}</span></span>
    <input type="checkbox" class="switch" data-snap ${opts.pixel>1?'checked':''}></label>`;
  const layout = block(t('图集布局','Sheet layout'),'sprite',
    (opts.character?'':pair(number('columns',t('列数','Columns'),1,32),number('padding',t('边距 (px)','Padding (px)'),0,32)))+
    switchRow('character',t('RPG Maker 单角色 · 3 × 4','RPG Maker character · 3 × 4'))+
    (opts.character?hint(t('按下、左、右、上排列，每个方向 3 帧。','Order 3 frames each for down, left, right and up.')):''));
  return (video?limits:'')+block(t('自动对齐防抖','Stabilization'),'anchor',align+snap+
      (opts.pixel>1?range('pixel',t('像素块大小','Pixel block'),2,16,' px'):''))
      +keys+layout+block(t('配套 JSON','JSON metadata'),'layers',
        ticks('targets',[['godot','Godot'],['unity','Unity'],['rpgmaker','RPG Maker']]))+
      (!video && asset.count>1?limits:'');
}

function artControls() {
  const tabs = choice('mode',[['tile',t('无缝贴图','Tile'),'grid'],['portrait',t('立绘对齐','Portrait'),'anchor'],
    ['icon',t('图标裁切','Icon'),'pixel'],['slice',t('九宫格','9-slice'),'sprite']],opts.mode,'mode-grid');
  let body = '';
  switch (opts.mode) {
    case 'tile':
      body = block(t('边缘偏移融合','Offset blend'),'layers',
        range('blend',t('融合宽度','Blend width'),0,48,'%')+
        hint(t('设为 0% 查看原始接缝。','Set to 0% to inspect the original seams.')))+
        block(t('法线与高度图','Normal & height'),'art',
          range('strength',t('法线强度','Normal strength'),0,12,'',0.1)+
          switchRow('invert_y',t('翻转绿色通道 (Y)','Flip green channel (Y)')));
      break;
    case 'portrait':
      body = block(t('输出画布','Output canvas'),'art',pair(number('width',t('宽度 (px)','Width (px)'),16,4096),
        number('height',t('高度 (px)','Height (px)'),16,4096)))+
        block(t('立绘参考线','Registration guides'),'anchor',
        choice('reference',[['top',t('顶部','Top')],['middle',t('中心','Middle')],['feet',t('脚底','Feet')]],opts.reference)+
        range('center',t('横向中心','Horizontal center'),5,95,'%')+range('guide',t('参考线高度','Vertical guide'),10,100,'%')+
        hint(t('按透明边界等比缩放，同组图片共用参考线。','Fit visible bounds to the same guides for every image in the batch.')));
      break;
    case 'icon':
      body = block(t('图标安全区','Safe area'),'pixel',number('size',t('输出边长 (px)','Output side (px)'),16,4096)+
        range('margin',t('每侧安全边距','Inset per side'),0,45,'%')+
        hint(t('自动去除透明留白，等比缩放并居中。','Trim transparent edges, scale proportionally and center.')));
      break;
    case 'slice':
      body = block(t('固定边框 (px)','Fixed borders (px)'),'grid',pair(number('left',t('左','Left'),0,4095),
        number('right',t('右','Right'),0,4095))+pair(number('top',t('上','Top'),0,4095),number('bottom',t('下','Bottom'),0,4095)))+
        block(t('拉伸预览','Stretch preview'),'expand',pair(number('stretch_w',t('宽度 (px)','Width (px)'),8,4096),
        number('stretch_h',t('高度 (px)','Height (px)'),8,4096))+
        hint(t('四角保留原尺寸，边框沿单轴拉伸。','Corners stay fixed. Each edge stretches along one axis.')));
  }
  return block(t('处理方式','Tool'),'edit',tabs)+body;
}

function audioControls() {
  const tabs = choice('mode',[['sfx',t('音效 SFX','SFX'),'audio'],['bgm',t('循环 BGM','BGM'),'music']],opts.mode);
  const trimLabel = t('切除开头静音','Trim leading silence');
  const loudLabel = t('响度统一','Loudness matching');
  const loopControls = block(t('无缝循环','Seamless loop'),'loop',
    pair(number('start_ms',t('起点 (ms)','Start (ms)'),0,900000),number('end_ms',t('终点 (ms)','End (ms)'),0,900000))+
    number('fade_ms',t('交叉淡化 (ms)','Crossfade (ms)'),1,5000)+
    hint(t('终点 0 表示音轨末尾。自动匹配零交叉和相位，短片段会缩短淡化。','End 0 uses the full track. Aligns phase near zero crossings and fits the fade to the clip.')));
  const trim = block(trimLabel,'cut',opts.trim?
    pair(number('threshold',t('阈值 (PCM)','Threshold (PCM)'),0,32767),number('lead',t('保留 (ms)','Pre-roll (ms)'),0,2000))+
    hint(t('阈值 0 精确切到第一个非零采样。','At 0, trim to the first nonzero sample.')):'',toggle('trim',trimLabel));
  const variants = block(t('音效变体','SFX variations'),'layers',range('variants',t('额外变体','Extra versions'),0,12)+
    (opts.variants?range('pitch',t('音高范围 (± 半音)','Pitch range (± st)'),0,12,'',0.5)+
    range('cutoff',t('低通上限','Low-pass cap'),500,20000,' Hz',100):''));
  return block(t('处理方式','Tool'),'edit',tabs)+(opts.mode==='bgm'?loopControls:trim)+
    block(loudLabel,'audio',opts.normalize?range('loudness',t('目标响度','Target loudness'),-36,-6,' LUFS',0.5):'',toggle('normalize',loudLabel))+
    (opts.mode==='sfx'?variants:'')+
    block(t('导出格式','File formats'),'save',ticks('formats',[['wav','WAV · PCM 16'],['ogg','OGG · Vorbis']]));
}

function inspector(reset=false) {
  const scroll = reset ? 0 : $('controls').scrollTop;
  html('properties',`<div class="title">${icon('edit')}<h2>${t('处理参数','Parameters')}</h2></div>
    ${tool('reset','reset',t('恢复默认参数','Restore defaults'))}`);
  html('controls',({sprite:spriteControls,art:artControls,audio:audioControls})[asset.module]());
  $('controls').scrollTop = scroll;
  const labels = {sprite:t('导出图集','Export sheet'),art:t('导出图片','Export images'),audio:t('导出音频','Export audio')};
  html('export',`<div class="space" id="result-size"></div><div class="row">
    ${button('export','export',labels[asset.module],'primary grow')}
    ${button('output','folder','','btn ico',t('选择导出目录','Choose export folder'))}</div>`);
  refreshStatus();
}

function refreshStatus() {
  if (!asset) return;
  const label = dirty ? t('预览待更新','Preview out of date') : loading?t('处理中','Rendering'):t('本地就绪','Ready locally');
  const size = result && asset.module!=='audio' ? dimension(result.width,result.height)+' px' : '';
  let stats = '', detail = '';
  if (asset.module==='sprite') {
    stats = original ? t('原始预览','Source preview') : 'PNG '+(opts.targets.length?'+ JSON':'');
    detail = original?'':size;
  } else if (asset.module==='art') {
    stats = opts.mode==='tile'?'PNG × 3':'PNG + JSON';
    detail = asset.count>1 ? `${asset.count} ${t('张','images')}` : size;
  } else {
    stats = opts.formats.map(f=>f.toUpperCase()).join(' + ');
    detail = `${opts.mode==='sfx'?opts.variants+1:1} × 48 kHz`;
  }
  html('result-size',`<span>${stats}</span><strong>${detail}</strong>`);
  html('status',`<span class="row"><span class="dot"></span>${label}</span>${divider}
    <span class="cut">${text(asset.name)} &nbsp;·&nbsp; ${badge(asset)}</span>
    <button class="right" data-action="output" title="${text(outputPath)}">${icon('folder')}<span class="cut">${text(outputPath)}</span></button>
    ${divider}<span class="mono">v${version}</span>`);
  const exportButton = document.querySelector('[data-action="export"]');
  if (exportButton) exportButton.disabled = !result || loading || dirty || busy || sampling;
  $('progress').hidden = !busy && !loading;
}

function playback() {
  const play = button('play',playing?'pause':'play','','ico primary play',playing?t('暂停','Pause'):t('播放','Play'));
  const loop = tool('loop','loop',t('循环播放','Loop playback'),repeating);
  if (asset.module==='audio') {
    return `<div class="transport">${play}${loop}
      <span class="position"><b id="time">${clock(audioPosition)}</b> / ${clock(result.duration)}</span>
      ${spacer}${icon('speaker')}<input aria-label="${t('试听音量','Preview volume')}" id="volume" type="range" min="0" max="1" step=".01" value="${volume}" style="${fill(volume,0,1)}"></div>`;
  }
  return `<div class="transport">
    ${tool('prev','rewind',t('上一帧','Previous frame'))}${play}${tool('next','forward',t('下一帧','Next frame'))}${loop}
    <span class="position"><b id="counter">${String(frame+1).padStart(2,'0')}</b> / ${String(result.count).padStart(2,'0')}</span>
    ${spacer}
    ${button('onion','onion',t('洋葱皮','Onion'),'tool'+(onion?' pressed':''))}
    ${button('guides','anchor',t('参考线','Guides'),'tool'+(guides?' pressed':''))}
    ${divider}
    <select id="fps" aria-label="FPS">${[...new Set([6,8,10,12,15,18,24,30,48,60,opts.fps])].sort((a,b)=>a-b)
      .map(f=>`<option value="${f}" ${opts.fps===f?'selected':''}>${f} FPS</option>`).join('')}</select>
  </div>`;
}

function spriteTimeline() {
  const cells = Array.from({length:result.count},(_,i)=>
    `<button class="frame ${frame===i?'selected':''}" data-frame="${i}"><canvas class="checker" width="150" height="144"></canvas><span>${String(i+1).padStart(2,'0')}</span></button>`);
  html('timeline',playback()+`<input type="range" aria-label="${t('当前帧','Frame')}" id="scrub" min="0" max="${Math.max(1,result.count-1)}"
    value="${frame}" ${result.count<2?'disabled':''} style="${fill(frame,0,Math.max(1,result.count-1))}">
    <div id="film" class="strip">${cells.join('')}</div>`);
  all('.frame canvas').forEach((canvas,i)=>{
    const ctx = canvas.getContext('2d');
    const scale = Math.min(144/result.frameWidth,137/result.frameHeight);
    const w = result.frameWidth*scale, h = result.frameHeight*scale;
    ctx.imageSmoothingEnabled = false;
    drawSprite(ctx,i,(canvas.width-w)/2,(canvas.height-h)/2,w,h);
  });
  moveTo(frame);
}

function artTimeline() {
  if (opts.mode==='tile') {
    const pager = asset.count>1
      ? `<div class="row">${tool('previousImage','rewind',t('上一张','Previous image'))}
         <span class="mono meta">${index+1} / ${asset.count}</span>
         ${tool('nextImage','forward',t('下一张','Next image'))}</div>` : '';
    const names = {original:t('原始贴图','Source'),tile:t('无缝贴图','Seamless'),height:t('高度图','Height'),normal:t('法线图','Normal')};
    html('timeline',`<div class="space"><h3 class="cut">${asset.count>1 ? text(result.source) : t('材质通道','Material maps')}</h3>${pager}<span class="meta">${dimension(result.width,result.height)} px</span></div>
      <div class="row">${Object.entries(names).map(([key,label]) =>
        `<button class="channel ${key===channel?'selected':''}" data-channel="${key}"><img alt="" src="${pictures[key].src}"><span>${label}</span></button>`).join('')}</div>`);
    return;
  }
  const cells = Array.from({length:asset.count},(_,i)=>
    `<button data-index="${i}" class="frame batch ${index===i?'selected':''}"><img loading="lazy" alt="" class="checker" src="/api/thumbnail/${asset.id}/${i}"><span>${i+1}</span></button>`);
  html('timeline',`<div class="space"><h3 class="cut">${text(result.source)}</h3><span class="meta">${index+1} / ${asset.count}</span></div>
    <div class="strip">${cells.join('')}</div>`);
  document.querySelector('.batch.selected')?.scrollIntoView({block:'nearest',inline:'nearest'});
}

function audioTimeline() {
  const {meter,loop,trimMs} = result;
  const chips = [];
  const reading = meter.before==null?t('静音','Silence'):`${meter.before} → ${meter.after} ${meter.unit}`;
  if (opts.mode==='sfx') {
    for (let i=0;i<=opts.variants;i++) {
      const label = i ? `${t('变体','Take')} ${String(i).padStart(2,'0')}` : t('主音效','Base');
      chips.push(`<button class="${!original && i===variant?'pressed':'btn'}" data-variant="${i}">${label}</button>`);
    }
  }
  html('timeline',playback()+`<div id="meter">
    <span>${t('响度','Level')} <strong>${reading}</strong></span>
    ${meter.limited?`<span>${t('已限制峰值','Peak limited')}</span>`:''}
    ${loop?`<span>${t('淡化','Fade')} <strong>${(loop.crossfadeSamples/48).toFixed(1)} ms</strong></span>
      <span>${t('循环长度','Period')} <strong>${loop.loopLength} smp</strong></span>`
      :`<span>${t('已裁切','Trimmed')} <strong>${trimMs.toFixed(2)} ms</strong></span>`}
    ${result.lowpassHz?`<span class="mono">${result.semitones} st · ${result.lowpassHz} Hz</span>`:''}
    </div>`+(chips.length?`<div class="strip audio-bar">${chips.join('')}</div>`:''));
}

function timeline() {
  if (!result) { html('timeline',''); return; }
  ({sprite:spriteTimeline,art:artTimeline,audio:audioTimeline})[asset.module]();
}

function moveTo(next) {
  if (!result || asset.module!=='sprite') return;
  frame = (next+result.count)%result.count;
  const cell = document.querySelector('[data-frame="'+frame+'"]');
  document.querySelector('.frame.selected')?.classList.remove('selected');
  cell?.classList.add('selected');
  if (cell && $('film')) {
    const film = $('film');
    const bounds = film.getBoundingClientRect(), at = cell.getBoundingClientRect();
    if (at.left<bounds.left || at.right>bounds.right) film.scrollLeft += at.left-bounds.left-12;
  }
  if ($('counter')) $('counter').textContent = String(frame+1).padStart(2,'0');
  if ($('scrub')) {
    $('scrub').value = frame;
    $('scrub').style.setProperty('--p',(100*frame/Math.max(result.count-1,1))+'%');
  }
  paint();
}

function playbackIcon() {
  const btn = document.querySelector('[data-action="play"]');
  if (!btn) return;
  btn.innerHTML = icon(playing?'pause':'play');
  btn.title = playing?t('暂停','Pause'):t('播放','Play');
  btn.setAttribute('aria-label',btn.title);
}

function position() {
  if (!voice || !buffer) return audioPosition;
  const elapsed = Math.max(0,audioContext.currentTime-audioStart);
  return repeating?elapsed%buffer.duration:Math.min(buffer.duration,elapsed);
}

function stopSound() {
  audioPosition = position();
  if (voice) {
    voice.onended = null;
    voice.stop();
    voice.disconnect();
    voice = null;
  }
}

function pause() {
  stopSound();
  playing = false;
  playbackIcon();
}

async function startSound() {
  if (!buffer) return;
  const target = buffer;
  await audioContext.resume();
  if (target!==buffer || !playing) return;
  stopSound();
  if (audioPosition>=target.duration) audioPosition = 0;
  voice = audioContext.createBufferSource();
  voice.buffer = target;
  voice.loop = repeating;
  voice.connect(gain);
  voice.onended = ()=>{
    playing = false;
    voice = null;
    audioPosition = 0;
    playbackIcon();
    paint();
  };
  audioStart = audioContext.currentTime-audioPosition;
  voice.start(0,audioPosition);
}

function tick(now) {
  if (playing && result) {
    if (asset.module==='sprite' && now-previousFrame>=1000/opts.fps) {
      const step = 1000/opts.fps;
      previousFrame = now-((now-previousFrame)%step);
      if (frame===result.count-1 && !repeating) pause();
      else moveTo(frame+1);
    }
    if (asset.module==='audio') paint();
  }
  requestAnimationFrame(tick);
}

const canvas = $('canvas');
const ctx = canvas.getContext('2d');
const patternTile = document.createElement('canvas');
patternTile.width = patternTile.height = 28;
const patternPen = patternTile.getContext('2d');
patternPen.fillStyle = '#252731';
patternPen.fillRect(0,0,28,28);
patternPen.fillStyle = '#20222c';
patternPen.fillRect(0,0,14,14);
patternPen.fillRect(14,14,14,14);
const pattern = ctx.createPattern(patternTile,'repeat');

function drawSprite(pen,i,x,y,w,h) {
  const {columns,previewWidth:sw,previewHeight:sh} = result;
  pen.drawImage(pictures.sheet,(i%columns)*sw,Math.floor(i/columns)*sh,sw,sh,
    Math.round(x),Math.round(y),Math.round(w),Math.round(h));
}

function line(x1,y1,x2,y2,color='#75e9d3a8',dashed=true) {
  ctx.strokeStyle = color;
  ctx.setLineDash(dashed?[5,5]:[]);
  ctx.beginPath();
  ctx.moveTo(Math.round(x1)+0.5,Math.round(y1)+0.5);
  ctx.lineTo(Math.round(x2)+0.5,Math.round(y2)+0.5);
  ctx.stroke();
  ctx.setLineDash([]);
}

function checker(x,y,w,h) {
  ctx.save();
  ctx.translate(x,y);
  ctx.fillStyle = pattern;
  ctx.fillRect(0,0,w,h);
  ctx.strokeStyle = '#454755';
  ctx.strokeRect(-0.5,-0.5,w+1,h+1);
  ctx.restore();
}

function place(iw,ih,w,h,margin) {
  const fit = Math.max(0.02,Math.min((w-margin)/(iw||1),(h-margin)/(ih||1)));
  zoomScale = fit*zoom;
  const drawWidth = Math.round(iw*zoomScale), drawHeight = Math.round(ih*zoomScale);
  const x = Math.round((w-drawWidth)/2+panX), y = Math.round((h-drawHeight)/2+panY-4);
  if ($('zoom')) $('zoom').textContent = Math.max(1,Math.round(100*zoomScale))+'%';
  return [x,y,drawWidth,drawHeight];
}

function paintSprite(w,h) {
  ctx.imageSmoothingEnabled = false;
  const {frameWidth:fw,frameHeight:fh,columns,rows,pivot,padding} = result;
  if (sheet) {
    const [x,y,dw,dh] = place(result.width,result.height,w,h,90);
    checker(x,y,dw,dh);
    const u = dw/columns, v = dh/rows;
    const padx = padding*dw/result.width, pady = padding*dh/result.height;
    for (let i=0;i<result.count;i++) {
      const a = x+(i%columns)*u, b = y+Math.floor(i/columns)*v;
      drawSprite(ctx,i,a+padx,b+pady,u-2*padx,v-2*pady);
      if (guides) {
        ctx.strokeStyle = i===frame?'#b599ff':'#9695ae44';
        ctx.strokeRect(Math.round(a)+0.5,Math.round(b)+0.5,Math.round(u),Math.round(v));
      }
    }
    spriteArea = null;
    return;
  }
  const [x,y,dw,dh] = place(fw,fh,w,h,Math.min(118,Math.round(h*0.22)));
  spriteArea = {x,y,dw,dh};
  checker(x,y,dw,dh);
  if (onion && result.count>1 && !sampling) {
    ctx.globalAlpha = 0.26;
    drawSprite(ctx,(frame+result.count-1)%result.count,x,y,dw,dh);
    if (result.count>2) {
      ctx.globalAlpha = 0.16;
      drawSprite(ctx,(frame+1)%result.count,x,y,dw,dh);
    }
    ctx.globalAlpha = 1;
  }
  drawSprite(ctx,frame,x,y,dw,dh);
  if (guides && !sampling) {
    const cx = x+pivot[0]*dw/fw, cy = y+pivot[1]*dh/fh;
    line(cx,y-13,cx,y+dh+13,'#c2b2ff83');
    line(x-13,cy,x+dw+13,cy);
    ctx.fillStyle = '#77e3ce';
    ctx.strokeStyle = '#14151c';
    ctx.beginPath();
    ctx.arc(cx,cy,4.5,0,2*Math.PI);
    ctx.fill();
    ctx.stroke();
    for (const [px,py,sx,sy] of [[x,y,1,1],[x+dw,y,-1,1],[x,y+dh,1,-1],[x+dw,y+dh,-1,-1]]) {
      line(px,py,px+sx*10,py,'#85879d',false);
      line(px,py,px,py+sy*10,'#85879d',false);
    }
  }
  ctx.fillStyle = '#9497ae';
  ctx.font = '12px Consolas, monospace';
  ctx.fillText(dimension(fw,fh)+' px',x,y+dh+23);
}

function paintArt(w,h) {
  const image = pictures[channel] || pictures[opts.mode];
  if (!image) return;
  const count = opts.mode==='tile' && tiled?3:1;
  const [iw,ih] = channel==='source'?result.sourceSize:[result.width,result.height];
  const [x,y,dw,dh] = place(iw*count,ih*count,w,h,opts.mode==='tile'?56:95);
  const scaleX = dw/iw, scaleY = dh/ih;
  ctx.imageSmoothingEnabled = opts.mode==='portrait' || scaleX<1;
  checker(x,y,dw,dh);
  for (let i=0;i<count;i++) {
    for (let j=0;j<count;j++) {
      const left = Math.round(dw*i/count),top = Math.round(dh*j/count);
      ctx.drawImage(image,x+left,y+top,Math.round(dw*(i+1)/count)-left,Math.round(dh*(j+1)/count)-top);
    }
  }
  if (!guides) return;
  const vertical = dx => line(x+dx,y-8,x+dx,y+dh+8);
  const horizontal = dy => line(x-8,y+dy,x+dw+8,y+dy);
  switch (opts.mode) {
    case 'tile':
      if (tiled) {
        for (const i of [1,2]) {
          line(x+dw*i/3,y-8,x+dw*i/3,y+dh+8,'#ffffff56');
          line(x-8,y+dh*i/3,x+dw+8,y+dh*i/3,'#ffffff56');
        }
      }
      break;
    case 'portrait':
      vertical(result.center*scaleX);
      horizontal(result.guide*scaleY);
      break;
    case 'icon': {
      const inset = result.inset*scaleX;
      ctx.setLineDash([6,4]);
      ctx.strokeStyle = '#77e3ce';
      ctx.strokeRect(x+inset,y+inset,dw-2*inset,dh-2*inset);
      ctx.setLineDash([]);
      break;
    }
    case 'slice': {
      const [left,top,right,bottom] = result.borders;
      vertical(left*scaleX);
      vertical(dw-right*scaleX);
      horizontal(top*scaleY);
      horizontal(dh-bottom*scaleY);
      break;
    }
  }
}

function paintAudio(w,h) {
  const {duration,waveform,rate,channels,loop} = result;
  const margin = Math.min(38,w*0.055);
  const width = w-2*margin, height = Math.max(60,Math.min(300,h*0.56));
  const top = Math.round((h-height)/2), mid = top+height/2;
  const elapsed = position(), cursor = Math.min(width,elapsed/duration*width);
  if ($('time')) $('time').textContent = clock(elapsed);
  ctx.fillStyle = '#191b25';
  ctx.fillRect(margin,top,width,height);
  ctx.font = '12px Consolas, monospace';
  ctx.fillStyle = '#a6a8bd';
  ctx.textAlign = 'left';
  ctx.fillText(`${(rate/1000).toFixed(0)} kHz    ${channels===2?t('立体声','Stereo'):t('单声道','Mono')}`,margin,top-15);
  ctx.textAlign = 'right';
  ctx.fillText(clock(duration),margin+width,top-15);
  const divisions = Math.max(4,Math.floor(width/95));
  for (let i=0;i<=divisions;i++) {
    const x = margin+width*i/divisions;
    line(x,top,x,top+height,'#343543',false);
    ctx.textAlign = i===0?'left':i===divisions?'right':'center';
    ctx.fillStyle = '#898ca4';
    ctx.fillText(clock(i*duration/divisions),x,top+height+22);
  }
  for (let i=1;i<6;i++) {
    line(margin,top+height*i/6,margin+width,top+height*i/6,i===3?'#8383a2':'#2b2c38',false);
  }
  if (loop) {
    const fade = Math.max(2,width*loop.crossfadeSamples/result.samples);
    const start = margin+width-fade-width*loop.rotation/result.samples;
    ctx.fillStyle = '#71e8d01f';
    ctx.fillRect(start,top,fade,height);
    line(start,top,start,top+height);
    line(start+fade,top,start+fade,top+height);
  }
  const bars = Math.floor(width/3);
  for (let i=0;i<bars;i++) {
    const lo = Math.floor(i*waveform.length/bars),hi = Math.ceil((i+1)*waveform.length/bars);
    const amplitude = Math.max(...waveform.slice(lo,hi));
    const x = i*width/bars;
    ctx.fillStyle = x<cursor?'#70e1d1':original?'#8d97b3':'#a896fb';
    const a = Math.max(1,Math.min(1,amplitude)*height*0.47);
    ctx.fillRect(margin+x,mid-a,2,2*a);
  }
  line(margin+cursor,top-5,margin+cursor,top+height+5,'#f0f0fa',false);
  ctx.fillStyle = '#f0f0fa';
  ctx.fillRect(margin+cursor-3,top-5,6,6);
}

function paint() {
  if (!result || !asset) return;
  const w = canvas.clientWidth,h = canvas.clientHeight,dpr = window.devicePixelRatio || 1;
  if (w<=0 || h<=0) return;
  if (canvas.width!==Math.round(w*dpr) || canvas.height!==Math.round(h*dpr)) {
    canvas.width = Math.round(w*dpr);
    canvas.height = Math.round(h*dpr);
  }
  ctx.setTransform(dpr,0,0,dpr,0,0);
  ctx.clearRect(0,0,w,h);
  ctx.save();
  if (asset.module==='sprite') paintSprite(w,h);
  else if (asset.module==='art') paintArt(w,h);
  else paintAudio(w,h);
  ctx.restore();
  canvas.style.cursor = sampling?'crosshair':asset.module==='audio'?'pointer':dragging?'grabbing':'grab';
}

function adjustZoom(multiplier) {
  zoom = Math.max(0.04,Math.min(16,zoom*multiplier));
  paint();
}

function fit() {
  zoom = 1;
  panX = panY = 0;
  paint();
}

function seek(event) {
  const margin = Math.min(38,canvas.clientWidth*0.055);
  const percent = (event.offsetX-margin)/(canvas.clientWidth-2*margin);
  stopSound();
  audioPosition = Math.max(0,Math.min(1,percent))*buffer.duration;
  if (playing) startSound();
  paint();
}

function pickColor(ev) {
  if (!spriteArea) return;
  const {x,y,dw,dh} = spriteArea;
  const u = (ev.offsetX-x)/dw,v = (ev.offsetY-y)/dh;
  if (u<0 || u>=1 || v<0 || v>=1) return;
  const sample = document.createElement('canvas');
  sample.width = sample.height = 1;
  const pen = sample.getContext('2d');
  const sx = (frame%result.columns)*result.previewWidth+Math.floor(u*result.previewWidth);
  const sy = Math.floor(frame/result.columns)*result.previewHeight+Math.floor(v*result.previewHeight);
  pen.drawImage(pictures.sheet,sx,sy,1,1,0,0,1,1);
  const color = pen.getImageData(0,0,1,1).data;
  if (!color[3]) { toast(t('请在不透明区域取色','Pick an opaque pixel.')); return; }
  $('toast').hidden = true;
  opts.color = '#'+Array.from(color.slice(0,3),n=>n.toString(16).padStart(2,'0')).join('');
  sampling = original = false;
  bar();
  inspector();
  schedule();
}

canvas.addEventListener('wheel',event=>{
  if (asset?.module==='audio') return;
  event.preventDefault();
  adjustZoom(event.deltaY<0?1.12:1/1.12);
},{passive:false});
canvas.onpointerdown = ev=>{
  if (!result || loading) return;
  if (sampling) {pickColor(ev); return;}
  if (asset.module==='audio') {seek(ev); return;}
  dragging = [ev.offsetX-panX,ev.offsetY-panY];
  canvas.setPointerCapture(ev.pointerId);
};
canvas.onpointermove = ev=>{
  if (!dragging) return;
  panX = ev.offsetX-dragging[0];
  panY = ev.offsetY-dragging[1];
  paint();
};
canvas.onlostpointercapture = ()=>{dragging = null;paint();};
new ResizeObserver(paint).observe(canvas);

let rendering = false, queued = null, autoPlay = false;

function requestBody(preview=true) {
  return {asset:asset.id, options:structuredClone(opts), index, variant:original?0:variant, original:preview && original};
}

async function loadPicture(src) {
  const image = new Image();
  image.src = src;
  await image.decode();
  return image;
}

async function decodeResult(info,kind) {
  if (kind==='sprite') return {sheet:await loadPicture(info.base+info.image)};
  if (kind==='art') {
    const entries = await Promise.all(Object.entries(info.files).map(async ([name,path])=>
      [name,await loadPicture(info.base+path)]));
    return Object.fromEntries(entries);
  }
  if (!audioContext) {
    audioContext = new AudioContext({sampleRate:48000});
    gain = audioContext.createGain();
    gain.gain.value = volume;
    gain.connect(audioContext.destination);
  }
  const response = await fetch(info.base+info.file);
  if (!response.ok) throw new Error(t('音频预览已过期','Audio preview expired.'));
  return {sound:await audioContext.decodeAudioData(await response.arrayBuffer())};
}

async function flush() {
  if (rendering || !queued) return;
  const {id,body} = queued;
  queued = null;
  rendering = true;
  try {
    const info = await api('preview',body);
    if (id!==previewId) return;
    const decoded = await decodeResult(info,body.options.module);
    if (id!==previewId) return;
    result = info;
    pictures = decoded;
    buffer = decoded.sound;
    audioPosition = 0;
    if (asset.module==='sprite') {
      frame = Math.min(frame,result.count-1);
      playing = autoPlay && !sheet && !sampling && result.count>1;
      previousFrame = performance.now();
    }
    if (asset.module==='art' && !pictures[channel]) channel = opts.mode;
    message('');
    dirty = false;
    timeline();
    paint();
    document.body.dataset.ready = 'true';
  } catch (error) {
    if (id!==previewId) return;
    pause();
    result = null;
    timeline();
    dirty = true;
    message(icon('warn')+text(problem(error)));
  } finally {
    rendering = false;
    if (id===previewId) {
      loading = false;
      refreshStatus();
    }
    if (queued) flush();
  }
}

function schedule(delay=0,clear=false) {
  const id = ++previewId;
  clearTimeout(previewTimer);
  queued = null;
  if (!loading) autoPlay = playing;
  pause();
  loading = true;
  dirty = false;
  if (clear || !result) {
    result = null;
    buffer = null;
    pictures = {};
    ctx.clearRect(0,0,canvas.width,canvas.height);
    message(text(t('正在生成预览…','Rendering preview…')));
    timeline();
  }
  refreshStatus();
  previewTimer = setTimeout(()=>{
    queued = {id,body:requestBody()};
    flush();
  },delay);
}

function updateLayout(reset=false) {
  header();
  library();
  bar();
  inspector(reset);
  timeline();
  paint();
}

function selectAsset(item) {
  if (!item) return;
  $('toast').hidden = true;
  pause();
  asset = item;
  lastAsset.set(item.module,item.id);
  collapsed.delete(item.module);
  if (!preferences.has(item.id)) preferences.set(item.id,structuredClone(item.options));
  opts = preferences.get(item.id);
  index = variant = frame = 0;
  original = sheet = sampling = false;
  channel = opts.mode || 'tile';
  panX = panY = 0;
  zoom = 1;
  result = null;
  pictures = {};
  playing = autoPlay = item.module==='sprite';
  updateLayout(true);
  document.querySelector('.asset.current')?.scrollIntoView({block:'nearest'});
  schedule(0,true);
}

function setOption(key,value,delay=0) {
  const old = opts[key];
  if (old === value) return;
  opts[key] = value;
  const rebuild = ['key','trim','normalize','mode','character','reference','align','color','fps'].includes(key)
    || (key==='pixel' && (old===1 || value===1))
    || (key==='variants' && (old===0 || value===0));
  if (key==='mode') {
    channel = value;
    variant = 0;
    fit();
  }
  if (key==='reference') opts.guide = {top:10,middle:50,feet:90}[value];
  if (key==='variants') variant = Math.min(variant,value);
  const returnToResult = original || sampling;
  original = sampling = false;
  if (rebuild) inspector();
  if (returnToResult || key==='mode') bar();
  if (key==='fps' && asset.kind!=='video' && !returnToResult && result && !loading) {
    timeline();
    refreshStatus();
    return;
  }
  schedule(delay,key==='mode');
}

function modal(title,body,symbol='help',extra='') {
  html('dialog',`<div class="space"><div class="title">${icon(symbol)}<h2>${text(title)}</h2></div>
    ${tool('close','cross',t('关闭','Close'))}</div>${body}
    <div class="row actions">${extra}${button('close','',t('完成','Done'),'primary')}</div>`);
  $('dialog').showModal();
}

function showHelp() {
  modal(t('工作台使用帮助','Using the workbench'),[
    [t('导入与演示','Import & demo'),t('先选上方工具，再用左侧按钮导入文件或文件夹。序列图按文件名中的数字排序。生成演示素材会在 Demo 中写入一套新样例。','Select a tool and import files or a folder. Images sort by number. Generate demo writes a new sample set under Demo.')],
    [t('精灵图集','Sprites'),t('开启纯色抠底后可用吸管从原图取色。Pixel Snap 将每个像素块重采样成一个像素。空格播放或暂停，方向键逐帧，滚轮缩放，拖动画布平移。','Enable the color key and sample a source pixel. Pixel Snap reduces each block to one pixel. Space toggles playback. Arrow keys step through frames. Scroll to zoom and drag to pan.')],
    [t('贴图与 UI','Textures & UI'),t('在参数面板切换无缝贴图、立绘、图标与九宫格。底部选择材质通道或批量图片。导出应用于整组。','Choose the tile, portrait, icon or 9-slice tool in Parameters. Select a map or batch member below the canvas. Export includes the entire batch.')],
    [t('音频车间','Audio'),t('点击波形定位，选择变体试听。短于 400 ms 的音效使用 RMS 电平。BGM 导出已处理的循环段。','Click the waveform to seek and select a variation to audition. Clips under 400 ms use RMS. BGM export contains the processed loop region.')],
    [t('导出','Export'),t('右下角文件夹按钮选择目录。每次导出生成独立子目录。包内说明文档包含引擎 JSON 的字段与接入方法。','Choose the destination with the folder button. Each export creates a new subfolder. See the included guide for engine JSON fields and integration.')]
  ].map(([title,detail])=>`<h3>${title}</h3><p>${detail}</p>`).join(''));
}

function setBusy(value) {
  busy = value;
  document.querySelector('.workspace').inert = value;
  $('header').inert = value;
  refreshStatus();
}

async function pick(action) {
  if (!window.pywebview?.api?.pick) {
    toast(t('请在桌面应用内选择文件','Use the desktop app to open the native picker.'));
    return;
  }
  setBusy(true);
  try {
    const response = await window.pywebview.api.pick(asset.module,action);
    if (response.cancelled) return;
    if (response.error) throw response.error;
    if (action==='output') {
      outputPath = response.output;
      toast(outputPath);
    } else {
      assets.unshift(...response.assets);
      selectAsset(response.assets[0]);
    }
  } finally { setBusy(false); }
}

let published = '';
async function publish(demo) {
  if (!demo && (!result || dirty || loading || sampling)) return;
  setBusy(true);
  pause();
  const title = demo?t('正在合成演示素材…','Synthesizing demo assets…'):t('正在导出…','Exporting…');
  message(text(title));
  try {
    const data = await api(demo?'demo':'export',demo?{}:requestBody(false));
    published = data.directory;
    if (demo) {
      const module = asset.module;
      for (const item of assets) if (item.sample) preferences.delete(item.id);
      assets = data.assets;
      selectAsset(assets.find(item=>item.sample && item.module===module));
    }
    const details = demo ? t('已生成一套可编辑的离线样例。','Generated a new set of editable local samples.')
      : t(`已保存 ${data.files.length} 个文件，用时 ${data.seconds} 秒。`,`Saved ${data.files.length} files in ${data.seconds} s.`);
    modal(demo?t('演示素材已生成','Demo assets generated'):t('导出完成','Export complete'),
      `<p>${details}</p><div class="path">${text(published)}</div>`+
      (demo?'':`<div class="filelist scroll">${data.files.map(text).join('<br>')}</div>`),
      'check',button('copy','copy',t('复制路径','Copy path'),'btn'));
  } finally {
    if (!loading) message('');
    setBusy(false);
  }
}

async function act(action) {
  switch (action) {
    case 'files': case 'folder': case 'output': await pick(action); break;
    case 'reset':
      preferences.delete(asset.id);
      selectAsset(asset);
      break;
    case 'play':
      if (loading || !result) break;
      if (playing) pause();
      else {
        playing = true;
        previousFrame = performance.now();
        if (asset.module==='audio') await startSound();
        else if (sheet) { sheet = false; bar(); fit(); }
        playbackIcon();
      }
      break;
    case 'loop':
      if (voice) {
        const pos = position();
        audioStart = audioContext.currentTime-pos;
        voice.loop = !repeating;
      }
      repeating = !repeating;
      timeline();
      break;
    case 'previousImage': case 'nextImage':
      index = (index+asset.count+(action==='previousImage'?-1:1))%asset.count;
      schedule();
      break;
    case 'prev': case 'next':
      pause(); moveTo(frame+(action==='prev'?-1:1)); break;
    case 'onion':
      onion = !onion;
      if (sheet) { sheet = false; bar(); }
      timeline(); paint(); break;
    case 'guides':
      guides = !guides;
      bar(); timeline(); paint(); break;
    case 'original':
      original = !original;
      sampling = false;
      bar(); inspector(); schedule(); break;
    case 'eyedropper':
      pause();
      sampling = original = !sampling;
      sheet = false;
      if (sampling) toast(t('单击原图选择背景色，Esc 取消','Click the source background. Esc cancels.'));
      else $('toast').hidden = true;
      bar(); inspector(); schedule(); break;
    case 'minus': adjustZoom(0.8); break;
    case 'plus': adjustZoom(1.25); break;
    case 'actual': adjustZoom(1/zoomScale); break;
    case 'fit': fit(); break;
    case 'export': await publish(false); break;
    case 'demo': await publish(true); break;
    case 'close': $('dialog').close(); break;
    case 'help': showHelp(); break;
    case 'copy':
      await navigator.clipboard.writeText(published);
      document.querySelector('[data-action="copy"]').innerHTML = icon('check')+t('已复制','Copied');
      break;
  }
}

document.addEventListener('click',async event=>{
  const btn = event.target.closest('button');
  if (!btn || busy || btn.disabled) return;
  const d = btn.dataset;
  try {
    if (d.action) await act(d.action);
    else if (d.language) {
      language = d.language;
      updateLayout();
      if (dirty) schedule();
      await api('language/'+language,{});
    } else if (d.module) {
      if (d.module!==asset.module) selectAsset(assets.find(x=>x.id===lastAsset.get(d.module))||assets.find(x=>x.module===d.module));
    } else if (d.asset) selectAsset(assets.find(x=>x.id===d.asset));
    else if (d.fold) {
      if (collapsed.has(d.fold)) collapsed.delete(d.fold); else collapsed.add(d.fold);
      library();
    } else if (d.choice==='view') {
      if (asset.module==='sprite') {
        sheet = d.value==='sheet';
        if (sheet) { pause(); sampling = false; }
      } else if (opts.mode==='tile') tiled = d.value==='tiles';
      else channel = d.value;
      bar(); fit(); refreshStatus();
    } else if (d.choice) setOption(d.choice,d.value);
    else if (d.frame!==undefined) { pause(); moveTo(+d.frame); }
    else if (d.channel) { channel=d.channel; timeline(); paint(); }
    else if (d.index!==undefined) { index = +d.index; schedule(); }
    else if (d.variant!==undefined) {
      original = false;
      variant = +d.variant;
      bar(); schedule();
    }
  } catch (error) {
    toast(problem(error));
  }
});

document.addEventListener('input',event=>{
  const input = event.target;
  if (input.type==='number' && opts?.mode==='slice' && input.value && input.validity.valid) {
    setOption(input.dataset.option,+input.value,135);
  }
  if (input.type!=='range') return;
  const value = +input.value;
  input.style.setProperty('--p',(100*(value-input.min)/(input.max-input.min))+'%');
  if (input.id==='scrub') { pause(); moveTo(value); }
  else if (input.id==='volume') {
    volume = value;
    if (gain) gain.gain.value = volume;
  } else if (input.dataset.option) {
    input.closest('label').querySelector('output').textContent = value+(input.dataset.unit || '');
    setOption(input.dataset.option,value,asset.module==='audio'?250:115);
  }
});

document.addEventListener('change',event=>{
  const input = event.target, d = input.dataset;
  if (input.id==='fps') setOption('fps',+input.value);
  else if (d.list) {
    const values = all('[data-list="'+d.list+'"]:checked').map(it=>it.value);
    if (!values.length && d.list==='formats') {
      input.checked = true;
      toast(t('请保留一种音频格式','Select at least one audio format.'));
      return;
    }
    opts[d.list] = values;
    refreshStatus();
  } else if (d.snap!==undefined) setOption('pixel',input.checked?2:1);
  else if (d.option && input.type!=='range') {
    let value = input.value;
    if (input.type==='checkbox') value = input.checked;
    if (input.type==='number') {
      if (!input.value || !input.validity.valid) {
        input.value = opts[d.option];
        toast(t(`请输入 ${input.min} 到 ${input.max} 之间的有效数值`,`Enter a valid value from ${input.min} to ${input.max}.`));
        return;
      }
      value = +input.value;
    }
    setOption(d.option,value);
  }
});

document.addEventListener('keydown',event=>{
  if ($('dialog').open || busy || !asset) return;
  if (event.key==='Escape' && sampling) {act('eyedropper'); return;}
  if (event.target.matches('input,select,textarea')) return;
  if (event.code==='Space' && asset.module!=='art') {
    event.preventDefault();
    if (!event.repeat) act('play');
  }
  if (asset.module==='sprite' && ['ArrowLeft','ArrowRight'].includes(event.key)) {
    event.preventDefault();
    act(event.key==='ArrowLeft'?'prev':'next');
  }
});

async function boot() {
  message(t('正在载入素材…','Loading assets…'));
  try {
    const state = await api('state');
    language = state.language;
    outputPath = state.output;
    assets = state.assets;
    version = state.version;
    selectAsset(assets[0]);
    requestAnimationFrame(tick);
  } catch (error) { message(icon('warn')+text(problem(error))); }
}
boot();
