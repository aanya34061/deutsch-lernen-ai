import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { getGoetheAttempt, saveGoetheAttempt, startGoetheAttempt, submitGoetheAttempt } from '../services/api';
import LoadingState from '../components/LoadingState';
import { stopSpeech } from '../utils/speech';

const MODULE_ORDER = ['hoeren', 'lesen', 'schreiben', 'sprechen'];
const MODULE_LABELS = { hoeren: 'HÖREN', lesen: 'LESEN', schreiben: 'SCHREIBEN', sprechen: 'SPRECHEN' };
const formatTime = (value) => `${Math.floor(value / 60).toString().padStart(2, '0')}:${(value % 60).toString().padStart(2, '0')}`;

export default function GoetheAttemptPage() {
  const { testId } = useParams();
  const navigate = useNavigate();
  const [attempt, setAttempt] = useState(null);
  const [activeModule, setActiveModule] = useState('hoeren');
  const [answers, setAnswers] = useState({});
  const [remaining, setRemaining] = useState(0);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [audioProgress, setAudioProgress] = useState(0);
  const [audioPlaying, setAudioPlaying] = useState(false);
  const [recording, setRecording] = useState(false);
  const [recordedAudio, setRecordedAudio] = useState('');
  const [micMessage, setMicMessage] = useState('');
  const recognitionRef = useRef(null);
  const recorderRef = useRef(null);
  const streamRef = useRef(null);
  const chunksRef = useRef([]);
  const submitLock = useRef(false);
  const answersRef = useRef(answers);
  const deadlineRef = useRef(null);
  const timerSubmitRef = useRef(false);

  useEffect(() => { answersRef.current = answers; }, [answers]);

  const submit = useCallback(async (isAutomatic = false) => {
    if (!attempt?.attempt_id || submitLock.current) return;
    if (!isAutomatic && !window.confirm('Submit this complete mock test? You will not be able to change your answers afterward.')) return;
    submitLock.current = true;
    setSubmitting(true);
    setError('');
    stopSpeech();
    try {
      const result = await submitGoetheAttempt(attempt.attempt_id, answersRef.current);
      navigate(`/goethe-exam/result/${attempt.attempt_id}`, { replace: true, state: { result } });
    } catch (err) {
      submitLock.current = false;
      setError(err.response?.data?.detail?.message || err.response?.data?.detail || err.message || 'Could not submit this test. Your saved answers are still available.');
    } finally {
      setSubmitting(false);
    }
  }, [attempt?.attempt_id, navigate]);

  useEffect(() => {
    let active = true;
    const load = async () => {
      setLoading(true);
      setError('');
      try {
        const started = await startGoetheAttempt(decodeURIComponent(testId));
        if (!active) return;
        let full = started;
        if (!started.test || !started.answers) full = await getGoetheAttempt(started.attempt_id);
        if (!active) return;
        setAttempt(full);
        setAnswers(full.answers || {});
        setActiveModule(full.test.module_order?.[0] || 'hoeren');
        answersRef.current = full.answers || {};
        setRemaining(full.remaining_seconds || 0);
        deadlineRef.current = Date.now() + (full.remaining_seconds || 0) * 1000;
        if (full.status === 'submitted') navigate(`/goethe-exam/result/${full.attempt_id}`, { replace: true });
      } catch (err) {
        if (active) setError(err.response?.data?.detail?.message || err.response?.data?.detail || err.message || 'Could not open this mock test.');
      } finally {
        if (active) setLoading(false);
      }
    };
    load();
    return () => { active = false; };
  }, [testId, navigate]);

  const updateAnswer = (id, value) => {
    setAnswers((previous) => {
      const next = { ...previous, [id]: value };
      answersRef.current = next;
      return next;
    });
  };

  useEffect(() => {
    if (!attempt?.attempt_id || attempt.status !== 'in_progress' || loading) return undefined;
    const timer = window.setTimeout(async () => {
      setSaving(true);
      try { await saveGoetheAttempt(attempt.attempt_id, answers); }
      catch (err) { if (err.response?.status !== 409) setError('Autosave is temporarily unavailable. Keep this page open and try submitting again.'); }
      finally { setSaving(false); }
    }, 700);
    return () => window.clearTimeout(timer);
  }, [answers, attempt?.attempt_id, attempt?.status, loading]);

  useEffect(() => {
    if (!deadlineRef.current || attempt?.status !== 'in_progress' || loading) return undefined;
    const interval = window.setInterval(() => {
      const seconds = Math.max(0, Math.ceil((deadlineRef.current - Date.now()) / 1000));
      setRemaining(seconds);
      if (seconds <= 0 && !timerSubmitRef.current) {
        timerSubmitRef.current = true;
        submit(true);
      }
    }, 1000);
    return () => window.clearInterval(interval);
  }, [attempt?.status, loading, submit]);

  useEffect(() => () => {
    stopSpeech();
    recognitionRef.current?.stop?.();
    recorderRef.current?.stop?.();
    streamRef.current?.getTracks?.().forEach((track) => track.stop());
    if (recordedAudio) URL.revokeObjectURL(recordedAudio);
  }, [recordedAudio]);

  const playAudio = (script) => {
    if (!script || !('speechSynthesis' in window)) { setError('Audio playback is not supported in this browser.'); return; }
    stopSpeech();
    const utterance = new SpeechSynthesisUtterance(script);
    utterance.lang = 'de-DE';
    utterance.rate = attempt?.level === 'B1' ? 0.9 : 0.78;
    utterance.onboundary = (event) => setAudioProgress(Math.min(100, Math.round((event.charIndex / script.length) * 100)));
    utterance.onend = () => { setAudioPlaying(false); setAudioProgress(100); };
    utterance.onerror = () => setAudioPlaying(false);
    window.speechSynthesis.speak(utterance);
    setAudioPlaying(true);
    setAudioProgress(0);
  };

  const startRecording = async (taskId) => {
    setMicMessage('');
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
      setMicMessage('Audio recording is not supported in this browser. You can type your spoken response below.');
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      const recorder = new MediaRecorder(stream);
      recorderRef.current = recorder;
      chunksRef.current = [];
      recorder.ondataavailable = (event) => { if (event.data.size) chunksRef.current.push(event.data); };
      recorder.onstop = () => {
        const blob = new Blob(chunksRef.current, { type: recorder.mimeType || 'audio/webm' });
        if (recordedAudio) URL.revokeObjectURL(recordedAudio);
        setRecordedAudio(URL.createObjectURL(blob));
        stream.getTracks().forEach((track) => track.stop());
        streamRef.current = null;
      };
      recorder.start();
      setRecording(true);

      const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
      if (SpeechRecognition) {
        const recognition = new SpeechRecognition();
        recognitionRef.current = recognition;
        recognition.lang = 'de-DE';
        recognition.interimResults = false;
        recognition.continuous = true;
        recognition.onresult = (event) => {
          const transcript = Array.from(event.results).slice(event.resultIndex).map((row) => row[0].transcript).join(' ');
          if (transcript) updateAnswer(taskId, `${answersRef.current[taskId] || ''}${answersRef.current[taskId] ? ' ' : ''}${transcript}`.slice(0, 5000));
        };
        recognition.onerror = (event) => setMicMessage(event.error === 'not-allowed' ? 'Microphone permission was denied. Enable microphone access in your browser settings, or type your response.' : `Speech transcription stopped (${event.error}). You can continue by typing.`);
        recognition.start();
      } else {
        setMicMessage('Your recording will be saved for playback. Speech-to-text is unavailable here, so type a short transcript to receive AI feedback.');
      }
    } catch (err) {
      setMicMessage(err.name === 'NotAllowedError' ? 'Microphone permission was denied. Enable microphone access in your browser settings, or type your response.' : 'Could not access the microphone. Check the browser permission and try again.');
    }
  };

  const stopRecording = () => {
    recognitionRef.current?.stop?.();
    if (recorderRef.current?.state === 'recording') recorderRef.current.stop();
    setRecording(false);
  };

  if (loading) return <LoadingState message="Preparing your saved Goethe-format mock test…" />;
  if (error && !attempt) return <div className="goethe-error"><div className="alert alert-warning">{error}</div><Link className="btn btn-outline-primary" to="/goethe-exam">Back to exam preparation</Link></div>;
  if (!attempt) return null;

  const module = attempt.test.modules[activeModule];
  const moduleOrder = attempt.test.module_order || MODULE_ORDER;
  const answered = Object.keys(answers).length;
  const totalQuestions = Object.values(attempt.test.modules).reduce((count, item) => count + item.tasks.reduce((sum, task) => sum + (task.questions?.length || 1), 0), 0);

  return (
    <div className="goethe-runner">
      <header className="goethe-runner-top">
        <div><span className="goethe-level-tag">{attempt.level} · GOETHE-FORMAT PRACTICE</span><h1>{attempt.test.title}</h1><p className="text-muted mb-0">{attempt.test.theme} · Answers autosave to your account {saving ? '· Saving…' : '· Saved'}</p></div>
        <div className={`goethe-timer ${remaining < 300 ? 'urgent' : ''}`} aria-live="polite"><i className="bi bi-clock-history" /><span>{formatTime(remaining)}</span><small>remaining</small></div>
      </header>
      {error && <div className="alert alert-warning py-2" role="alert">{error}</div>}
      <div className="goethe-test-progress"><div className="progress"><div className="progress-bar" style={{ width: `${Math.min(100, Math.round(answered / Math.max(totalQuestions, 1) * 100))}%` }} /></div><span>{answered} answer fields saved</span></div>

      <nav className="goethe-module-tabs" aria-label="Exam modules">
        {moduleOrder.map((key) => <button type="button" key={key} className={activeModule === key ? 'active' : ''} onClick={() => { stopSpeech(); setAudioPlaying(false); setActiveModule(key); }}>{MODULE_LABELS[key]}<small>{attempt.test.modules[key].duration_minutes} min</small></button>)}
      </nav>

      <section className="goethe-task-panel">
        <div className="goethe-task-heading"><div><span className="goethe-level-tag">{MODULE_LABELS[activeModule]}</span><h2>{module.title}</h2></div><span className="badge text-bg-light">Suggested module time: {module.duration_minutes} min</span></div>
        {module.tasks.map((task, taskIndex) => (
          <article className="goethe-task" key={task.task_id}>
            <h3>Task {taskIndex + 1}</h3>
            <p className="goethe-instruction">{task.instructions}</p>
            {activeModule === 'hoeren' && <div className="goethe-audio-player"><div className="d-flex flex-wrap align-items-center gap-2"><button className="btn btn-primary" type="button" onClick={() => audioPlaying ? (window.speechSynthesis.pause(), setAudioPlaying(false)) : (window.speechSynthesis.paused ? (window.speechSynthesis.resume(), setAudioPlaying(true)) : playAudio(task.audio_script))}><i className={`bi ${audioPlaying ? 'bi-pause-fill' : 'bi-play-fill'} me-1`} />{audioPlaying ? 'Pause' : 'Play German audio'}</button><button className="btn btn-sm btn-outline-secondary" type="button" onClick={() => { stopSpeech(); setAudioPlaying(false); setAudioProgress(0); }}>Stop</button><span className="small text-muted">Original browser-generated German audio · Replay allowed</span></div><div className="progress mt-3" aria-label="Audio playback progress"><div className="progress-bar" style={{ width: `${audioProgress}%` }} /></div></div>}
            {activeModule === 'lesen' && <div className="goethe-reading-text">{task.source_text}</div>}
            {activeModule === 'schreiben' && <div className="goethe-writing-task"><label className="form-label fw-semibold" htmlFor={task.task_id}>Your response <span className="text-muted fw-normal">({String(answers[task.task_id] || '').trim().split(/\s+/).filter(Boolean).length} words · target at least {task.minimum_words})</span></label><textarea id={task.task_id} className="form-control" rows="10" maxLength="5000" value={answers[task.task_id] || ''} onChange={(event) => updateAnswer(task.task_id, event.target.value)} placeholder="Write your answer in German…" /><small className="text-muted">Practice feedback from the configured AI may include corrections and a suggested version.</small></div>}
            {activeModule === 'sprechen' && <div className="goethe-speaking-task"><div className="alert alert-light border"><i className="bi bi-person-lines-fill me-2 text-primary" />Prepare your response, then speak or type a transcript for AI practice feedback. For speaking with a partner, read both roles aloud or practise with another learner.</div><div className="d-flex flex-wrap gap-2 mb-2"><button type="button" className={`btn ${recording ? 'btn-danger' : 'btn-outline-primary'}`} onClick={() => recording ? stopRecording() : startRecording(task.task_id)}><i className={`bi ${recording ? 'bi-stop-fill' : 'bi-mic-fill'} me-1`} />{recording ? 'Stop recording' : 'Record response'}</button>{recordedAudio && <audio src={recordedAudio} controls aria-label="Review your speaking recording" />}</div>{micMessage && <p className="small text-warning-emphasis" role="status">{micMessage}</p>}<label htmlFor={task.task_id} className="form-label fw-semibold">Transcript / typed response</label><textarea id={task.task_id} className="form-control" rows="7" maxLength="5000" value={answers[task.task_id] || ''} onChange={(event) => updateAnswer(task.task_id, event.target.value)} placeholder="Write or dictate your spoken response in German…" /></div>}
            {task.questions?.map((question, index) => <fieldset className="goethe-question" key={question.id}><legend><span className="goethe-question-number">{index + 1}</span>{question.prompt}</legend>{question.type === 'fill_blank' ? <input className="form-control mt-2" aria-label={`Answer ${index + 1}`} value={answers[question.id] || ''} onChange={(event) => updateAnswer(question.id, event.target.value)} placeholder="Type your answer in German…" /> : question.type === 'matching' ? <select className="form-select mt-2" aria-label={`Match answer ${index + 1}`} value={answers[question.id] || ''} onChange={(event) => updateAnswer(question.id, event.target.value)}><option value="">Choose a match…</option>{(question.options || []).map((option) => <option key={option} value={option}>{option}</option>)}</select> : <div className="goethe-options">{(question.options || []).map((option) => <label className={`goethe-option ${answers[question.id] === option ? 'selected' : ''}`} key={option}><input type="radio" name={question.id} value={option} checked={answers[question.id] === option} onChange={() => updateAnswer(question.id, option)} /><span>{option}</span></label>)}</div>}</fieldset>)}
          </article>
        ))}
        <div className="d-flex justify-content-between gap-2 mt-4"><button type="button" className="btn btn-outline-secondary" onClick={() => { const index = moduleOrder.indexOf(activeModule); if (index > 0) setActiveModule(moduleOrder[index - 1]); }} disabled={activeModule === moduleOrder[0]}>Previous module</button><div className="d-flex gap-2"><button type="button" className="btn btn-outline-primary" onClick={() => { const index = moduleOrder.indexOf(activeModule); if (index < moduleOrder.length - 1) setActiveModule(moduleOrder[index + 1]); }} disabled={activeModule === moduleOrder[moduleOrder.length - 1]}>Next module</button><button type="button" className="btn btn-danger" onClick={() => submit(false)} disabled={submitting}>{submitting ? <><span className="spinner-border spinner-border-sm me-2" />Scoring…</> : 'Submit mock test'}</button></div></div>
      </section>
      <p className="text-muted small mt-3"><Link to="/goethe-exam">Exit exam prep</Link> · Leaving does not consume a free attempt; resume this test later. Objective keys remain hidden until you submit.</p>
    </div>
  );
}
