// Fenomen's learning ergonomics, adapted to Nastaŭnik's existing account/access APIs.
(() => {
  if (typeof state === 'undefined' || window.NASTAUNIK_WORKSPACE) return;
  window.NASTAUNIK_WORKSPACE = true;
  const isWeb = Boolean(window.NASTAUNIK_SITE);
  const read = (key, fallback = null) => { try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch (_) { return fallback; } };
  const prefix = () => `nastaunik:workspace:v1:${state.data?.user?.telegram_id || 'guest'}:${state.testMode || 'real'}:`;
  const write = (key, value) => { if (previewMode) return; try { localStorage.setItem(prefix() + key, JSON.stringify(value)); } catch (_) {} };
  const statusOf = (item, course) => course ? item.completed ? 'done' : item.started ? 'started' : 'new' : item.viewed ? 'done' : 'new';
  const options = (pairs, value) => pairs.map(([id, label]) => `<option value="${id}" ${id === value ? 'selected' : ''}>${label}</option>`).join('');
  let progressFilter = 'all', sorting = 'default';

  function restoreURL() {
    if (!isWeb || location.pathname !== '/library') return;
    const p = new URLSearchParams(location.search);
    state.search = (p.get('q') || '').slice(0, 200);
    state.tag = /^\d+$/.test(p.get('tag') || '') ? Number(p.get('tag')) : null;
    progressFilter = ['new', 'started', 'done'].includes(p.get('status')) ? p.get('status') : 'all';
    sorting = ['title', 'newest'].includes(p.get('sort')) ? p.get('sort') : 'default';
  }
  function syncURL() {
    if (!isWeb || location.pathname !== '/library') return;
    const p = new URLSearchParams();
    if (state.libraryType && state.libraryType !== 'all') p.set('type', state.libraryType);
    if (state.search.trim()) p.set('q', state.search.trim());
    if (state.tag) p.set('tag', state.tag);
    if (progressFilter !== 'all') p.set('status', progressFilter);
    if (sorting !== 'default') p.set('sort', sorting);
    const url = '/library' + (p.size ? '?' + p : '');
    if (location.pathname + location.search !== url) history.replaceState(history.state, '', url);
  }
  restoreURL();
  if (isWeb && typeof siteRoute === 'function') {
    const route = siteRoute;
    siteRoute = async (...args) => { restoreURL(); return route(...args); };
    // The original listener holds its old function reference; restore filters first.
    window.addEventListener('popstate', restoreURL, true);
  }
  const previousLibrary = library;
  library = () => {
    if (!state.data) return previousLibrary();
    const q = state.search.trim().toLocaleLowerCase('ru'), type = state.libraryType || 'all';
    const matches = x => [x.title, x.short_description, x.description, ...(x.tags || []).map(t => t.name)].some(v => String(v || '').toLocaleLowerCase('ru').includes(q));
    const select = (items, course) => {
      let selected = items.filter(matches).filter(x => progressFilter === 'all' || statusOf(x, course) === progressFilter);
      if (!course && state.tag) selected = selected.filter(x => (x.tags || []).some(t => t.id === state.tag));
      if (course && state.tag) return [];
      if (sorting === 'title') selected.sort((a, b) => String(a.title).localeCompare(String(b.title), 'ru'));
      if (sorting === 'newest') selected.sort((a, b) => String(b.created_at || '').localeCompare(String(a.created_at || '')) || b.id - a.id);
      // Keep the author's course sequence. Only materials prioritize free access.
      if (!course && state.data.user.state !== 'active') selected.sort((a, b) => Number(Boolean(a.locked)) - Number(Boolean(b.locked)));
      return selected;
    };
    const materials = type === 'courses' ? [] : select(state.data.materials, false);
    const courses = type === 'materials' ? [] : select(state.data.courses, true);
    const section = (title, items, card) => items.length ? `${type === 'all' ? `<div class="section-head"><h2>${title}</h2></div>` : ''}<div class="grid">${items.map(card).join('')}</div>` : '';
    syncURL();
    const tags = state.data.tags || [];
    return `<div class="brand"><span class="mark" aria-hidden="true">▤</span> Библиотека</div><section class="hero compact-hero workspace-library-hero"><h1>Знания для вашей практики.</h1><p>Найдите нужную инструкцию или продолжите курс.</p></section><label class="library-search"><span aria-hidden="true">⌕</span><input id="library-search" type="search" value="${esc(state.search)}" placeholder="Найти материал или курс" oninput="setLibrarySearch(this.value)" aria-label="Поиск материалов и курсов"></label><div class="library-segments" aria-label="Тип контента">${[['all', 'Всё'], ['materials', 'Материалы'], ['courses', 'Курсы']].map(([id, label]) => `<button class="${type === id ? 'active' : ''}" aria-pressed="${type === id}" onclick="setLibraryType('${id}')">${label}</button>`).join('')}</div><div class="workspace-library-filters"><label>Прохождение<select id="workspace-progress" onchange="setWorkspaceFilter('status',this.value)">${options([['all', 'Всё'], ['new', 'Не просмотрено'], ['started', 'В процессе'], ['done', 'Просмотрено']], progressFilter)}</select></label><label>Порядок<select id="workspace-sort" onchange="setWorkspaceFilter('sort',this.value)">${options([['default', 'Рекомендованный'], ['title', 'По названию'], ['newest', 'Сначала новые']], sorting)}</select></label><button class="back workspace-reset" onclick="resetWorkspaceFilters()">Сбросить фильтры</button></div>${type !== 'courses' && tags.length ? `<details class="workspace-topics" ${state.tag ? 'open' : ''}><summary>Темы${state.tag ? ': ' + esc(tags.find(t => t.id === state.tag)?.name || 'выбрана тема') : ''}</summary><div class="chips"><button class="chip ${!state.tag ? 'active' : ''}" onclick="filterTag(null)">Все темы</button>${tags.map(t => `<button class="chip ${state.tag === t.id ? 'active' : ''}" onclick="filterTag(${t.id})">${esc(t.name)}</button>`).join('')}</div></details>` : ''}<p class="workspace-results" role="status" aria-live="polite">Найдено: ${materials.length + courses.length}</p>${section('Материалы', materials, materialCard)}${section('Курсы', courses, courseCard)}${!materials.length && !courses.length ? '<section class="card empty"><h2>Пока ничего не найдено</h2><p>Попробуйте другую тему, запрос или снимите фильтр прохождения.</p><button class="button secondary" onclick="resetWorkspaceFilters()">Показать всю библиотеку</button></section>' : ''}${state.data.user.guest && progressFilter !== 'all' ? '<p class="workspace-hint">Войдите в свой Telegram-аккаунт, чтобы увидеть личное прохождение.</p>' : ''}${nav()}`;
  };
  window.setWorkspaceFilter = (key, value) => {
    if (key === 'status') progressFilter = ['new', 'started', 'done'].includes(value) ? value : 'all';
    else sorting = ['title', 'newest'].includes(value) ? value : 'default';
    render(); document.getElementById(key === 'status' ? 'workspace-progress' : 'workspace-sort')?.focus({preventScroll: true});
  };
  window.resetWorkspaceFilters = () => { state.search = ''; state.tag = null; progressFilter = 'all'; sorting = 'default'; render(); };

  const baseProgram = courseProgram;
  courseProgram = course => {
    if (!course.lessons?.some(l => l.module_id)) return baseProgram(course);
    const groups = [];
    for (const lesson of course.lessons) {
      let group = groups.at(-1);
      if (!group || group.id !== lesson.module_id) groups.push(group = {id: lesson.module_id, title: lesson.module_title, lessons: []});
      group.lessons.push(lesson);
    }
    return groups.map(group => {
      if (!group.id) return baseProgram({...course, lessons: group.lessons});
      const done = group.lessons.filter(l => l.completed).length;
      const current = state.currentLesson && group.lessons.some(l => l.id === state.currentLesson.id && state.currentLesson.course?.id === course.id);
      return `<details class="workspace-module" ${current || done < group.lessons.length ? 'open' : ''}><summary><b>${esc(group.title || 'Модуль')}</b><span>${done} из ${group.lessons.length}</span></summary>${baseProgram({...course, lessons: group.lessons})}</details>`;
    }).join('');
  };

  function resumeCard() {
    if (state.data?.user?.guest) return '';
    const saved = read(prefix() + 'resume');
    const candidates = (state.data.courses || []).filter(c => c.started && !c.completed && !c.locked);
    const course = candidates.find(c => c.id === saved?.courseId) || candidates[0];
    if (!course) return '';
    return `<section class="workspace-continue"><span class="eyebrow">Ваш следующий шаг</span><h2>Продолжить обучение</h2><p>${esc(course.title)}</p><div class="course-progress" role="progressbar" aria-valuenow="${Number(course.progress) || 0}" aria-valuemin="0" aria-valuemax="100" aria-label="Прогресс курса"><i style="width:${Number(course.progress) || 0}%"></i></div><button class="button" onclick="openCourse(${Number(course.id)},true)">Продолжить курс →</button></section>`;
  }
  const baseHome = home;
  home = () => { const html = baseHome(), card = resumeCard(), end = html.indexOf('</section>'); return card && end >= 0 ? html.slice(0, end + 10) + card + html.slice(end + 10) : html; };
  const baseProfile = profile;
  profile = () => {
    const html = baseProfile();
    if (state.data?.user?.guest) return html;
    const courses = state.data.courses || [], materials = state.data.materials || [];
    return html + `<section class="workspace-learning-summary"><h2>Моё обучение</h2><div class="workspace-learning-counts"><div><b>${courses.filter(c => c.started && !c.completed).length}</b><span>курсов в процессе</span></div><div><b>${courses.filter(c => c.completed).length}</b><span>курсов пройдено</span></div><div><b>${materials.filter(m => m.viewed).length}</b><span>материалов просмотрено</span></div></div>${resumeCard()}<button class="button secondary" onclick="go('library')">К библиотеке</button></section>`;
  };

  const wired = new WeakSet();
  function wireVideos() {
    if (previewMode) return;
    document.querySelectorAll('main video').forEach((video, index) => {
      if (wired.has(video)) return;
      wired.add(video);
      const source = video.getAttribute('src') || video.querySelector('source')?.getAttribute('src') || '';
      if (!source) return;
      const lesson = state.currentLesson, inLesson = Boolean(document.querySelector('.lesson-top'));
      const identity = inLesson ? `course:${lesson?.course?.id}:${lesson?.id}:block:${video.dataset.courseVideoBlock || index}` : `material:${new URL(source, location.href).pathname}`;
      const key = prefix() + 'video:' + identity;
      let played = false, last = 0;
      const save = () => { if (!played || !Number.isFinite(video.currentTime)) return; try { localStorage.setItem(key, JSON.stringify({position: video.ended ? 0 : video.currentTime, savedAt: Date.now()})); } catch (_) {} };
      const restore = () => {
        const saved = read(key);
        if (!saved || Date.now() - Number(saved.savedAt) > 90 * 86400000 || !(saved.position > 3 && saved.position < video.duration - 3)) return;
        try { video.currentTime = saved.position; } catch (_) { return; }
        const hint = document.createElement('div'); hint.className = 'workspace-video-resume'; hint.setAttribute('role', 'status');
        const seconds = Math.floor(saved.position); hint.append(`Продолжаем с ${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}. `);
        const button = document.createElement('button'); button.type = 'button'; button.textContent = 'Смотреть сначала';
        button.onclick = () => { video.currentTime = 0; try { localStorage.removeItem(key); } catch (_) {} hint.remove(); };
        hint.append(button); video.after(hint);
      };
      if (video.readyState >= 1) restore(); else video.addEventListener('loadedmetadata', restore, {once: true});
      video.addEventListener('play', () => { played = true; });
      video.addEventListener('timeupdate', () => { if (Date.now() - last > 4000) { save(); last = Date.now(); } });
      ['pause', 'ended'].forEach(event => video.addEventListener(event, save));
      video.__workspaceSave = save;
    });
  }
  function saveCurrentVideos() { document.querySelectorAll('video').forEach(v => v.__workspaceSave?.()); }
  window.addEventListener('pagehide', saveCurrentVideos);
  document.addEventListener('visibilitychange', () => { if (document.hidden) saveCurrentVideos(); });
  const baseShell = shell;
  shell = content => {
    saveCurrentVideos(); baseShell(content);
    const outline = document.querySelector('.site-lesson-outline');
    if (outline && !outline.querySelector('.workspace-outline')) {
      const details = document.createElement('details'); details.className = 'workspace-outline'; details.open = matchMedia('(min-width:1100px)').matches;
      const summary = document.createElement('summary'); summary.textContent = 'Программа курса';
      const body = document.createElement('div'); while (outline.firstChild) body.append(outline.firstChild);
      details.append(summary, body); outline.append(details);
      outline.querySelectorAll('.course-lesson-row').forEach(row => {
        const current = row.getAttribute('onclick')?.includes(`,${state.currentLesson?.id})`);
        if (current) { row.classList.add('workspace-current-lesson'); row.setAttribute('aria-current', 'step'); }
      });
    }
    wireVideos();
  };
  const openLesson = window.openCourseLesson;
  window.openCourseLesson = async (courseId, lessonId) => {
    await openLesson(courseId, lessonId);
    if (!previewMode && document.querySelector('.lesson-top') && state.currentLesson?.id === lessonId) {
      write('resume', {courseId, lessonId, savedAt: Date.now()});
      if (!state.data?.user?.guest && typeof updateCachedCourse === 'function') updateCachedCourse({id: courseId, started: true, resume_lesson_id: lessonId});
    }
  };
})();
