import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { speakGerman } from '../utils/speech';
import LoadingState from '../components/LoadingState';
import AlertMessage from '../components/AlertMessage';
import {
  getVocabularyCatalog, getVocabularyCatalogSummary,
  updateVocabularyCatalogProgress,
} from '../services/api';

const LEVEL_INFO = {
  A1: { name: 'Beginner', detail: 'First words and everyday language' },
  A2: { name: 'Basic user', detail: 'Vocabulary for familiar situations' },
  B1: { name: 'Independent user', detail: 'Vocabulary for daily life, work, and opinions' },
};
const TYPES = [
  ['noun', 'Nouns'], ['verb', 'Verbs'], ['adjective', 'Adjectives'], ['adverb', 'Adverbs'],
  ['preposition', 'Prepositions'], ['connector', 'Connectors'], ['pronoun', 'Pronouns'], ['other', 'Other'],
];
function wordLabel(entry) {
  return entry.word || entry.base_word;
}

function VocabularyRow({ entry, selectedLevel, onFavorite }) {
  const state = entry.progress || {};
  const topics = entry.selected_topics || entry.topics || [];
  return (
    <tr>
      <td className="text-nowrap">
        <div className="fw-bold">{wordLabel(entry)}</div>
        {entry.plural && <small className="text-muted">Plural: {entry.plural}</small>}
        {entry.status !== 'published' && <div><span className="badge text-bg-warning mt-1">Under review</span></div>}
        {(entry.verb_forms || entry.adjective_forms || entry.grammar || entry.source_url) && <details className="small mt-2">
          <summary className="text-primary">Details</summary>
          <div className="pt-1 text-muted text-wrap">
            {entry.verb_forms && <div><strong>Verb forms:</strong> {entry.verb_forms.source_forms_text || (entry.verb_forms.forms || []).join(', ')}</div>}
            {entry.adjective_forms && <div><strong>Comparison:</strong> {[entry.adjective_forms.comparative, entry.adjective_forms.superlative].filter(Boolean).join(' · ')}</div>}
            {entry.grammar?.required_preposition && <div><strong>Preposition:</strong> {entry.grammar.required_preposition} {entry.grammar.case || ''}</div>}
            <div><strong>Source:</strong> {entry.source || 'DeutschLernen AI'}</div>
            {entry.source_url && <a href={entry.source_url} target="_blank" rel="noreferrer">Goethe-Institut reference</a>}
          </div>
        </details>}
      </td>
      <td className="vocabulary-meaning">{entry.meaning_en || <span className="text-muted">Translation pending</span>}</td>
      <td><span className="badge text-bg-light border">{selectedLevel}</span></td>
      <td className="small">{topics.join(', ') || '—'}<div className="text-muted">{TYPES.find(([key]) => key === entry.word_type)?.[1] || 'Other'}</div></td>
      <td>
        <div className="d-flex gap-1">
          <button className={`btn btn-sm ${state.favorite ? 'btn-warning' : 'btn-outline-secondary'}`} aria-label={state.favorite ? 'Remove from favorites' : 'Add to favorites'} title={state.favorite ? 'Remove favorite' : 'Add favorite'} onClick={() => onFavorite(entry, !state.favorite)}>
            <i className={`bi ${state.favorite ? 'bi-star-fill' : 'bi-star'}`} />
          </button>
          <button className="btn btn-sm btn-outline-primary" aria-label={`Listen to ${wordLabel(entry)}`} title="Play pronunciation" onClick={() => speakGerman(entry.base_word || entry.word)}>
            <i className="bi bi-volume-up-fill" />
          </button>
        </div>
      </td>
    </tr>
  );
}

