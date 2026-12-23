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
  const label = button.querySelector('[data-label]');
  label.textContent = '下载';
  const details = button.querySelector('[data-detail]');
  details.textContent += ' · '+Math.round(item.bytes / 1000000)+' MB';
  button.disabled = false;
  button.addEventListener('click',()=>{
    const target='https://ensureok.ai/uni-downloads/0.4.0/'+item.file;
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
