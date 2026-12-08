import React, { useCallback, useEffect, useState } from 'react';
import AlertMessage from '../components/AlertMessage';
import LoadingState from '../components/LoadingState';
import {
  getAdminVocabularyCatalog, importAdminVocabulary, previewAdminVocabularyImport,
  updateAdminVocabularyEntry,
} from '../services/api';

const toEntryInput = (entry) => ({
  word: entry.word || entry.base_word || '', base_word: entry.base_word || '', article: entry.article || undefined,
  plural: entry.plural || undefined, meaning_en: entry.meaning_en || '', meaning_hi: entry.meaning_hi || undefined,
  word_type: entry.word_type || 'other', levels: entry.levels || ['A1'], topics: entry.topics || ['Alltag und Lebenssituationen'],
  example_de: entry.example_de || undefined, example_en: entry.example_en || undefined,
  verb_forms: entry.verb_forms || undefined, adjective_forms: entry.adjective_forms || undefined, grammar: entry.grammar || undefined,
  source: entry.source || 'supplementary', source_url: entry.source_url || undefined, source_pages: entry.source_pages || undefined,
  review_required: Boolean(entry.review_required), status: entry.status || 'draft',
});

function parseCsv(text) {
  const lines = text.split(/\r?\n/).filter((line) => line.trim());
  if (!lines.length) return [];
  const headers = lines.shift().split(',').map((value) => value.trim());
  return lines.map((line) => {
    const values = line.split(',');
    const item = Object.fromEntries(headers.map((key, index) => [key, (values[index] || '').trim()]));
    for (const key of ['levels', 'topics']) item[key] = item[key] ? item[key].split('|').map((value) => value.trim()).filter(Boolean) : [];
    for (const key of ['article', 'plural', 'example_de', 'example_en', 'source_url']) if (!item[key]) delete item[key];
    return item;
  });
}

