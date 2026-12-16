/**
 * Interactive Book & Text Reader ("Читалка"):
 * - My Library (per-profile reading bookmarks & stats, shared between profiles)
 * - Gutendex Free English Classics Catalog (63,000+ Project Gutenberg books + curated CEFR shelf)
 * - Multi-Format Importer: .epub, .fb2, .fb2.zip, .docx, .txt, .md, .srt, .vtt, .html, .pdf (via PDF.js!) + Paste Text
 * - Distraction-Free Interactive Reader:
 *     * Click any word OR drag-select any phrase/collocation -> instant translation + audio + Native Video + 1-click Add to Vocabulary!
 *     * Adjustable font size, serif/sans, paper tint (Standard / Sepia / Dark), known-word highlights, chapter jump & keyboard paging.
 */

import { api } from '../api.js';
import { sfx, speakEnglish } from '../audio.js';
import { attachInteractiveText, closeInteractivePopover, prefetchTextWords, renderInteractiveText } from '../interactive_text.js';
import { openPreteachModal, renderCoverageBarHtml } from '../preteach_modal.js';
import { esc } from '../utils.js';
import { renderStoriesTab, stopStoryReadAloud } from './stories_tab.js';

let readerKeyHandler = null;
let readerLeaveHook = null;

function clearReaderKeyHandler() {
  if (readerKeyHandler) {
    window.removeEventListener('keydown', readerKeyHandler);
    readerKeyHandler = null;
  }
}

export function cleanupReaderListeners() {
  closeInteractivePopover();
  clearReaderKeyHandler();
  stopStoryReadAloud();
  if (readerLeaveHook) {
    const hook = readerLeaveHook;
    readerLeaveHook = null;
    try { hook(); } catch {}
  }
}

function loadPrefs() {
  try {
    return {
      fontSize: 18,
      fontFamily: 'serif', // 'serif' | 'sans'
      paper: 'auto', // 'auto' | 'sepia' | 'night'
      highlightKnown: true,
      ...JSON.parse(localStorage.getItem('lq_reader_prefs') || '{}'),
    };
  } catch {
    return { fontSize: 18, fontFamily: 'serif', paper: 'auto', highlightKnown: true };
  }
}

function savePrefs(prefs) {
  try { localStorage.setItem('lq_reader_prefs', JSON.stringify(prefs)); } catch {}
}

function paginateChapter(paragraphs, targetWords = 235) {
  const pages = [];
  let cur = [];
  let wc = 0;
  for (const p of (paragraphs || [])) {
    const pw = (p.match(/[A-Za-z0-9']+/g) || []).length;
    if (cur.length > 0 && wc + pw > targetWords) {
      pages.push(cur);
      cur = [p];
      wc = pw;
    } else {
      cur.push(p);
      wc += pw;
    }
  }
  if (cur.length > 0) pages.push(cur);
  return pages.length ? pages : [['(Порожній розділ)']];
}

function fileToBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const res = String(reader.result || '');
      const idx = res.indexOf(',');
      resolve(idx >= 0 ? res.slice(idx + 1) : res);
    };
    reader.onerror = () => reject(new Error('Не вдалося прочитати файл'));
    reader.readAsDataURL(file);
  });
}

async function extractPdfTextInBrowser(file) {
  // Lazy-load PDF.js ESM from jsDelivr only when user uploads a PDF (keeps Python 100% stdlib!)
  try {
    const pdfjs = await import('https://cdn.jsdelivr.net/npm/pdfjs-dist@4.4.168/build/pdf.min.mjs');
    pdfjs.GlobalWorkerOptions.workerSrc = 'https://cdn.jsdelivr.net/npm/pdfjs-dist@4.4.168/build/pdf.worker.min.mjs';
    const buf = await file.arrayBuffer();
    const doc = await pdfjs.getDocument({ data: buf }).promise;
    const pagesText = [];
    const maxPages = Math.min(doc.numPages, 400);
    for (let i = 1; i <= maxPages; i++) {
      const page = await doc.getPage(i);
      const tc = await page.getTextContent();
      const line = tc.items.map((it) => it.str || '').join(' ').replace(/\s+/g, ' ').trim();
      if (line) pagesText.push(line);
    }
    if (!pagesText.length) {
      throw new Error('У PDF не знайдено текстового шару (можливо, це відскановані картинки).');
    }
    return pagesText.join('\n\n');
  } catch (err) {
    throw new Error(`Помилка читання PDF: ${err.message || 'перевір інтернет або конвертуй у EPUB/TXT'}`);
  }
}

