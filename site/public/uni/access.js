// Public release metadata only. No activation, device or model credentials.
const downloads = [
  {
    "platform": "mac",
    "file": "Uni-0.4.0-Mac-arm64.dmg",
    "sha": "e8c0207ea9fb6899b7b94437a98d2684cb5ebcba9226041e456050724184bde5",
    "bytes": 136467924
  },
  {
    "platform": "win",
    "file": "Uni-0.4.0-Windows-x64.zip",
    "sha": "4539cda3274e4d0edb0be144b06b8ed6e1a25db8b376325b1566d7c2f142e6b7",
    "bytes": 161959329
  }
];
for (const item of downloads) {
  const button = document.querySelector('[data-download="'+item.platform+'"]');
  const version = /^Uni-(\d+\.\d+\.\d+)-/.exec(item.file)?.[1];
  if (!version) continue;
  const label = button.querySelector('[data-label]');
  label.textContent = '下载';
  const details = button.querySelector('[data-detail]');
  details.textContent += ' · '+Math.round(item.bytes / 1000000)+' MB';
  button.disabled = false;
  button.addEventListener('click',()=>{
    const target = 'https://ensureok.ai/uni-downloads/' + version + '/' + item.file;
    window.location.assign(target);
    document.getElementById('download-status').textContent='正在请求 '+ item.file +'。若下载未开始，请稍后重试。';
  });
  const entry=document.createElement('p');
  const name = document.createElement('b');
  name.textContent=item.platform==='mac'?'macOS':'Windows';
  const hash=document.createElement('code');
  hash.textContent=item.sha;
  entry.append(name,hash);
  document.getElementById('checksums').append(entry);
}

// Group invitations are fragment-only. Keep them out of history, storage, analytics and form fields.
(() => {
  const box = document.getElementById('group-entry');
  const copy = document.getElementById('copy-join');
  const status = document.getElementById('join-status');
  const message = document.getElementById('download-status');
  const regular = message.textContent;
  let current = '';
  function receive() {
    if (!location.hash.startsWith('#join=')) return;
    const value = location.hash.slice(6);
    history.replaceState(null, '', location.pathname + '#download');
    current = /^UNI-G2\.[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\.[\w-]{43}$/.test(value) ? value : '';
    box.hidden = false;
    copy.disabled = !current;
    status.textContent = current ? '链接最长有效 24 小时。仅限同一订阅下的设备。' : '链接不完整，请让负责人重新发送组织链接。';
    // The site may still be serving an earlier channel. Do not offer incompatible installers to invitees.
    let supported = 0;
    for (const item of downloads) {
      const platform = document.querySelector('[data-download="' + item.platform + '"]');
      const match = /^Uni-(\d+)\.(\d+)\.(\d+)-/.exec(item.file);
      platform.disabled = !match || (+match[1] === 0 && +match[2] < 6);
      platform.querySelector('[data-label]').textContent = platform.disabled ? '不兼容' : '下载';
      if (!platform.disabled) supported++;
    }
    message.textContent = supported ? regular : '本站当前安装包尚不支持组织链接。请向管理员领取 0.6.0 或更新的内测版。';
    document.getElementById('download').scrollIntoView({behavior:'instant'});
  }
  copy.addEventListener('click', async () => {
    if (!current) return;
    const code = current;
    try {
      await navigator.clipboard.writeText(code);
      if (current === code) status.textContent = '已复制。请打开桌面版，在「我是成员」粘贴入组码。';
    } catch {
      if (current === code) status.textContent = '未能写入剪贴板。也可在桌面版直接粘贴群里收到的完整链接。';
    }
  });
  window.addEventListener('hashchange', receive);
  receive();
})();
