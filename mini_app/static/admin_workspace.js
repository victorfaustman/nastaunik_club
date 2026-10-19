// Keep the original CMS, add one navigation shell and conflict-safe saves.
(() => {
  const versions = window.NASTAUNIK_EDIT_VERSIONS || {};
  const fields = {material_save: ['material', 'id'], course_save: ['course', 'course_id'], course_lesson_save: ['lesson', 'lesson_id'], course_block_save: ['block', 'block_id'], course_module_save: ['module', 'module_id']};
  const actions = new Set(['/admin/action', '/public-learning/action', '/learning/action', '/learning/material/action']);
  const queues = new Map(), blocked = new Set();
  const formKey = body => { const spec = fields[body.get('action')], id = spec && Number(body.get(spec[1])); return spec && Number.isSafeInteger(id) && id > 0 ? `${spec[0]}:${id}` : null; };
  function updateForms(key, version) {
    versions[key] = version;
    document.querySelectorAll('form').forEach(form => {
      if (formKey(new FormData(form)) !== key) return;
      let input = form.querySelector('input[name="__edit_version"]');
      if (!input) { input = document.createElement('input'); input.type = 'hidden'; input.name = '__edit_version'; form.append(input); }
      input.value = version; form.dataset.editKey = key;
    });
  }
  Object.entries(versions).forEach(([key, version]) => updateForms(key, version));
  function downloadDraft() {
    const values = [...document.forms].map(form => ({key: form.dataset.editKey || '', values: [...new FormData(form)].filter(([name, value]) => typeof value === 'string' && name !== '__edit_version')}));
    document.querySelectorAll('[contenteditable="true"]').forEach((editor, i) => values.push({editor: editor.id || i, html: editor.innerHTML}));
    const draft = {page: location.pathname + location.search, savedAt: new Date().toISOString(), forms: values, note: 'Файлы в этот черновик не включены; исходные файлы сохраняйте отдельно.'};
    const url = URL.createObjectURL(new Blob([JSON.stringify(draft, null, 2)], {type: 'application/json'}));
    const a = document.createElement('a'); a.href = url; a.download = 'nastaunik-draft-' + Date.now() + '.json'; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  window.showAdminWorkspaceConflict = (message, localDraft) => {
    let notice = document.getElementById('workspace-save-conflict');
    if (!notice) {
      notice = document.createElement('section'); notice.id = 'workspace-save-conflict'; notice.className = 'workspace-save-conflict'; notice.setAttribute('role', 'alert');
      const text = document.createElement('p'); text.className = 'workspace-conflict-text';
      const save = document.createElement('button'); save.type = 'button'; save.textContent = 'Скачать мой черновик'; save.onclick = downloadDraft;
      const reload = document.createElement('button'); reload.type = 'button'; reload.textContent = 'Перечитать страницу'; reload.onclick = () => { if (confirm('Перечитать серверную версию? Сначала скачайте свой черновик. Выбранные файлы в черновик не входят.')) location.reload(); };
      notice.append(text, save, reload); document.querySelector('main')?.prepend(notice);
    }
    notice.querySelector('p').textContent = message;
    if (localDraft) {
      const save = notice.querySelector('button');
      save.textContent = 'Скачать найденный черновик';
      save.onclick = () => { const url = URL.createObjectURL(new Blob([JSON.stringify(localDraft, null, 2)], {type: 'application/json'})); const a = document.createElement('a'); a.href = url; a.download = 'nastaunik-recovered-draft.json'; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000); };
    }
  };
  const nativeFetch = window.fetch.bind(window);
  window.fetch = (url, opts = {}) => {
    let endpoint; try { endpoint = new URL(typeof url === 'string' || url instanceof URL ? url : url.url, location.href); } catch (_) { return nativeFetch(url, opts); }
    const body = opts.body;
    if (endpoint.origin !== location.origin || ![...actions].some(path => endpoint.pathname.endsWith(path)) || !(body instanceof FormData)) return nativeFetch(url, opts);
    const key = formKey(body);
    if (!key) return nativeFetch(url, opts);
    const run = async () => {
      if (blocked.has(key)) throw Error('Сначала перечитайте актуальную версию, сохранив свой черновик.');
      const copy = new FormData(); for (const [name, value] of body) copy.append(name, value);
      copy.set('__edit_version', versions[key] || '');
      const response = await nativeFetch(url, {...opts, body: copy});
      if (response.status === 409) {
        blocked.add(key);
        window.showAdminWorkspaceConflict('В другой вкладке уже сохранены изменения. Ваш текст не перезаписан. Скачайте черновик, затем перечитайте страницу.');
        throw Error('Конфликт версий. Ваш черновик сохранён в этом браузере.');
      }
      if (response.ok && response.headers.get('Content-Type')?.includes('application/json')) {
        try { const result = await response.clone().json(); if (result._edit_key && result._edit_version) updateForms(result._edit_key, result._edit_version); } catch (_) {}
      }
      return response;
    };
    const pending = (queues.get(key) || Promise.resolve()).catch(() => {}).then(run);
    queues.set(key, pending);
    pending.finally(() => { if (queues.get(key) === pending) queues.delete(key); }).catch(() => {});
    return pending;
  };
  window.addEventListener('submit', event => {
    const form = event.target, key = form.dataset.editKey;
    if (!key) return;
    if (blocked.has(key)) { event.preventDefault(); event.stopImmediatePropagation(); window.showAdminWorkspaceConflict('Сохранение остановлено: серверная версия уже изменилась. Скачайте черновик и перечитайте страницу.'); return; }
    if (queues.has(key) && !form.__workspaceSubmitting) {
      event.preventDefault();
      event.stopImmediatePropagation();
      const submitter = event.submitter;
      queues.get(key).then(() => { if (blocked.has(key)) return; form.__workspaceSubmitting = true; form.requestSubmit(submitter || undefined); form.__workspaceSubmitting = false; }).catch(() => {});
    }
  }, true);
  window.addEventListener('beforeunload', event => {
    if (!queues.size) return;
    event.preventDefault(); event.returnValue = '';
  });

  let embedded = false; try { embedded = window.self !== window.top; } catch (_) { embedded = true; }
  document.body.classList.add('workspace-admin');
  if (embedded) { document.body.classList.add('workspace-admin-embedded'); return; }
  const main = document.querySelector('main'); if (!main) return;
  main.classList.add('workspace-admin-main');
  const header = document.createElement('header'); header.className = 'workspace-admin-header';
  const brand = document.createElement('a'); brand.href = '/'; brand.textContent = '✦ Nastaŭnik';
  const label = document.createElement('span'); label.textContent = 'Управление обучением';
  header.append(brand, label);
  const sidebar = document.createElement('nav'); sidebar.className = 'workspace-admin-sidebar'; sidebar.setAttribute('aria-label', 'Управление обучением');
  const base = new URL(location.href); base.search = ''; base.hash = '';
  const current = new URLSearchParams(location.search), section = current.get('section');
  const active = section === 'visitors' ? 'visitors' : section === 'tracks' ? 'tracks' : section === 'consultations' ? 'consultations' : section === 'courses' || current.has('course') || current.has('lesson') ? 'courses' : current.get('analytics') === '1' ? 'analytics' : 'materials';
  const links = [['materials', '▤', 'Материалы', {}], ['courses', '◫', 'Курсы', {section:'courses'}], ['tracks', '◇', 'Треки', {section:'tracks'}], ['consultations', '♡', 'Консультации', {section:'consultations'}], ['visitors', '↗', 'Посещаемость', {section:'visitors'}], ['analytics', '◉', 'Статистика материалов', {analytics:'1'}]];
  for (const [id, icon, title, params] of links) {
    const link = document.createElement('a'), url = new URL(base); url.search = new URLSearchParams(params).toString(); link.href = url.pathname + url.search;
    const mark = document.createElement('span'); mark.textContent = icon; mark.setAttribute('aria-hidden', 'true'); link.append(mark, title);
    if (id === active) { link.className = 'active'; link.setAttribute('aria-current', 'page'); }
    sidebar.append(link);
  }
  document.body.prepend(header, sidebar);
})();
