'use strict';

(() => {
  const q = (selector) => document.querySelector(selector);
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');

  // Synthetic four-seat pilot. See hub/auto-follow.test.ts. No team data is read or sent.
  const events = [
    {
      phase: '已授权',
      actor: '林',
      speech: '本次活动总投入控制在 12 万元内，至少拿到 80 条合格线索。',
      response: '我来分派任务，核对预算、人手和获客方案。',
      detail: '财务核预算，人力排班，市场做方案。每人确认同步自己的工作成果就行，无需另填汇报表。',
      action: '查看冲突',
    },
    {
      phase: '有冲突',
      actor: '市场',
      speech: '市场初稿报价 10 万元，需 15 人日，预计 120 条线索。',
      response: '超出 1 万元，缺 5 人日。我只请市场修订。',
      detail: '财务确认固定支出 3 万元，余下 9 万元。人力仅有 10 人日。预计数量也不能代替最低承诺。',
      action: '查看修订',
    },
    {
      phase: '待补足',
      actor: '市场',
      speech: '市场已将报价降到 8 万元，需 9 人日，保底 68 条。',
      response: '预算和人手已满足，保底还差 12 条。',
      detail: '我把差额发给了市场。财务和人力的成果继续有效，两边都不用重新提交。',
      action: '查看定稿',
    },
    {
      phase: '已批准',
      actor: '林',
      speech: '新报价 8.6 万元，需 10 人日，保底 80 条。我已核对，批准执行。',
      response: '含固定支出共 11.6 万元，已通知相关岗位。',
      detail: '财务核实际支出，人力核投入，市场核合格线索。收到结果后，我会再对照批准的方案。',
      action: '查看执行',
    },
    {
      phase: '补件中',
      actor: '市场',
      speech: '市场已完成去重，当前有 78 条合格线索。',
      response: '我已分别通知财务和市场，人力不用重报。',
      detail: '实支 12.1 万元，财务需核查超出的 1,000 元。市场需补足 2 条线索。人力投入 10 人日，符合计划。',
      action: '查看验收',
    },
    {
      phase: '已验收',
      actor: '林',
      speech: '退款已到账，线索已补齐。我已核对原件，确认验收。',
      response: '总支出 11.6 万元，投入 10 人日，合格线索 80 条。',
      detail: '你只在分工、批准和验收时做了决定。两次修订和执行后的补件，由我直接联系相应岗位。',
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
    q('#demo').classList.toggle('accepted', index === last);
    q('#speech').textContent = item.speech;
    q('#initial').textContent = item.actor;
    q('.person').classList.toggle('assistant', item.actor === '市场');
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
    play.setAttribute('aria-pressed', 'false');
  };
  const start = () => {
    stop();
    if (index === last) show(0);
    play.textContent = '暂停播放';
    play.setAttribute('aria-pressed', 'true');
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
