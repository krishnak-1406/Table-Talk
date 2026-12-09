const fileInput = document.querySelector('#file');
const uploadButton = document.querySelector('#upload');
const uploadStatus = document.querySelector('#upload-status');
const workspace = document.querySelector('#workspace');
const question = document.querySelector('#question');
const askButton = document.querySelector('#ask');
const queryStatus = document.querySelector('#query-status');
const themeToggle = document.querySelector('#theme-toggle');
const themeLabel = document.querySelector('#theme-label');
let datasetId = null;
let uploadedFile = null;

const savedTheme = localStorage.getItem('tabletalk-theme');
setTheme(savedTheme || (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'));
fileInput.addEventListener('change', () => { uploadButton.disabled = !fileInput.files.length; });
uploadButton.addEventListener('click', upload);
askButton.addEventListener('click', ask);
question.addEventListener('keydown', (event) => { if (event.key === 'Enter') ask(); });
themeToggle.addEventListener('click', () => setTheme(document.body.dataset.theme === 'dark' ? 'light' : 'dark'));

async function upload() {
  const file = fileInput.files[0];
  if (!file) return;
  const body = new FormData(); body.append('file', file);
  uploadButton.disabled = true; uploadStatus.textContent = 'Reading and profiling your data…';
  try {
    const response = await fetch('/api/upload', { method: 'POST', body });
    const data = await readJson(response);
    datasetId = data.dataset_id;
    uploadedFile = file;
    document.querySelector('#filename').textContent = data.filename;
    document.querySelector('#summary').textContent = `${data.rows.toLocaleString()} rows · ${data.columns.length} columns`;
    document.querySelector('#columns').innerHTML = data.columns.map(c => `<span>${escapeHtml(c.name)} <i>${escapeHtml(c.type)}</i></span>`).join('');
    document.querySelector('#preview-count').textContent = `Showing ${data.preview.length} of ${data.rows.toLocaleString()} rows`;
    workspace.hidden = false; document.querySelector('#result').hidden = true; uploadStatus.textContent = 'Dataset ready.'; renderTable(data.preview, '#preview-table');
  } catch (error) { uploadStatus.textContent = error.message; }
  uploadButton.disabled = false;
}

async function ask() {
  const text = question.value.trim();
  if (!datasetId || !text) return;
  askButton.disabled = true; queryStatus.textContent = 'Generating and validating a database query…';
  try {
    let response = await postQuery(datasetId, text);
    if (response.status === 404 && uploadedFile) {
      const body = new FormData(); body.append('file', uploadedFile);
      const reuploadResponse = await fetch('/api/upload', { method: 'POST', body });
      const reuploaded = await readJson(reuploadResponse);
      datasetId = reuploaded.dataset_id;
      response = await postQuery(datasetId, text);
    }
    const data = await readJson(response);
    document.querySelector('#answer').textContent = data.answer;
    document.querySelector('#sql').textContent = data.sql;
    renderTable(data.rows, '#result-table'); document.querySelector('#result').hidden = false; queryStatus.textContent = '';
  } catch (error) { queryStatus.textContent = error.message; }
  askButton.disabled = false;
}

function postQuery(id, text) {
  return fetch('/api/query', { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify({dataset_id: id, question: text}) });
}

async function readJson(response) { const data = await response.json(); if (!response.ok) throw new Error(data.detail || 'Something went wrong.'); return data; }
function escapeHtml(value) { return String(value ?? '').replace(/[&<>'"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[c])); }
function renderTable(rows, selector) { const target = document.querySelector(selector); if (!rows.length) { target.innerHTML = '<p>No matching rows.</p>'; return; } const headers = Object.keys(rows[0]); target.innerHTML = `<table><thead><tr>${headers.map(h => `<th>${escapeHtml(h)}</th>`).join('')}</tr></thead><tbody>${rows.map(r => `<tr>${headers.map(h => `<td>${escapeHtml(r[h])}</td>`).join('')}</tr>`).join('')}</tbody></table>`; }
function setTheme(theme) { const isDark = theme === 'dark'; document.body.dataset.theme = isDark ? 'dark' : 'light'; themeToggle.setAttribute('aria-pressed', String(isDark)); themeToggle.setAttribute('aria-label', `Switch to ${isDark ? 'light' : 'dark'} theme`); themeToggle.querySelector('[aria-hidden]').textContent = isDark ? '☀' : '☾'; themeLabel.textContent = isDark ? 'Light mode' : 'Dark mode'; localStorage.setItem('tabletalk-theme', theme); }