export default function VocabularyLibrary() {
  const [summary, setSummary] = useState(null);
  const [level, setLevel] = useState('A1');
  const [topic, setTopic] = useState('');
  const [wordType, setWordType] = useState('');
  const [favoriteOnly, setFavoriteOnly] = useState(false);
  const [sort, setSort] = useState('alphabetical');
  const [searchText, setSearchText] = useState('');
  const [search, setSearch] = useState('');
  const [offset, setOffset] = useState(0);
  const [pageData, setPageData] = useState({ items: [], total: 0, limit: 40 });
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState('');

  const loadSummary = useCallback(async () => {
    try { setSummary(await getVocabularyCatalogSummary()); }
    catch (err) { setError(err.response?.data?.detail || 'Could not load vocabulary.'); }
  }, []);

  useEffect(() => { loadSummary(); }, [loadSummary]);
  useEffect(() => {
    const timer = window.setTimeout(() => { setOffset(0); setSearch(searchText.trim()); }, 250);
    return () => window.clearTimeout(timer);
  }, [searchText]);

  const loadPage = useCallback(async () => {
    setBusy(true);
    setError('');
    try {
      const params = { level, offset, limit: 40, sort };
      if (topic) params.topic = topic;
      if (wordType) params.word_type = wordType;
      if (favoriteOnly) params.favorite = true;
      if (search) params.search = search;
      const data = await getVocabularyCatalog(params);
      setPageData(data);
    } catch (err) { setError(err.response?.data?.detail || 'Could not load vocabulary.'); }
    finally { setBusy(false); }
  }, [favoriteOnly, level, offset, search, sort, topic, wordType]);

  useEffect(() => { loadPage(); }, [loadPage]);

  const topics = useMemo(() => Object.keys(summary?.topics?.[level] || {}).sort((a, b) => a.localeCompare(b, 'de')), [level, summary]);
  const updateFavorite = async (entry, favorite) => {
    try {
      const updated = await updateVocabularyCatalogProgress(entry.id, { favorite });
      setPageData((data) => ({ ...data, items: data.items.map((item) => item.id === entry.id ? updated : item) }));
    } catch (err) { setError(err.response?.data?.detail || 'Could not update favorite.'); }
  };
  return (
    <div className="container-fluid p-0">
      <header className="learning-page-heading d-flex flex-wrap align-items-start justify-content-between gap-3 mb-4">
        <div><div className="text-uppercase small text-primary fw-bold">German vocabulary · A1–B1</div><h1 className="h3 fw-bold mb-1">Goethe Vocabulary Library</h1><p className="text-muted mb-0">Browse and search German vocabulary by level and topic.</p></div>
      </header>
      {error && <AlertMessage type="danger" message={error} onRetry={() => { loadSummary(); loadPage(); }} dismissible onDismiss={() => setError('')} />}
      <div className="row g-3 mb-4">
        {Object.entries(LEVEL_INFO).map(([key, info]) => {
          const data = summary?.levels?.[key] || { total: 0 };
          return <div className="col-12 col-md-4" key={key}><button className={`card w-100 h-100 text-start ${level === key ? 'border-primary shadow-sm' : 'border-0 shadow-sm'}`} onClick={() => { setLevel(key); setTopic(''); setOffset(0); }}>
            <div className="card-body"><div className="d-flex align-items-center justify-content-between"><span className="h4 fw-bold mb-0">{key}</span><span className="small text-muted">{info.name}</span></div><p className="small text-muted mt-2 mb-3">{info.detail}</p><span className="badge rounded-pill text-bg-light border">{data.total.toLocaleString()} words</span></div>
          </button></div>;
        })}
      </div>
      <section className="card border-0 shadow-sm mb-3"><div className="card-body"><div className="row g-2 align-items-end">
        <div className="col-12 col-lg-5"><label className="form-label small" htmlFor="catalog-search">Search</label><div className="input-group"><span className="input-group-text"><i className="bi bi-search" /></span><input id="catalog-search" className="form-control" value={searchText} onChange={(event) => setSearchText(event.target.value)} placeholder="Search German words or English meanings" /></div></div>
        <div className="col-6 col-lg-2"><label className="form-label small" htmlFor="catalog-topic">Topic</label><select id="catalog-topic" className="form-select" value={topic} onChange={(event) => { setTopic(event.target.value); setOffset(0); }}><option value="">All topics</option>{topics.map((item) => <option key={item}>{item}</option>)}</select></div>
        <div className="col-6 col-lg-2"><label className="form-label small" htmlFor="catalog-type">Word type</label><select id="catalog-type" className="form-select" value={wordType} onChange={(event) => { setWordType(event.target.value); setOffset(0); }}><option value="">All word types</option>{TYPES.map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></div>
        <div className="col-6 col-lg-3"><label className="form-label small" htmlFor="catalog-sort">Sort by</label><select id="catalog-sort" className="form-select" value={sort} onChange={(event) => setSort(event.target.value)}><option value="alphabetical">Alphabetical</option><option value="recent">Recently added</option></select></div>
      </div><div className="d-flex flex-wrap gap-2 mt-3"><button className={`btn btn-sm ${favoriteOnly ? 'btn-warning' : 'btn-outline-secondary'}`} onClick={() => { setFavoriteOnly((value) => !value); setOffset(0); }}><i className="bi bi-star me-1" />Favorites</button><span className="small text-muted align-self-center">{pageData.total.toLocaleString()} entries in {level}</span></div>
      </div></section>
      {busy ? <LoadingState message="Loading vocabulary…" /> : pageData.items.length === 0 ? <div className="card border-0 shadow-sm p-5 text-center"><i className="bi bi-journal-text display-5 text-muted mb-3" /><h2 className="h5 fw-bold">No words found</h2><p className="text-muted mb-0">Try changing your search or filters. Entries marked “Under review” are visible, but their translations may still need review.</p></div> : <>
        <div className="card border-0 shadow-sm overflow-hidden">
          <div className="table-responsive vocabulary-table-wrap">
            <table className="table table-hover align-middle mb-0 vocabulary-table">
              <thead className="table-light"><tr><th scope="col">German word</th><th scope="col">English meaning</th><th scope="col">Level</th><th scope="col">Topic</th><th scope="col"><span className="visually-hidden">Actions</span></th></tr></thead>
              <tbody>{pageData.items.map((entry) => <VocabularyRow key={entry.id} entry={entry} selectedLevel={level} onFavorite={updateFavorite} />)}</tbody>
            </table>
          </div>
        </div>
        <nav className="d-flex justify-content-between align-items-center py-4" aria-label="Vocabulary pages"><button className="btn btn-outline-secondary" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - pageData.limit))}>Previous</button><span className="small text-muted">{offset + 1}–{Math.min(offset + pageData.limit, pageData.total)} of {pageData.total}</span><button className="btn btn-outline-secondary" disabled={offset + pageData.limit >= pageData.total} onClick={() => setOffset(offset + pageData.limit)}>Next</button></nav>
      </>}
      <p className="small text-muted mt-4 mb-0">The Goethe-Institut word lists are used as references. Translations, examples, and exercises are created independently. This learning resource is not affiliated with or endorsed by Goethe-Institut. <a href="https://www.goethe.de/ins/us/en/spr/prf/ueb/pa1.html" target="_blank" rel="noreferrer">A1 reference</a> · <a href="https://www.goethe.de/ins/us/en/spr/prf/ueb/pa2.html" target="_blank" rel="noreferrer">A2 reference</a> · <a href="https://www.goethe.de/ins/us/en/spr/prf/ueb/pb1.html" target="_blank" rel="noreferrer">B1 reference</a></p>
    </div>
  );
}