export default function AdminVocabularyPage() {
  const [level, setLevel] = useState('A1');
  const [search, setSearch] = useState('');
  const [data, setData] = useState({ items: [], total: 0, offset: 0, limit: 50 });
  const [counts, setCounts] = useState({});
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [selected, setSelected] = useState(null);
  const [preview, setPreview] = useState(null);
  const [updateExisting, setUpdateExisting] = useState(false);

  const load = useCallback(async () => {
    setBusy(true); setError('');
    try {
      const response = await getAdminVocabularyCatalog({ level, search: search.trim() || undefined, offset: data.offset, limit: 50 });
      setData(response);
    } catch (err) { setError(err.response?.data?.detail || 'Could not load vocabulary catalog.'); }
    finally { setBusy(false); }
  }, [data.offset, level, search]);

  const loadCounts = useCallback(async () => {
    try {
      const results = await Promise.all(['A1', 'A2', 'B1'].map((item) => getAdminVocabularyCatalog({ level: item, limit: 1 })));
      setCounts(Object.fromEntries(['A1', 'A2', 'B1'].map((item, index) => [item, results[index].total])));
    } catch { /* The filtered table still reports the selected level total. */ }
  }, []);

  useEffect(() => { load(); }, [load]);
  useEffect(() => { loadCounts(); }, [loadCounts]);

  const handleImportFile = async (event) => {
    const file = event.target.files?.[0];
    if (!file) return;
    try {
      const text = await file.text();
      const parsed = file.name.toLowerCase().endsWith('.csv') ? parseCsv(text) : JSON.parse(text);
      const entries = Array.isArray(parsed) ? parsed : parsed.entries;
      if (!Array.isArray(entries) || !entries.length) throw new Error('The file must contain a non-empty JSON array or CSV rows.');
      const result = await previewAdminVocabularyImport({ entries, update_existing: updateExisting });
      setPreview({ entries: result.entries, duplicates: result.duplicates, total: entries.length });
      setNotice(`Preview ready: ${result.valid_count} new or editable entries; ${result.duplicate_count} duplicates skipped.`);
    } catch (err) { setError(err.response?.data?.detail || err.message || 'Could not read import file.'); }
    finally { event.target.value = ''; }
  };

  const commitImport = async () => {
    if (!preview?.entries?.length) return;
    try {
      const result = await importAdminVocabulary({ entries: preview.entries, update_existing: updateExisting });
      setNotice(`Import complete: ${result.inserted} added, ${result.updated} updated, ${result.duplicates_skipped} duplicates skipped.`);
      setPreview(null); await load(); await loadCounts();
    } catch (err) { setError(err.response?.data?.detail || 'Import failed.'); }
  };

  const saveEntry = async (event) => {
    event.preventDefault();
    try {
      const result = await updateAdminVocabularyEntry(selected.id, toEntryInput(selected));
      setNotice(`Saved ${result.word}.`); setSelected(null); await load(); await loadCounts();
    } catch (err) { setError(err.response?.data?.detail || 'Could not save vocabulary entry.'); }
  };

  return <div className="container-fluid p-0">
    <header className="learning-page-heading d-flex flex-wrap justify-content-between align-items-start gap-3 mb-4"><div><div className="small fw-bold text-uppercase text-primary">Site management</div><h1 className="h3 fw-bold mb-1">Vocabulary Management</h1><p className="text-muted mb-0">Review Goethe source entries, edit enrichment, and safely import CSV or JSON.</p></div><label className="btn btn-primary"><i className="bi bi-upload me-2" />Preview import<input type="file" accept=".json,.csv,application/json,text/csv" className="visually-hidden" onChange={handleImportFile} /></label></header>
    {notice && <div className="alert alert-info alert-dismissible" role="status">{notice}<button className="btn-close" aria-label="Dismiss" onClick={() => setNotice('')} /></div>}
    {error && <AlertMessage type="danger" message={error} onRetry={() => { load(); loadCounts(); }} dismissible onDismiss={() => setError('')} />}
    <div className="row g-3 mb-4">{['A1', 'A2', 'B1'].map((item) => <div className="col-4" key={item}><button className={`card w-100 text-start ${level === item ? 'border-primary' : ''}`} onClick={() => { setLevel(item); setData((old) => ({ ...old, offset: 0 })); }}><div className="card-body"><div className="h4 fw-bold">{item}</div><div>{(counts[item] ?? (level === item ? data.total : 0)).toLocaleString()} catalog entries</div></div></button></div>)}</div>
    <div className="card border-0 shadow-sm mb-3"><div className="card-body d-flex flex-wrap gap-3 align-items-end"><div className="flex-grow-1"><label className="form-label small" htmlFor="admin-vocab-search">Search</label><input id="admin-vocab-search" className="form-control" value={search} onChange={(event) => { setSearch(event.target.value); setData((old) => ({ ...old, offset: 0 })); }} placeholder="German word or English meaning" /></div><div className="form-check"><input id="update-existing" type="checkbox" className="form-check-input" checked={updateExisting} onChange={(event) => setUpdateExisting(event.target.checked)} /><label htmlFor="update-existing" className="form-check-label">Allow updating duplicates</label></div><span className="small text-muted">{data.total.toLocaleString()} entries for {level}</span></div></div>
    {preview && <div className="card border-primary mb-3"><div className="card-body"><div className="d-flex justify-content-between align-items-start gap-3"><div><h2 className="h5">Import preview</h2><p className="small text-muted">{preview.entries.length} ready from {preview.total}; {preview.duplicates.length} duplicates detected. Existing learner progress is not affected.</p></div><button className="btn-close" aria-label="Close preview" onClick={() => setPreview(null)} /></div><div className="table-responsive" style={{ maxHeight: 300 }}><table className="table table-sm"><thead><tr><th>German</th><th>Meaning</th><th>Levels</th><th>Source</th></tr></thead><tbody>{preview.entries.slice(0, 30).map((entry, index) => <tr key={`${entry.word}-${index}`}><td>{entry.word}</td><td>{entry.meaning_en || 'Needs review'}</td><td>{(entry.levels || []).join(', ')}</td><td>{entry.source || 'Supplementary'}</td></tr>)}</tbody></table></div>{preview.duplicates.length > 0 && <details><summary>{preview.duplicates.length} duplicates skipped</summary><ul className="small mt-2">{preview.duplicates.slice(0, 50).map((item, index) => <li key={index}>{item.word}: {item.reason}</li>)}</ul></details>}<button className="btn btn-primary" disabled={!preview.entries.length} onClick={commitImport}>Import {preview.entries.length} entries</button></div></div>}
    {busy ? <LoadingState message="Loading catalog entries …" /> : <div className="card border-0 shadow-sm"><div className="table-responsive"><table className="table align-middle mb-0"><thead><tr><th>Word</th><th>Meaning</th><th>Topic</th><th>Level</th><th>Review</th><th /></tr></thead><tbody>{data.items.map((entry) => <tr key={entry.id}><td><strong>{entry.word}</strong>{entry.article && <span className="badge text-bg-light border ms-2">{entry.article}</span>}</td><td>{entry.meaning_en || <span className="text-warning">Missing enrichment</span>}</td><td>{(entry.topics || []).join(', ')}</td><td>{(entry.levels || []).join(', ')}</td><td>{entry.status}{entry.review_required && <span className="badge text-bg-warning ms-1">Needs review</span>}</td><td><button className="btn btn-sm btn-outline-primary" onClick={() => setSelected({ ...entry })}>Edit</button></td></tr>)}{!data.items.length && <tr><td colSpan="6" className="text-center text-muted py-4">No entries for this filter.</td></tr>}</tbody></table></div><div className="card-footer d-flex justify-content-between align-items-center"><button className="btn btn-sm btn-outline-secondary" disabled={!data.offset} onClick={() => setData((old) => ({ ...old, offset: Math.max(0, old.offset - old.limit) }))}>Previous</button><span className="small text-muted">{data.offset + 1}–{Math.min(data.offset + data.limit, data.total)} / {data.total}</span><button className="btn btn-sm btn-outline-secondary" disabled={data.offset + data.limit >= data.total} onClick={() => setData((old) => ({ ...old, offset: old.offset + old.limit }))}>Next</button></div></div>}
    {selected && <div className="modal d-block" role="dialog" aria-modal="true" style={{ background: 'rgba(0,0,0,.45)' }}><div className="modal-dialog modal-lg modal-dialog-centered"><form className="modal-content" onSubmit={saveEntry}><div className="modal-header"><h2 className="modal-title h5">Edit {selected.word}</h2><button type="button" className="btn-close" onClick={() => setSelected(null)} /></div><div className="modal-body"><div className="row g-3">{[['word','German word'],['base_word','Base word'],['meaning_en','English meaning'],['plural','Plural'],['example_de','Original example (German)'],['example_en','Example translation'],['topics','Topics (comma separated)'],['levels','Levels (comma separated)'],['source','Source']].map(([key,label]) => <div className="col-md-6" key={key}><label className="form-label small">{label}</label><input className="form-control" value={Array.isArray(selected[key]) ? selected[key].join(', ') : selected[key] || ''} onChange={(event) => setSelected((old) => ({ ...old, [key]: ['topics','levels'].includes(key) ? event.target.value.split(',').map((value) => value.trim()).filter(Boolean) : event.target.value }))} /></div>)}<div className="col-md-6"><label className="form-label small">Status</label><select className="form-select" value={selected.status || 'draft'} onChange={(event) => setSelected((old) => ({ ...old, status: event.target.value }))}><option value="draft">Draft</option><option value="published">Published</option><option value="unpublished">Unpublished</option></select></div><div className="col-md-6 form-check ms-2"><input className="form-check-input" id="needs-review" type="checkbox" checked={Boolean(selected.review_required)} onChange={(event) => setSelected((old) => ({ ...old, review_required: event.target.checked }))} /><label className="form-check-label" htmlFor="needs-review">Needs editorial review</label></div></div></div><div className="modal-footer"><button type="button" className="btn btn-outline-secondary" onClick={() => setSelected(null)}>Cancel</button><button type="submit" className="btn btn-primary">Save entry</button></div></form></div></div>}
  </div>;
}
