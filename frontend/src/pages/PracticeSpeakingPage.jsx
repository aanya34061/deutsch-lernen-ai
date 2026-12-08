import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import { getSpeakingScenarios, startSpeakingSession, sendSpeakingMessage, transcribeSpeakingAudio } from '../services/api';
import { hasSpeechSynthesis, speakGerman } from '../utils/speech';
import AlertMessage from '../components/AlertMessage';
import LoadingState from '../components/LoadingState';
import { easeArchitectural } from '../components/ui/MotionPrimitives';

const errorText = (err) => err.response?.data?.detail || err.message || 'Request failed.';

export default function PracticeSpeakingPage({ currentLevel }) {
  const [scenarios, setScenarios] = useState([]);
  const [scenarioId, setScenarioId] = useState('');
  const [sessionId, setSessionId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [text, setText] = useState('');
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState(null);
  const [recording, setRecording] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [useWhisper, setUseWhisper] = useState(false);
  const mediaRecorderRef = useRef(null);
  const speechRecognitionRef = useRef(null);
  const recordingTimerRef = useRef(null);

  useEffect(() => () => {
    if (recordingTimerRef.current) window.clearTimeout(recordingTimerRef.current);
    if (mediaRecorderRef.current?.state === 'recording') mediaRecorderRef.current.stop();
  }, []);

  const loadScenarios = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await getSpeakingScenarios({ level: currentLevel || 'A1' });
      setScenarios(data || []);
      setScenarioId((previous) => data?.some((item) => item.id === previous) ? previous : (data?.[0]?.id || ''));
    } catch (err) {
      setError(errorText(err));
    } finally {
      setLoading(false);
    }
  }, [currentLevel]);

  useEffect(() => { loadScenarios(); }, [loadScenarios]);

  const beginSession = async () => {
    if (!scenarioId || working) return;
    setWorking(true); setError(null); setMessages([]);
    try {
      const greeting = await startSpeakingSession({ scenario_id: scenarioId, cefr_level: currentLevel || 'A1' });
      setSessionId(greeting.session_id);
      setMessages([{ role: 'assistant', text_de: greeting.text_de, translation_en: greeting.translation_en }]);
    } catch (err) { setError(errorText(err)); setSessionId(null); }
    finally { setWorking(false); }
  };

  const sendMessage = async (message = text) => {
    const clean = message.trim();
    if (!clean || !sessionId || working) return;
    setWorking(true); setError(null);
    try {
      const reply = await sendSpeakingMessage(sessionId, clean);
      setMessages((previous) => [...previous, { role: 'user', text_de: clean }, { role: 'assistant', text_de: reply.text_de, translation_en: reply.translation_en, corrections: reply.corrections }]);
      setText('');
    } catch (err) { setError(errorText(err)); }
    finally { setWorking(false); }
  };

  const startCloudflareRecording = async () => {
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      setError('This browser cannot record audio for transcription. Please type your German response.');
      return;
    }
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      const chunks = [];
      mediaRecorderRef.current = recorder;
      recorder.ondataavailable = (event) => { if (event.data?.size) chunks.push(event.data); };
      recorder.onerror = () => {
        stream.getTracks().forEach((track) => track.stop());
        mediaRecorderRef.current = null;
        setRecording(false);
        setError('Microphone recording failed. Please type your response.');
      };
      recorder.onstop = async () => {
        stream.getTracks().forEach((track) => track.stop());
        mediaRecorderRef.current = null;
        setRecording(false);
        if (!chunks.length) { setError('No audio was recorded. Please type your response.'); return; }
        setTranscribing(true);
        try {
          const result = await transcribeSpeakingAudio(new Blob(chunks, { type: recorder.mimeType || 'audio/webm' }));
          setText(result.transcript || '');
          if (!result.transcript) setError('No German speech was detected. Please type your response.');
        } catch (err) {
          setError(errorText(err) || 'Cloudflare transcription is temporarily unavailable. Please type your response.');
        } finally { setTranscribing(false); }
      };
      recorder.start();
      setRecording(true);
      setError(null);
      // Short clips reduce payload size and bound Free-plan inference usage.
      recordingTimerRef.current = window.setTimeout(() => {
        if (recorder.state === 'recording') recorder.stop();
      }, 20000);
    } catch {
      stream?.getTracks().forEach((track) => track.stop());
      setRecording(false);
      setError('Microphone access was denied or unavailable. Please type your response.');
    }
  };

  const startRecording = () => {
    if (mediaRecorderRef.current?.state === 'recording') {
      if (recordingTimerRef.current) window.clearTimeout(recordingTimerRef.current);
      mediaRecorderRef.current.stop();
      return;
    }
    if (speechRecognitionRef.current) {
      speechRecognitionRef.current.stop();
      return;
    }
    const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Recognition || useWhisper) { startCloudflareRecording(); return; }
    const recognition = new Recognition();
    speechRecognitionRef.current = recognition;
    recognition.lang = 'de-DE'; recognition.interimResults = false; recognition.maxAlternatives = 1;
    recognition.onresult = (event) => { const transcript = event.results?.[0]?.[0]?.transcript; if (transcript) { setText(transcript); } };
    recognition.onerror = () => {
      setError('Browser speech recognition failed. Try Cloudflare Whisper or type your response.');
      setUseWhisper(true);
    };
    recognition.onend = () => { speechRecognitionRef.current = null; setRecording(false); };
    try { recognition.start(); setRecording(true); setError(null); }
    catch { speechRecognitionRef.current = null; setRecording(false); setError('Browser speech recognition could not start. Try Cloudflare Whisper or type your response.'); setUseWhisper(true); }
  };

  if (loading) return <LoadingState message="Loading speaking scenarios..." />;

  return (
    <div className="container-fluid p-0">
      <div className="learning-page-heading d-flex justify-content-between align-items-center mb-4 flex-wrap gap-3">
        <div>
          <h3 className="fw-bold mb-1">
            <i className="bi bi-mic-fill text-primary me-2" />
            Sprechen — German Speaking Practice
          </h3>
          <p className="text-muted mb-0">
            Choose a role-play prompt. AI replies require the configured Cloudflare service; German speech playback uses your browser.
          </p>
        </div>
        <Link to="/" className="btn btn-outline-secondary btn-sm">
          <i className="bi bi-arrow-left me-1" /> Dashboard
        </Link>
      </div>

      {error && <AlertMessage type="danger" message={error} onClose={() => setError(null)} className="mb-3" />}

      <div className="card stat-card mb-3">
        <div className="card-body d-flex flex-column flex-md-row gap-2 align-items-md-end">
          <div className="flex-grow-1">
            <label className="form-label fw-semibold small" htmlFor="speaking-scenario">Scenario</label>
            <select
              id="speaking-scenario"
              className="form-select"
              value={scenarioId}
              onChange={(event) => {
                setScenarioId(event.target.value);
                setSessionId(null);
                setMessages([]);
              }}
              disabled={!scenarios.length}
            >
              <option value="">{scenarios.length ? 'Choose a scenario' : 'No scenarios available'}</option>
              {scenarios.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.title} · {item.cefr_level}{item.is_seeded ? ' · Starter' : ''}
                </option>
              ))}
            </select>
          </div>
          <button className="btn btn-primary" onClick={beginSession} disabled={!scenarioId || working}>
            {working && !sessionId ? 'Starting…' : 'Start session'}
          </button>
        </div>
      </div>

      {!scenarios.length ? (
        <div className="alert alert-light border">No speaking scenarios are available for this level.</div>
      ) : null}

      <div className="card stat-card">
        <div className="card-body tutor-chat-stream" style={{ minHeight: 320 }}>
          {!messages.length ? (
            <div className="text-center py-5 text-muted">
              <i className="bi bi-chat-square-quote display-5 d-block mb-2 opacity-50" />
              <p className="mb-0">Start a session to see the scenario prompt.</p>
            </div>
          ) : (
            <div className="d-flex flex-column gap-3 mb-2">
              {messages.map((item, index) => (
                <motion.div
                  key={index}
                  initial={{ opacity: 0, y: 10, scale: 0.985 }}
                  animate={{ opacity: 1, y: 0, scale: 1 }}
                  transition={{ duration: 0.24, ease: easeArchitectural }}
                  className={`p-3 rounded-3 shadow-sm ${
                    item.role === 'user'
                      ? 'align-self-end bg-primary text-white'
                      : 'align-self-start tutor-bubble-assistant'
                  }`}
                  style={{ maxWidth: '85%' }}
                >
                  <div>{item.text_de}</div>
                  {item.role === 'assistant' && hasSpeechSynthesis() && (
                    <>
                      <button
                        className="btn btn-sm btn-link p-0 mt-2 text-decoration-none"
                        onClick={() => speakGerman(item.text_de)}
                        aria-label="Play German pronunciation"
                      >
                        <i className="bi bi-volume-up me-1" /> Listen
                      </button>
                      <small className="d-block text-muted">German speech synthesis from your browser</small>
                    </>
                  )}
                  {item.translation_en && <small className="d-block mt-2 opacity-75">{item.translation_en}</small>}
                  {item.corrections?.note && <small className="d-block mt-2">{item.corrections.note}</small>}
                </motion.div>
              ))}
            </div>
          )}
        </div>
        <div className="card-footer p-3">
          <div className="input-group">
            <input
              className="form-control"
              value={text}
              onChange={(event) => setText(event.target.value)}
              onKeyDown={(event) => { if (event.key === 'Enter') sendMessage(); }}
              placeholder={sessionId ? 'Type your German response' : 'Start a session first'}
              disabled={!sessionId || working || recording || transcribing}
            />
            <button
              className={`btn d-inline-flex align-items-center gap-2 ${recording ? 'btn-danger' : 'btn-outline-secondary'}`}
              onClick={startRecording}
              disabled={!sessionId || working || transcribing}
              title="Use browser recognition or Cloudflare Whisper fallback"
            >
              {recording && <span className="speaking-pulse-dot" aria-hidden="true" />}
              <i className={`bi ${recording ? 'bi-stop-fill' : 'bi-mic-fill'}`} />
              <span>{recording ? 'Stop recording' : transcribing ? 'Transcribing…' : useWhisper ? 'Use Cloudflare Whisper' : 'Speak'}</span>
            </button>
            <button
              className="btn btn-primary"
              onClick={() => sendMessage()}
              disabled={!sessionId || !text.trim() || working || transcribing}
            >
              {working ? 'Sending…' : 'Send'}
            </button>
          </div>
          <small className="text-muted d-block mt-2">
            Uses browser German speech recognition where supported. If unavailable, a recording of up to 20 seconds is sent to the backend for Cloudflare transcription. You can always type instead. Audio is not saved by this app.
          </small>
        </div>
      </div>
    </div>
  );
}
