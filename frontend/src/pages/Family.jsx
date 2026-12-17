import React, {useEffect, useState} from 'react'
import api from '../services/api'
import {policyVersion} from './policies'

function Study() {
  const [level, setLevel] = useState('A1')
  const [lessons,setLessons] = useState([])
  const [lesson,setLesson] = useState(null)
  const [done,setDone] = useState([])
  const [error,setError] = useState('')
  useEffect(()=>{
    let active=true
    api.get('/lessons',{params:{level}}).then(r=>{if(active)setLessons(r.data)})
      .catch(()=>setError('Sign in again or ask your guardian for help.'))
    return ()=>{active=false}
  },[level])
  async function read(id){
    try { setLesson((await api.get('/lessons/'+encodeURIComponent(id))).data) }
    catch { setError('This lesson is unavailable. Ask your guardian for help.') }
  }
  return <>
    <h1>My German lessons</h1>
    <p>Pick a level. Your check marks last only while this page stays open. Keep your name, school and address private.</p>
    <p>Study with a trusted adult. Family study uses lesson explanations instead of open AI chat, uploads or recording.</p>
    <label>Level <select value={level} onChange={e=>{setLesson(null);setLessons([]);setLevel(e.target.value)}}>
      {['A1','A2','B1'].map(l=><option key={l}>{l}</option>)}
    </select></label>
    <p role="alert">{error}</p>
    {lesson ? <article><h2>{lesson.title}</h2><p>{lesson.introduction_en}</p><p style={{whiteSpace:'pre-wrap'}}>{lesson.explanation_en}</p>
      {lesson.grammar_rules?.map((r,i)=><p key={i}><strong>{r.name}</strong> {r.explanation}</p>)}
      <button className="btn btn-primary" onClick={()=>{setDone([...done,lesson.id]);setLesson(null)}}>Mark as read</button>
      <button className="btn btn-link" onClick={()=>setLesson(null)}>Back to lessons</button>
    </article> : <ul>{lessons.map(l=><li key={l.id}><button className="btn btn-link text-start" onClick={()=>read(l.id)}>{l.title} {done.includes(l.id)&&'✓'}</button></li>)}</ul>}
  </>
}

export default function Family({band,logout}) {
  const [family,setFamily]=useState(null)
  const [consent,setConsent]=useState(false)
  const [login,setLogin]=useState(null)
  const [error,setError]=useState('')
  const [busy,setBusy]=useState(false)
  async function refresh(){
    try { setFamily((await api.get('/auth/family')).data) }
    catch { setError('Unable to load family settings.') }
  }
  useEffect(()=>{if(band==='adult')refresh()},[band])
  async function submit(path){
    if(busy)return
    setBusy(true);setError('');setLogin(null)
    try {
      const {data}=await api.post('/auth/'+path,{consent,age_band:'adult',policy_version:policyVersion})
      if(path==='eligibility'){window.location.assign('/');return}
      if(data.password)setLogin(data)
      setConsent(false);await refresh()
    } catch { setError('Request unsuccessful. Please check verification or sign in again.') }
    finally { setBusy(false) }
  }
  return <main className="container py-5" style={{maxWidth:'48rem',overflowWrap:'anywhere'}}>
    <nav className="d-flex flex-wrap gap-3 mb-4"><a href="/learn-german-a1">Free guides</a><a href="/privacy">Privacy</a><a href="/terms">Terms</a><button className="btn btn-outline-primary" onClick={logout}>Sign out</button></nav>
    {band==='child'? <Study/> : band==='unknown'? <>
      <h1>Choose your learning path</h1>
      <p>Under 18? Use the free guides or sign in with an existing family login. New family registrations are closed. For an existing subscription, request help through <a href="/contact">Contact Us</a>. Your purchase record is unchanged.</p>
      <button disabled={busy} className="btn btn-primary" onClick={()=>submit('eligibility')}>I am 18 or older and accept the Terms and privacy notice</button>
    </> : <>
      <a href="/">Back to workspace</a><h1>Family study</h1>
      <p>Parents and legal guardians must complete a separate identity, adulthood and relationship review for each child. Do not send identity documents or child details here.</p>
      {family && <>
        {family.registration_enabled && <p>Your adult review reference is <code>{family.reference}</code>.</p>}
        {!family.registration_enabled ? <p>New family registrations are closed. Existing profiles can still be managed here.</p> : !family.approved ? <p>Verification pending. The review channel is awaiting approval. <a href="/contact">Contact and grievance information</a></p> : <>
          <label><input type="checkbox" checked={consent} onChange={e=>setConsent(e.target.checked)}/> I am this learner’s parent or legal guardian. I agree to the Terms and consent to a generated login, family link and session processing for read-only lessons as described in the Privacy Policy. I can withdraw here.</label>
          <button disabled={!consent||busy} className="btn btn-primary" onClick={()=>submit('family')}>Create family login</button>
        </>}
        {login && <p role="status">Save privately now. Username {login.username} · Password {login.password}</p>}
        {family.profiles.map(p=><section key={p.username}><h2 className="h5">{p.username}</h2>
          {p.withdrawn?'Consent withdrawn':<button disabled={busy} className="btn btn-outline-primary" onClick={()=>submit('family/'+p.username+'/withdraw')}>Withdraw consent and stop access</button>}
          <button disabled={busy} className="btn btn-outline-danger" onClick={()=>window.confirm('Permanently delete this family login?')&&submit('family/'+p.username+'/delete')}>Delete profile</button>
        </section>)}
      </>}
    </>}
    <p role="alert">{error}</p>
  </main>
}