export async function renderReaderView(container, app, params = {}) {
  cleanupReaderListeners();

  let activeTab = params.tab || 'library'; // 'library' | 'gutendex' | 'import'
  let books = [];
  let knownWords = {};
  let activeBook = null;
  let chapterIdx = 0;
  let pageIdx = 0;
  let prefs = loadPrefs();
  let pageOpenedAt = Date.now();
  let currentPageKey = null;
  const rewardedPages = new Set();

  // Gutendex search state
  let gxQuery = '';
  let gxTopic = '';
  let gxPage = 1;
  let gxData = null;
  let gxLoading = false;

  async function refreshLibrary() {
    const res = await api.listBooks();
    books = res.books || [];
    knownWords = res.known_words || {};
  }

  async function openBookById(bookId) {
    container.innerHTML = `<div class="loading-splash"><div class="spinner"></div><p>Відкриваємо книгу...</p></div>`;
    try {
      const res = await api.getBook(bookId);
      activeBook = res.book;
      knownWords = res.known_words || {};
      chapterIdx = Math.min(activeBook.chapter_index || 0, Math.max(0, (activeBook.chapters?.length || 1) - 1));
      pageIdx = activeBook.page_index || 0;
      renderBookReader();
    } catch (err) {
      app.toast(err.message || 'Не вдалося відкрити книгу', 'err');
      activeBook = null;
      renderShell();
    }
  }

  function computeOverallPct() {
    if (!activeBook?.chapters?.length) return 0;
    const chs = activeBook.chapters;
    const pages = paginateChapter(chs[chapterIdx]?.paragraphs || []);
    const chFrac = (pageIdx + 1) / Math.max(1, pages.length);
    return Math.min(100, Math.round(((chapterIdx + chFrac) / chs.length) * 100));
  }

  let progressTimer = null;
  function saveBookmarkNow(extra = {}) {
    if (!activeBook) return Promise.resolve();
    clearTimeout(progressTimer);
    const payload = {
      chapter_index: chapterIdx,
      page_index: pageIdx,
      scroll_pct: computeOverallPct(),
      ...extra,
    };
    return api.saveBookProgress(activeBook.id, payload).catch(() => {});
  }

  function persistBookmarkDebounced(extra = {}) {
    if (!activeBook) return;
    clearTimeout(progressTimer);
    const bookId = activeBook.id;
    const payload = {
      chapter_index: chapterIdx,
      page_index: pageIdx,
      scroll_pct: computeOverallPct(),
      ...extra,
    };
    progressTimer = setTimeout(() => {
      api.saveBookProgress(bookId, payload).catch(() => {});
    }, 350);
  }

  function creditCurrentPageIfEligible() {
    if (!activeBook) return Promise.resolve(null);
    const curKey = `${activeBook.id}:${chapterIdx}:${pageIdx}`;
    const spentMs = Date.now() - pageOpenedAt;
    if (spentMs < 15000 || rewardedPages.has(curKey)) return Promise.resolve(null);
    rewardedPages.add(curKey);
    const note = `Книга: ${(activeBook.title || '').slice(0, 40)}`;
    return api.trackActivity('reading', 1.0, note).catch(() => null);
  }

  // ---------------- Interactive Book Reading View ----------------

  function renderBookReader() {
    closeInteractivePopover();
    clearReaderKeyHandler();
    if (!activeBook) {
      readerLeaveHook = null;
      renderShell();
      return;
    }

    const chapters = activeBook.chapters || [{ title: activeBook.title, paragraphs: [] }];
    chapterIdx = Math.max(0, Math.min(chapterIdx, chapters.length - 1));
    const currentChapter = chapters[chapterIdx] || chapters[0];
    const pages = paginateChapter(currentChapter.paragraphs || []);
    pageIdx = Math.max(0, Math.min(pageIdx, pages.length - 1));
    const currentParagraphs = pages[pageIdx] || [];
    const overallPct = computeOverallPct();
    const pageKey = `${activeBook.id}:${chapterIdx}:${pageIdx}`;
    if (pageKey !== currentPageKey) {
      currentPageKey = pageKey;
      pageOpenedAt = Date.now();
    }
    readerLeaveHook = () => {
      creditCurrentPageIfEligible();
      saveBookmarkNow();
    };

    const paperClass = prefs.paper === 'sepia' ? 'paper-sepia' : prefs.paper === 'night' ? 'paper-night' : '';
    const fontClass = prefs.fontFamily === 'serif' ? 'reader-serif' : 'reader-sans';

    container.innerHTML = `
      <div class="reader-stage">
        <!-- Sticky Reader Toolbar -->
        <div class="reader-toolbar card">
          <div style="display:flex; align-items:center; gap:10px; min-width:0; flex:1;">
            <button class="btn btn-secondary btn-sm" id="rd-back">← Бібліотека</button>
            <div style="min-width:0;">
              <div style="font-weight:700; font-size:14.5px; color:var(--text); white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">${esc(activeBook.title)}</div>
              <div style="font-size:11.5px; color:var(--text-muted);">
                ${activeBook.author ? `${esc(activeBook.author)} · ` : ''}${overallPct}% прочитано · ${(activeBook.total_words || 0).toLocaleString('uk-UA')} слів
              </div>
            </div>
          </div>

          <div style="display:flex; align-items:center; gap:7px; flex-wrap:wrap;">
            ${chapters.length > 1 ? `
              <select class="select" id="rd-chapter-sel" style="width:auto; max-width:210px; padding:6px 10px; font-size:12.5px;">
                ${chapters.map((ch, idx) => `<option value="${idx}" ${idx === chapterIdx ? 'selected' : ''}>${idx + 1}. ${esc((ch.title || `Розділ ${idx + 1}`).slice(0, 42))}</option>`).join('')}
              </select>
            ` : ''}

            <div class="segmented" title="Розмір шрифту">
              <button class="seg-btn" id="rd-font-dec" style="padding:4px 9px;">A−</button>
              <button class="seg-btn" id="rd-font-inc" style="padding:4px 9px;">A+</button>
            </div>

            <div class="segmented" title="Шрифт">
              <button class="seg-btn ${prefs.fontFamily === 'serif' ? 'active' : ''}" data-rfont="serif" style="padding:4px 9px;">Serif</button>
              <button class="seg-btn ${prefs.fontFamily === 'sans' ? 'active' : ''}" data-rfont="sans" style="padding:4px 9px;">Sans</button>
            </div>

            <div class="segmented" title="Тон сторінки">
              <button class="seg-btn ${prefs.paper === 'auto' ? 'active' : ''}" data-rpaper="auto" style="padding:4px 8px;">Авто</button>
              <button class="seg-btn ${prefs.paper === 'sepia' ? 'active' : ''}" data-rpaper="sepia" style="padding:4px 8px;">Сепія</button>
              <button class="seg-btn ${prefs.paper === 'night' ? 'active' : ''}" data-rpaper="night" style="padding:4px 8px;">Ніч</button>
            </div>

            <button class="btn ${prefs.highlightKnown ? 'btn-outline-accent' : 'btn-ghost'} btn-sm" id="rd-toggle-hl" title="Підсвічувати слова зі словника">
              ✨ Словник
            </button>
          </div>
        </div>

        <!-- Subtle Tip Banner -->
        <div class="reader-tip-bar">
          <span>💡 <strong>Натисни на будь-яке слово</strong> або <strong>виділи мишкою словосполучення</strong> для миттєвого перекладу, відео-вимови та додавання у словник!</span>
          <span style="white-space:nowrap; font-weight:600;">Стор. ${pageIdx + 1} / ${pages.length}</span>
        </div>

        <!-- i+1 Comprehension Coverage Radar Slot -->
        <div id="rd-i1-slot"></div>

        <!-- Book Paper -->
        <article class="reader-paper ${paperClass} ${fontClass}" id="rd-paper" style="font-size:${prefs.fontSize}px;">
          <div class="reader-chapter-head">
            <span>${esc(currentChapter.title || `Розділ ${chapterIdx + 1}`)}</span>
            <button class="btn btn-ghost btn-sm" id="rd-read-aloud" title="Прослухати перший абзац сторінки">🔊 Прослухати</button>
          </div>
          <div class="reader-prose" id="rd-prose">
            ${currentParagraphs.map((para) => `
              <p data-itxt-block="1">${renderInteractiveText(para, knownWords, prefs.highlightKnown)}</p>
            `).join('')}
          </div>
        </article>

        <!-- Bottom Pager -->
        <div class="reader-pager">
          <button class="btn btn-secondary" id="rd-prev" ${chapterIdx === 0 && pageIdx === 0 ? 'disabled' : ''}>← Попередня сторінка</button>
          <div style="flex:1; max-width:340px; text-align:center;">
            <div class="prog-track" style="margin-bottom:5px;">
              <div class="prog-fill" style="width:${overallPct}%;"></div>
            </div>
            <div style="font-size:12px; color:var(--text-muted);">
              Розділ ${chapterIdx + 1} з ${chapters.length} · Сторінка ${pageIdx + 1} з ${pages.length} (${overallPct}%)
            </div>
          </div>
          <button class="btn btn-primary" id="rd-next" ${chapterIdx >= chapters.length - 1 && pageIdx >= pages.length - 1 ? 'disabled' : ''}>Наступна сторінка →</button>
        </div>
      </div>
    `;

    // Attach interactive click-word & select-phrase engine
    const proseEl = container.querySelector('#rd-prose');
    attachInteractiveText(proseEl, {
      app,
      category: `Книга: ${activeBook.title.slice(0, 28)}`,
      bookId: activeBook.id,
      getProgress: () => ({ chapter_index: chapterIdx, page_index: pageIdx, scroll_pct: computeOverallPct() }),
      getSourceMeta: () => ({ source_type: 'book', source_title: activeBook.title }),
      getKnownWords: () => knownWords,
      onWordSaved: (_w, updatedMap) => {
        if (updatedMap) {
          knownWords = updatedMap;
          // Refresh highlights gently without losing scroll position
          proseEl.querySelectorAll('.itok').forEach((sp) => {
            const k = knownWords[(sp.dataset.word || '').toLowerCase()];
            if (k && prefs.highlightKnown) {
              sp.classList.add(k.mastery_level >= 4 ? 'itok-mastered' : 'itok-known');
            }
          });
          loadChapterRadar(true);
        }
      },
    });

    // Load i+1 Comprehension Radar for the current chapter (non-blocking!)
    async function loadChapterRadar(force = false) {
      const slot = container.querySelector('#rd-i1-slot');
      if (!slot || !activeBook) return;
      const cacheKey = `${activeBook.id}:${chapterIdx}`;
      if (!force && activeBook._i1Cache?.[cacheKey]) {
        mountRadarSlot(slot, activeBook._i1Cache[cacheKey]);
        return;
      }
      try {
        const res = await api.analyzeCoverage({
          book_id: activeBook.id,
          chapter_index: chapterIdx,
          translate_top: false,
          top_n: 12,
        });
        activeBook._i1Cache = activeBook._i1Cache || {};
        activeBook._i1Cache[cacheKey] = res;
        if (container.querySelector('#rd-i1-slot') === slot) {
          mountRadarSlot(slot, res);
        }
      } catch {}
    }

    function mountRadarSlot(slot, analysis) {
      slot.innerHTML = renderCoverageBarHtml(analysis, 'rd-i1');
      slot.querySelector('#rd-i1-preteach-btn')?.addEventListener('click', () => {
        sfx.click();
        openPreteachModal({
          title: `${activeBook.title} · Розділ ${chapterIdx + 1}`,
          analysisPayload: { book_id: activeBook.id, chapter_index: chapterIdx },
          category: `Книга: ${activeBook.title.slice(0, 28)}`,
          bookId: activeBook.id,
          getProgress: () => ({ chapter_index: chapterIdx, page_index: pageIdx, scroll_pct: computeOverallPct() }),
          sourceType: 'book',
          sourceTitle: activeBook.title,
          app,
          onChanged: (updatedMap) => {
            if (updatedMap) knownWords = updatedMap;
            loadChapterRadar(true);
          },
        });
      });
    }

    loadChapterRadar(false);

    // Silently prefetch translations for all unknown words on this page -> 0 ms on click!
    prefetchTextWords(currentParagraphs.join(' '), knownWords);

    function goPrev() {
      if (pageIdx > 0) {
        pageIdx -= 1;
      } else if (chapterIdx > 0) {
        chapterIdx -= 1;
        const prevPages = paginateChapter(chapters[chapterIdx]?.paragraphs || []);
        pageIdx = Math.max(0, prevPages.length - 1);
      } else {
        return;
      }
      sfx.click();
      renderBookReader();
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }

    function goNext() {
      creditCurrentPageIfEligible();
      if (pageIdx < pages.length - 1) {
        pageIdx += 1;
      } else if (chapterIdx < chapters.length - 1) {
        chapterIdx += 1;
        pageIdx = 0;
      } else {
        return;
      }
      sfx.click();
      renderBookReader();
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }

    container.querySelector('#rd-back')?.addEventListener('click', async () => {
      sfx.click();
      readerLeaveHook = null;
      await Promise.all([creditCurrentPageIfEligible(), saveBookmarkNow()]);
      activeBook = null;
      currentPageKey = null;
      cleanupReaderListeners();
      await refreshLibrary();
      renderShell();
    });

    container.querySelector('#rd-chapter-sel')?.addEventListener('change', (e) => {
      creditCurrentPageIfEligible();
      chapterIdx = Number(e.target.value);
      pageIdx = 0;
      renderBookReader();
      window.scrollTo({ top: 0, behavior: 'smooth' });
    });

    container.querySelector('#rd-font-dec')?.addEventListener('click', () => {
      prefs.fontSize = Math.max(14, prefs.fontSize - 1);
      savePrefs(prefs);
      container.querySelector('#rd-paper').style.fontSize = `${prefs.fontSize}px`;
    });
    container.querySelector('#rd-font-inc')?.addEventListener('click', () => {
      prefs.fontSize = Math.min(25, prefs.fontSize + 1);
      savePrefs(prefs);
      container.querySelector('#rd-paper').style.fontSize = `${prefs.fontSize}px`;
    });

    container.querySelectorAll('[data-rfont]').forEach((b) => {
      b.addEventListener('click', () => {
        prefs.fontFamily = b.dataset.rfont;
        savePrefs(prefs);
        renderBookReader();
      });
    });

    container.querySelectorAll('[data-rpaper]').forEach((b) => {
      b.addEventListener('click', () => {
        prefs.paper = b.dataset.rpaper;
        savePrefs(prefs);
        renderBookReader();
      });
    });

    container.querySelector('#rd-toggle-hl')?.addEventListener('click', () => {
      prefs.highlightKnown = !prefs.highlightKnown;
      savePrefs(prefs);
      renderBookReader();
    });

    container.querySelector('#rd-read-aloud')?.addEventListener('click', () => {
      const sample = currentParagraphs.slice(0, 2).join(' ').slice(0, 420);
      if (sample) speakEnglish(sample);
    });

    container.querySelector('#rd-prev')?.addEventListener('click', goPrev);
    container.querySelector('#rd-next')?.addEventListener('click', goNext);

    readerKeyHandler = (ev) => {
      const el = document.activeElement;
      const tag = el?.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || el?.isContentEditable) return;
      const modalRoot = document.querySelector('#modal-root');
      if (modalRoot && !modalRoot.hidden) return;
      if (ev.key === 'ArrowLeft') goPrev();
      if (ev.key === 'ArrowRight') goNext();
    };
    window.addEventListener('keydown', readerKeyHandler);
    persistBookmarkDebounced();
  }

  // ---------------- Main Library / Gutendex / Import Shell ----------------

  function renderShell() {
    cleanupReaderListeners();
    container.innerHTML = `
      <div class="page-header">
        <div>
          <h1 class="page-title">Читалка та Бібліотека</h1>
          <p class="page-subtitle">Читай англійські книги й тексти, клікай на незнайомі слова або виділяй словосполучення для миттєвого перекладу</p>
        </div>
        <div class="segmented">
          <button class="seg-btn ${activeTab === 'library' ? 'active' : ''}" data-rtab="library">📚 Моя бібліотека (${books.length})</button>
          <button class="seg-btn ${activeTab === 'stories' ? 'active' : ''}" data-rtab="stories">✨ Історія з моїх слів</button>
          <button class="seg-btn ${activeTab === 'gutendex' ? 'active' : ''}" data-rtab="gutendex">🌍 Каталог Gutendex</button>
          <button class="seg-btn ${activeTab === 'import' ? 'active' : ''}" data-rtab="import">➕ Додати книгу</button>
        </div>
      </div>

      <div id="reader-tab-slot"></div>
    `;

    container.querySelectorAll('[data-rtab]').forEach((btn) => {
      btn.addEventListener('click', () => {
        sfx.click();
        activeTab = btn.dataset.rtab;
        renderShell();
      });
    });

    const slot = container.querySelector('#reader-tab-slot');
    if (activeTab === 'library') renderLibraryTab(slot);
    else if (activeTab === 'stories') renderStoriesTab(slot, app, { onSavedToLibrary: refreshLibrary });
    else if (activeTab === 'gutendex') renderGutendexTab(slot);
    else renderImportTab(slot);
  }

  function renderLibraryTab(slot) {
    if (!books.length) {
      slot.innerHTML = `
        <div class="card" style="text-align:center; padding:42px 24px;">
          <div style="font-size:44px; margin-bottom:10px;">📖</div>
          <h2 style="font-size:19px; margin-bottom:6px;">Твоя бібліотека поки порожня</h2>
          <p style="font-size:13.5px; color:var(--text-secondary); max-width:520px; margin:0 auto 20px;">
            Завантаж безкоштовну класичну книгу з <strong>Gutendex</strong> (63 000+ книг англійською) в 1 клік або імпортуй власний файл (<code>.epub</code>, <code>.fb2</code>, <code>.docx</code>, <code>.pdf</code>, <code>.txt</code>, <code>.srt</code>)!
          </p>
          <div style="display:flex; gap:10px; justify-content:center; flex-wrap:wrap;">
            <button class="btn btn-primary" id="lib-go-gx">🌍 Обрати книгу в Gutendex</button>
            <button class="btn btn-secondary" id="lib-go-imp">➕ Завантажити свою книгу / текст</button>
          </div>
        </div>
      `;
      slot.querySelector('#lib-go-gx')?.addEventListener('click', () => { activeTab = 'gutendex'; renderShell(); });
      slot.querySelector('#lib-go-imp')?.addEventListener('click', () => { activeTab = 'import'; renderShell(); });
      return;
    }

    slot.innerHTML = `
      <div class="grid-3">
        ${books.map((b) => {
          const pct = Math.round(b.scroll_pct || 0);
          const fmt = (b.format || 'txt').toUpperCase();
          return `
            <div class="card card-hover book-card">
              <div style="display:flex; gap:14px; align-items:flex-start;">
                ${b.cover_url
                  ? `<img src="${esc(b.cover_url)}" alt="" class="book-cover-img" onerror="this.style.display='none'" />`
                  : `<div class="book-cover-placeholder">${fmt}</div>`}
                <div style="flex:1; min-width:0;">
                  <div style="display:flex; gap:5px; flex-wrap:wrap; margin-bottom:5px;">
                    <span class="chip chip-accent" style="padding:2px 7px; font-size:10.5px;">${fmt}</span>
                    ${b.source_type === 'gutendex' ? `<span class="chip chip-sky" style="padding:2px 7px; font-size:10.5px;">Gutendex</span>` : ''}
                  </div>
                  <h3 style="font-size:15.5px; font-weight:700; line-height:1.3; color:var(--text);">${esc(b.title)}</h3>
                  <div style="font-size:12.5px; color:var(--text-secondary); margin-top:2px;">${esc(b.author || 'Власний текст')}</div>
                  <div style="font-size:11.5px; color:var(--text-muted); margin-top:6px;">
                    ${(b.total_words || 0).toLocaleString('uk-UA')} слів · ${b.total_chapters || 1} розд.
                  </div>
                </div>
              </div>

              <div style="margin-top:auto; padding-top:12px;">
                <div style="display:flex; justify-content:space-between; font-size:11.5px; color:var(--text-muted); margin-bottom:5px;">
                  <span>Прогрес читання</span>
                  <span><strong style="color:var(--text);">${pct}%</strong>${b.words_saved ? ` · +${b.words_saved} слів` : ''}</span>
                </div>
                <div class="prog-track" style="margin-bottom:12px;">
                  <div class="prog-fill" style="width:${pct}%;"></div>
                </div>
                <div style="display:flex; gap:8px;">
                  <button class="btn btn-primary btn-sm" style="flex:1;" data-open-book="${b.id}">
                    ${pct > 0 ? '📖 Продовжити' : '📖 Читати'}
                  </button>
                  <button class="btn btn-ghost btn-sm" data-del-book="${b.id}" title="Видалити книгу">🗑️</button>
                </div>
              </div>
            </div>
          `;
        }).join('')}
      </div>
    `;

    slot.querySelectorAll('[data-open-book]').forEach((b) => {
      b.addEventListener('click', () => {
        sfx.click();
        openBookById(Number(b.dataset.openBook));
      });
    });

    slot.querySelectorAll('[data-del-book]').forEach((b) => {
      b.addEventListener('click', async () => {
        const bid = Number(b.dataset.delBook);
        const target = books.find((x) => x.id === bid);
        if (!confirm(`Видалити «${target?.title || 'книгу'}» із бібліотеки? (Збережені слова в словнику залишаться!)`)) return;
        await api.deleteBook(bid);
        await refreshLibrary();
        app.toast('Книгу видалено з бібліотеки', 'info');
        renderShell();
      });
    });
  }

  async function renderGutendexTab(slot) {
    slot.innerHTML = `
      <div class="card" style="margin-bottom:18px;">
        <form id="gx-search-form" style="display:flex; gap:10px; flex-wrap:wrap; align-items:center;">
          <input class="input" id="gx-query" value="${esc(gxQuery)}" placeholder="Пошук серед 63 000+ англійських книг (наприклад: Sherlock, Alice, Wilde, adventure...)" style="flex:1; min-width:240px;" />
          <select class="select" id="gx-topic" style="width:180px;">
            <option value="">Усі жанри</option>
            <option value="fiction" ${gxTopic === 'fiction' ? 'selected' : ''}>Художня література</option>
            <option value="adventure" ${gxTopic === 'adventure' ? 'selected' : ''}>Пригоди</option>
            <option value="mystery" ${gxTopic === 'mystery' ? 'selected' : ''}>Детектив / Містика</option>
            <option value="science fiction" ${gxTopic === 'science fiction' ? 'selected' : ''}>Наукова фантастика</option>
            <option value="children" ${gxTopic === 'children' ? 'selected' : ''}>Легке читання (A2–B1)</option>
            <option value="history" ${gxTopic === 'history' ? 'selected' : ''}>Історія</option>
          </select>
          <button class="btn btn-primary" type="submit">🔍 Шукати</button>
        </form>
      </div>

      <div id="gx-results-area">
        <div class="loading-splash" style="padding:40px;"><div class="spinner"></div><p>Завантажуємо каталог Gutendex...</p></div>
      </div>
    `;

    slot.querySelector('#gx-search-form')?.addEventListener('submit', (e) => {
      e.preventDefault();
      gxQuery = slot.querySelector('#gx-query').value.trim();
      gxTopic = slot.querySelector('#gx-topic').value;
      gxPage = 1;
      gxData = null;
      loadGutendex(slot);
    });

    loadGutendex(slot);
  }

  async function loadGutendex(slot) {
    const area = slot.querySelector('#gx-results-area');
    if (!area) return;
    if (!gxData && !gxLoading) {
      gxLoading = true;
      try {
        gxData = await api.searchGutendex({ q: gxQuery, topic: gxTopic, page: gxPage });
      } catch (err) {
        area.innerHTML = `<div class="card"><p style="color:var(--rose-text);">Помилка пошуку Gutendex: ${esc(err.message)}</p></div>`;
        gxLoading = false;
        return;
      }
      gxLoading = false;
    }
    if (!gxData) return;

    const downloadedIds = new Set(books.filter((b) => b.source_type === 'gutendex').map((b) => String(b.source_id)));
    const curated = gxData.curated || [];
    const list = gxData.books || [];

    const COVER_TONES = [
      'linear-gradient(145deg, #5b4ee6, #818cf8)',
      'linear-gradient(145deg, #0d9488, #34d399)',
      'linear-gradient(145deg, #0284c7, #38bdf8)',
      'linear-gradient(145deg, #d97706, #fbbf24)',
      'linear-gradient(145deg, #e11d48, #fb7185)',
      'linear-gradient(145deg, #7c3aed, #a78bfa)',
    ];

    const renderBookCard = (bk, isCurated = false) => {
      const gid = String(bk.gutenberg_id);
      const isAdded = downloadedIds.has(gid);
      const existingLocal = books.find((x) => x.source_type === 'gutendex' && String(x.source_id) === gid);
      const tone = COVER_TONES[Number(bk.gutenberg_id || 0) % COVER_TONES.length];
      const initials = (bk.title || 'BK').split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join('');
      return `
        <div class="card card-hover book-card">
          <div style="display:flex; gap:12px; align-items:flex-start;">
            <div class="book-cover-styled" style="background:${tone};">
              <span class="book-cover-mono">${esc(initials)}</span>
              <span class="book-cover-tag">${esc(bk.cefr || 'EN')}</span>
              ${bk.cover_url ? `<img src="${esc(bk.cover_url)}" alt="" class="book-cover-overlay" onload="this.style.opacity='1'" onerror="this.remove()" />` : ''}
            </div>
            <div style="flex:1; min-width:0;">
              <div style="display:flex; gap:5px; flex-wrap:wrap; margin-bottom:4px;">
                ${bk.cefr ? `<span class="chip chip-accent" style="padding:1px 7px; font-size:10.5px;">${esc(bk.cefr)}</span>` : ''}
                ${bk.genre ? `<span class="chip" style="padding:1px 7px; font-size:10.5px;">${esc(bk.genre)}</span>` : ''}
                ${!isCurated && bk.download_count ? `<span class="chip" style="padding:1px 7px; font-size:10.5px;">⬇ ${bk.download_count.toLocaleString('uk-UA')}</span>` : ''}
              </div>
              <h3 style="font-size:14.5px; font-weight:700; line-height:1.3; color:var(--text);">${esc(bk.title)}</h3>
              <div style="font-size:12px; color:var(--text-secondary); margin-top:2px;">${esc(bk.author || '')}</div>
            </div>
          </div>
          ${bk.summary ? `<p style="font-size:12px; color:var(--text-muted); line-height:1.45; margin-top:10px;">${esc(bk.summary)}</p>` : ''}
          <div style="margin-top:auto; padding-top:12px;">
            ${isAdded && existingLocal
              ? `<button class="btn btn-emerald btn-sm btn-block" data-open-existing="${existingLocal.id}">📖 Вже у бібліотеці — Читати</button>`
              : `<button class="btn btn-primary btn-sm btn-block" data-dl-gx="${gid}">⬇️ Завантажити і читати</button>`}
          </div>
        </div>
      `;
    };

    area.innerHTML = `
      ${!gxQuery && !gxTopic && curated.length ? `
        <div style="margin-bottom:22px;">
          <div style="display:flex; align-items:center; justify-content:space-between; margin-bottom:12px;">
            <h2 style="font-size:16.5px; font-weight:700;">⭐ Рекомендована класика для вивчення англійської</h2>
            <span class="chip chip-emerald">1 клік · Безкоштовно</span>
          </div>
          <div class="grid-3">${curated.map((c) => renderBookCard(c, true)).join('')}</div>
        </div>
      ` : ''}

      <div style="display:flex; align-items:center; justify-content:space-between; margin-bottom:12px; flex-wrap:wrap; gap:8px;">
        <h2 style="font-size:16.5px; font-weight:700;">
          ${gxQuery ? `Результати для «${esc(gxQuery)}»` : 'Популярні англійські книги (Project Gutenberg)'}
        </h2>
        <span style="font-size:12.5px; color:var(--text-muted);">Знайдено: ${(gxData.count || 0).toLocaleString('uk-UA')} книг</span>
      </div>
      <div class="grid-3">
        ${list.map((b) => renderBookCard(b, false)).join('')}
      </div>

      ${gxData.has_next || gxPage > 1 ? `
        <div style="display:flex; justify-content:center; gap:10px; margin-top:18px;">
          <button class="btn btn-secondary btn-sm" id="gx-prev-p" ${gxPage <= 1 ? 'disabled' : ''}>← Попередня</button>
          <span class="chip">Сторінка ${gxPage}</span>
          <button class="btn btn-secondary btn-sm" id="gx-next-p" ${!gxData.has_next ? 'disabled' : ''}>Наступна →</button>
        </div>
      ` : ''}
    `;

    area.querySelectorAll('[data-open-existing]').forEach((b) => {
      b.addEventListener('click', () => openBookById(Number(b.dataset.openExisting)));
    });

    area.querySelectorAll('[data-dl-gx]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const gid = Number(btn.dataset.dlGx);
        const meta = [...curated, ...list].find((x) => Number(x.gutenberg_id) === gid) || { gutenberg_id: gid };
        btn.disabled = true;
        btn.textContent = '⏳ Завантажуємо книгу...';
        try {
          const res = await api.downloadGutendexBook({
            gutenberg_id: gid,
            title: meta.title || '',
            author: meta.author || '',
            cover_url: meta.cover_url || '',
            formats: meta.formats || {},
          });
          sfx.correct(2);
          app.toast(`Книгу «${res.book?.title || meta.title}» завантажено!`, 'ok');
          await refreshLibrary();
          openBookById(res.book.id);
        } catch (err) {
          btn.disabled = false;
          btn.textContent = '⬇️ Завантажити і читати';
          app.toast(err.message || 'Помилка завантаження', 'err');
        }
      });
    });

    area.querySelector('#gx-prev-p')?.addEventListener('click', () => {
      if (gxPage > 1) { gxPage -= 1; gxData = null; loadGutendex(slot); }
    });
    area.querySelector('#gx-next-p')?.addEventListener('click', () => {
      if (gxData?.has_next) { gxPage += 1; gxData = null; loadGutendex(slot); }
    });
  }

  function renderImportTab(slot) {
    slot.innerHTML = `
      <div class="grid-2">
        <!-- Upload File Card -->
        <div class="card">
          <div class="card-title"><span>📂 Завантажити свою книгу або субтитри</span></div>
          <p style="font-size:13px; color:var(--text-secondary); margin-bottom:14px;">
            Підтримуються формати: <strong>.epub</strong>, <strong>.fb2</strong>, <strong>.fb2.zip</strong>, <strong>.docx</strong>, <strong>.pdf</strong>, <strong>.txt</strong>, <strong>.md</strong>, <strong>.html</strong>, <strong>.srt</strong>, <strong>.vtt</strong> (субтитри фільмів і серіалів!).
          </p>

          <label class="dropzone-box" id="imp-dropzone">
            <div style="font-size:34px; margin-bottom:6px;">📘</div>
            <div style="font-weight:700; font-size:14.5px; color:var(--text);">Перетягни файл сюди або натисни, щоб обрати</div>
            <div style="font-size:12px; color:var(--text-muted); margin-top:4px;">EPUB · FB2 · DOCX · PDF · TXT · SRT · HTML (до 18 МБ)</div>
            <input type="file" id="imp-file-input" accept=".epub,.fb2,.zip,.docx,.pdf,.txt,.md,.html,.htm,.srt,.vtt" hidden />
          </label>

          <div id="imp-file-meta" style="margin-top:14px;" hidden>
            <div class="grid-2" style="margin-bottom:10px;">
              <div>
                <label class="label">Назва книги (необов'язково)</label>
                <input class="input" id="imp-file-title" placeholder="Визначиться автоматично" />
              </div>
              <div>
                <label class="label">Автор (необов'язково)</label>
                <input class="input" id="imp-file-author" placeholder="Визначиться автоматично" />
              </div>
            </div>
            <label style="display:flex; align-items:center; gap:8px; font-size:13px; margin-bottom:12px; cursor:pointer;">
              <input type="checkbox" id="imp-file-shared" checked />
              <span>Спільна бібліотека (доступна обом профілям)</span>
            </label>
            <button class="btn btn-primary btn-block" id="imp-file-submit">📥 Імпортувати та відкрити</button>
          </div>
        </div>

        <!-- Paste Text Card -->
        <div class="card">
          <div class="card-title"><span>📝 Вставити свій текст, статтю або текст пісні</span></div>
          <form id="imp-paste-form" style="display:flex; flex-direction:column; gap:10px;">
            <div class="grid-2">
              <div>
                <label class="label">Назва тексту *</label>
                <input class="input" id="imp-paste-title" required placeholder="Наприклад: BBC Article або Imagine Dragons" />
              </div>
              <div>
                <label class="label">Автор / Джерело</label>
                <input class="input" id="imp-paste-author" placeholder="Необов'язково" />
              </div>
            </div>
            <div>
              <label class="label">Англійський текст *</label>
              <textarea class="textarea" id="imp-paste-text" required rows="8" placeholder="Встав сюди будь-який англійський текст, уривок книги, новину чи текст пісні..."></textarea>
            </div>
            <button class="btn btn-primary" type="submit" id="imp-paste-btn">📖 Зберегти і почати читати</button>
          </form>
        </div>
      </div>
    `;

    let selectedFile = null;
    const dz = slot.querySelector('#imp-dropzone');
    const fileInput = slot.querySelector('#imp-file-input');
    const metaBox = slot.querySelector('#imp-file-meta');

    function handleChosenFile(f) {
      if (!f) return;
      selectedFile = f;
      dz.querySelector('div:nth-child(2)').textContent = `Обрано: ${f.name} (${(f.size / 1024).toFixed(0)} КБ)`;
      metaBox.hidden = false;
    }

    fileInput?.addEventListener('change', (e) => handleChosenFile(e.target.files?.[0]));
    dz?.addEventListener('dragover', (e) => { e.preventDefault(); dz.classList.add('dragover'); });
    dz?.addEventListener('dragleave', () => dz.classList.remove('dragover'));
    dz?.addEventListener('drop', (e) => {
      e.preventDefault();
      dz.classList.remove('dragover');
      handleChosenFile(e.dataTransfer?.files?.[0]);
    });

    slot.querySelector('#imp-file-submit')?.addEventListener('click', async () => {
      if (!selectedFile) return;
      const btn = slot.querySelector('#imp-file-submit');
      btn.disabled = true;
      btn.textContent = '⏳ Обробляємо книгу...';
      try {
        const titleOv = slot.querySelector('#imp-file-title').value.trim();
        const authorOv = slot.querySelector('#imp-file-author').value.trim();
        const isShared = slot.querySelector('#imp-file-shared').checked;

        let res;
        if (selectedFile.name.toLowerCase().endsWith('.pdf')) {
          btn.textContent = '⏳ Розпізнаємо текст PDF...';
          const extracted = await extractPdfTextInBrowser(selectedFile);
          res = await api.uploadBook({
            filename: selectedFile.name,
            text: extracted,
            format: 'pdf',
            title: titleOv || selectedFile.name.replace(/\.pdf$/i, ''),
            author: authorOv,
            is_shared: isShared,
          });
        } else {
          const b64 = await fileToBase64(selectedFile);
          res = await api.uploadBook({
            filename: selectedFile.name,
            content_base64: b64,
            title: titleOv,
            author: authorOv,
            is_shared: isShared,
          });
        }
        sfx.correct(3);
        app.toast(`Імпортовано «${res.book.title}» (${res.book.total_words} слів)!`, 'ok');
        await refreshLibrary();
        openBookById(res.book.id);
      } catch (err) {
        btn.disabled = false;
        btn.textContent = '📥 Імпортувати та відкрити';
        app.toast(err.message || 'Помилка імпорту файлу', 'err');
      }
    });

    slot.querySelector('#imp-paste-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const btn = slot.querySelector('#imp-paste-btn');
      btn.disabled = true;
      btn.textContent = '⏳ Зберігаємо...';
      try {
        const res = await api.uploadBook({
          title: slot.querySelector('#imp-paste-title').value.trim(),
          author: slot.querySelector('#imp-paste-author').value.trim(),
          text: slot.querySelector('#imp-paste-text').value.trim(),
          format: 'txt',
          is_shared: true,
        });
        sfx.correct(2);
        app.toast(`Збережено «${res.book.title}»!`, 'ok');
        await refreshLibrary();
        openBookById(res.book.id);
      } catch (err) {
        btn.disabled = false;
        btn.textContent = '📖 Зберегти і почати читати';
        app.toast(err.message || 'Помилка збереження тексту', 'err');
      }
    });
  }

  // Initial load
  await refreshLibrary();
  if (params.bookId) {
    await openBookById(Number(params.bookId));
  } else {
    renderShell();
  }
}
