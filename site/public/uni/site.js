'use strict';

(() => {
  const q = (selector) => document.querySelector(selector);
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');

  const ripples = q('#tide g');
  for (let n = 0; n < 62; n++) {
    const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    const t = n / 61;
    const wave = Math.sin(t * Math.PI);
    path.setAttribute('d', [
      'M -50 ' + (115 + t * 328),
      'C 150 ' + (80 + t * 393) + ' 258 ' + (565 - t * 304) + ' 535 ' + (454 + t * 32),
      'S 866 462 1075 ' + (401 + t * 52),
      'C 1380 ' + (503 - t * 423) + ' 1400 ' + (125 + t * 305) + ' 1650 ' + (78 + t * 456),
    ].join(' '));
    path.setAttribute('opacity', String(0.16 + wave * 0.37));
    ripples.append(path);
  }

  // This example stays on the device. The five stops share one task and one approval history.
  const events = [
    {
      phase: '已派单',
      actor: '林',
      speech: '请按已验收数量核算尾款，列出单价和预付款。',
      response: '已派给苏禾，我会跟进。',
      detail: '我会在 14:00 提醒她汇报进度，结果交给你验收。',
      action: '查看进度',
    },
    {
      phase: '跟进中',
      actor: '苏',
      speech: '已核对 96 件，还有 2 件缺补验记录。',
      response: '到了跟进时间，我已提醒苏禾。',
      detail: '她会先按已验收的 96 件计算，另外两件等补验后再确认。',
      action: '查看交件',
    },
    {
      phase: '待验收',
      actor: '苏',
      speech: '96 件 × 120 元 − 预付款 3,000 元，尾款 8,520 元。',
      response: '苏禾已交件，等你验收。',
      detail: '两件补验记录刚到。若要把这两件计入尾款，请退回并说明修改要求。',
      action: '退回重做',
    },
    {
      phase: '待重做',
      actor: '林',
      speech: '另两件已补验通过，请按 98 件重算并注明差额。',
      response: '已退回苏禾，保留第一版记录。',
      detail: '我把修改要求带回了原任务。苏禾提交新结果后，我会再通知你。',
      action: '查看复交',
    },
    {
      phase: '待验收',
      actor: '苏',
      speech: '98 件 × 120 元 − 预付款 3,000 元，尾款 8,760 元。',
      response: '苏禾已复交，尾款增加 240 元。',
      detail: '本次补计了 2 件，每件 120 元。请核对金额并确认是否验收。',
      action: '确认验收',
    },
    {
      phase: '已验收',
      actor: '林',
      speech: '尾款 8,760 元，金额核对无误，确认验收。',
      response: '验收完成，已通知苏禾。',
      detail: '两次提交和你的修改意见都保存在这项任务中。',
      action: '重新体验',
    },
  ];
  const steps = Array.from(document.querySelectorAll('.track button'));
  const conversation = q('#conversation');
  const advance = q('#advance');
  const play = q('#auto');
  let index = 0;
  let timeout;
  const last = events.length - 1;
  const show = (position) => {
    index = position;
    const item = events[index];
    q('#phase').textContent = item.phase;
    q('#speech').textContent = item.speech;
    q('#initial').textContent = item.actor;
    q('.person').classList.toggle('assistant', item.actor === '苏');
    q('#response').textContent = item.response;
    q('#detail').textContent = item.detail;
    advance.firstChild.textContent = item.action + ' ';
    q('#advance use').setAttribute('href', index === last ? '#restart' : '#arrow');
    steps.forEach((step, i) => {
      step.classList.toggle('complete', i < index);
      if (i === index) step.setAttribute('aria-current', 'step');
      else step.removeAttribute('aria-current');
    });
    if (!reduced.matches && conversation.animate) {
      conversation.animate(
        [{ opacity: 0.25, transform: 'translateY(6px)' }, { opacity: 1, transform: 'translateY(0)' }],
        { duration: 305, easing: 'ease-out' },
      );
    }
  };
  const stop = () => {
    clearTimeout(timeout);
    timeout = undefined;
    play.textContent = '自动播放';
  };
  const start = () => {
    stop();
    if (index === last) show(0);
    play.textContent = '暂停播放';
    timeout = setTimeout(() => {
      show(index + 1);
      if (index === last) stop();
      else start();
    }, 4500);
  };
  steps.forEach((el, i) => el.addEventListener('click', () => {
    stop();
    show(i);
  }));
  advance.addEventListener('click', () => {
    stop();
    show((index + 1) % events.length);
  });
  play.addEventListener('click', () => timeout ? stop() : start());
  q('#play-demo').addEventListener('click', () => {
    show(0);
    start();
  });
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) stop();
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') stop();
  });
  if ('IntersectionObserver' in window) {
    const observer = new IntersectionObserver(([entry]) => {
      if (!entry.isIntersecting) stop();
    });
    observer.observe(q('#demo'));
  }
})();
