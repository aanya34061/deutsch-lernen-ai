import React, { useEffect } from 'react';

export const SEO_SITE_URL = (import.meta.env.VITE_SITE_URL || 'https://deutsch-lernen-ai.vercel.app').replace(/\/+$/, '');

import { policies, policyVersion } from './policies'
import PolicyLinks from './PolicyLinks'
export const SEO_PAGES = [
  ...policies,
  {
    path: '/', slug: 'learn-german-online', label: 'Learn German online',
    title: 'Learn German Online | Free Study Guides | DeutschLernen AI',
    description: 'Learn German online with structured A1, A2, and B1 lessons, grammar, vocabulary, reading, listening, writing, and speaking practice.',
    h1: 'Learn German online, one useful step at a time',
    intro: 'Build practical German skills with a guided A1–B1 curriculum and focused practice. Start with everyday language, strengthen grammar and vocabulary, then work across reading, listening, writing, and speaking.',
    suitable: 'New learners, self-study learners, and people refreshing German from A1 through B1.',
    practice: ['Follow a structured A1, A2, or B1 learning path.', 'Practise grammar, vocabulary, and all four language skills.', 'Prepare with original Goethe-format mock-test practice.'],
    outcomes: 'Choose a level, practise a topic, and keep moving through concrete lessons and exercises. The public learning guides are free to read; creating an account lets you use the interactive learning workspace and save your progress.',
    topics: ['German A1 for beginners', 'A2 grammar and everyday communication', 'B1 connected speech and writing', 'Vocabulary and grammar practice', 'Goethe-format exam preparation'],
    faqs: [
      ['Can I learn German online for free?', 'You can read the learning guides here for free. Interactive lessons and saved progress are available in the learning workspace after you create an account.'],
      ['Which German level should I start with?', 'Start at A1 if you are new to German. If you already know basic introductions and everyday phrases, review the A1 topics and try A2 practice.'],
    ],
    related: ['learn-german-a1', 'learn-german-a2', 'learn-german-b1', 'german-grammar', 'goethe-exam-preparation'],
  },
  {
    path: '/learn-german-a1', slug: 'learn-german-a1', label: 'German A1',
    title: 'Learn German A1 Online for Beginners | DeutschLernen AI',
    description: 'Start German A1 online with beginner lessons for greetings, introductions, articles, present-tense verbs, word order, and everyday vocabulary.',
    h1: 'Learn German A1 online for beginners',
    intro: 'A1 is a practical starting point for German. Learn to introduce yourself, ask simple questions, understand familiar words, and handle short everyday exchanges.',
    suitable: 'Complete beginners and learners who want to rebuild the foundations before moving to A2.',
    practice: ['Greet people and introduce yourself with sein and heißen.', 'Use der, die, das, ein, and eine with familiar nouns.', 'Build simple present-tense sentences with the verb in position two.', 'Practise basic accusative forms and nicht or kein.'],
    outcomes: 'The A1 curriculum begins with first encounters, personal information, articles, and familiar everyday situations. Short explanations, examples, vocabulary, and exercises help you practise each pattern in context.',
    topics: ['Greetings and introductions', 'Articles and grammatical gender', 'Regular present-tense verbs', 'Basic sentence order', 'Accusative and negation'],
    faqs: [
      ['Can I learn German A1 online for free?', 'The A1 learning guide is free to read. You can create an account to use the interactive lessons and keep your learning progress.'],
      ['What should I know after A1 German?', 'A1 focuses on familiar words and simple exchanges: introductions, basic questions, everyday needs, and short sentences. It is a foundation, not a guarantee of exam readiness.'],
    ],
    related: ['learn-german-a2', 'german-grammar', 'german-vocabulary', 'german-reading-practice', 'goethe-exam-preparation'],
  },
  {
    path: '/learn-german-a2', slug: 'learn-german-a2', label: 'German A2',
    title: 'German A2 Course and Grammar Practice | DeutschLernen AI',
    description: 'Continue German at A2 with separable verbs, the conversational past, dative prepositions, two-way prepositions, and everyday practice.',
    h1: 'Build everyday German at A2',
    intro: 'At A2, connect familiar phrases into clearer everyday communication. Practise talking about routines, recent experiences, places, plans, and common needs.',
    suitable: 'Learners with A1 foundations who want to expand grammar and communicate in more everyday situations.',
    practice: ['Use separable verbs and place prefixes correctly.', 'Form the conversational past with haben or sein and a past participle.', 'Practise common dative and two-way prepositions.', 'Read, listen, and respond to practical everyday tasks.'],
    outcomes: 'A2 lessons build on familiar language and introduce grammar through practical examples. Exercises help you notice verb position, case, and tense while you work with short messages and conversations.',
    topics: ['Separable verbs', 'Perfekt with haben and sein', 'Dative prepositions', 'Two-way prepositions', 'Everyday plans and experiences'],
    faqs: [
      ['What should I know before starting A2?', 'You should be comfortable with basic introductions, common present-tense verbs, and simple sentence order. Reviewing A1 articles and questions can help.'],
      ['Does the A2 practice include grammar exercises?', 'The A2 curriculum includes practice with separable verbs, the conversational past, dative prepositions, and two-way prepositions.'],
    ],
    related: ['learn-german-a1', 'learn-german-b1', 'german-grammar', 'german-listening-practice', 'german-writing-practice'],
  },
  {
    path: '/learn-german-b1', slug: 'learn-german-b1', label: 'German B1',
    title: 'German B1 Practice Questions and Lessons | DeutschLernen AI',
    description: 'Practise German B1 with subordinate clauses, word order, passive voice foundations, longer reading, listening, writing, and speaking tasks.',
    h1: 'Practise German B1 with connected language',
    intro: 'B1 practice helps you explain opinions, give reasons, describe experiences, and understand longer everyday communication. Work on accuracy while building more connected speech and writing.',
    suitable: 'Learners who can manage familiar everyday German and are ready to connect ideas and explain reasons.',
    practice: ['Use weil, dass, obwohl, and wenn clauses with the verb at the end.', 'Explore passive voice foundations with werden and a past participle.', 'Practise reading and listening for main ideas and useful details.', 'Organise short written responses and spoken opinions.'],
    outcomes: 'The B1 learning path combines grammar with practical communication. Original exercises support review, but completing practice here does not award an official CEFR certificate or predict an exam result.',
    topics: ['Subordinate clauses and word order', 'Giving reasons and conditions', 'Passive voice foundations', 'Reading and listening comprehension', 'Structured writing and speaking'],
    faqs: [
      ['Is this an official German B1 course or certificate?', 'No. This is independent self-study material. It does not provide an official qualification or CEFR certification.'],
      ['Can I practise German B1 questions online?', 'Yes. The learning workspace includes original exercises and skill practice for B1 topics such as subordinate clauses and connected communication.'],
    ],
    related: ['learn-german-a2', 'german-grammar', 'german-reading-practice', 'german-speaking-practice', 'goethe-exam-preparation'],
  },
  {
    path: '/german-grammar', slug: 'german-grammar', label: 'German grammar',
    title: 'German Grammar Practice for A1, A2, and B1 | DeutschLernen AI',
    description: 'Practise German grammar with clear A1–B1 explanations and exercises for articles, cases, verb position, tense, prepositions, and clauses.',
    h1: 'Practise German grammar in context',
    intro: 'German grammar becomes easier to use when you connect a rule to a sentence you might actually say. Review one pattern at a time, compare examples, and practise choosing the form that fits.',
    suitable: 'A1–B1 learners who want clear explanations and focused practice with common German patterns.',
    practice: ['Choose der, die, or das and use ein or eine.', 'Practise verb position in statements and subordinate clauses.', 'Review accusative, dative, and common prepositions.', 'Work with present tense, Perfekt, negation, and separable verbs.'],
    outcomes: 'Topics are introduced in the context of the A1–B1 curriculum, from basic word order and articles to dative prepositions and subordinate clauses. Use the level guides to find the right next step.',
    topics: ['Articles and gender', 'Cases and prepositions', 'Verb position', 'Tense and separable verbs', 'Subordinate clauses'],
    faqs: [
      ['How can I practise German grammar as a beginner?', 'Start with articles, present-tense verbs, and simple word order. Practise each rule in short example sentences and revisit mistakes in context.'],
      ['Which grammar topics are covered?', 'The A1–B1 learning path includes articles, cases, negation, separable verbs, Perfekt, prepositions, subordinate clauses, and passive voice foundations.'],
    ],
    related: ['learn-german-a1', 'learn-german-a2', 'learn-german-b1', 'german-vocabulary', 'german-writing-practice'],
  },
  {
    path: '/german-vocabulary', slug: 'german-vocabulary', label: 'German vocabulary',
    title: 'German A1 Vocabulary with English Meanings | DeutschLernen AI',
    description: 'Build useful German vocabulary by level and topic. Learn noun articles, English meanings, plurals, example sentences, and review strategies.',
    h1: 'Build German vocabulary that you can use',
    intro: 'Remembering a German word is easier when you learn it with its article, meaning, and an example. Organise useful words by level and topic, then revisit them as you study.',
    suitable: 'A1–B1 learners who want to grow everyday vocabulary and remember noun gender and usage.',
    practice: ['Learn nouns together with der, die, or das.', 'Connect a new word to an English meaning and example.', 'Group words around familiar situations and topics.', 'Review words alongside grammar and lesson practice.'],
    outcomes: 'Vocabulary study in this app is designed to connect words with articles, plurals, examples, translations, and topics. Some learner vocabulary features require an account to save a personal deck.',
    topics: ['A1 everyday words', 'Articles and plural forms', 'People, home, food, and routines', 'Verbs and useful phrases', 'Topic-based review'],
    faqs: [
      ['How should I learn German nouns?', 'Learn each noun with its article and plural, then use it in a short example. This helps you remember more than the translation alone.'],
      ['Can I find German A1 vocabulary with English meanings?', 'The vocabulary workspace is organised for level and topic study and includes English meanings where available. Entries still marked for review are identified as such.'],
    ],
    related: ['learn-german-a1', 'learn-german-a2', 'german-grammar', 'german-reading-practice', 'learn-german-online'],
  },
  {
    path: '/german-reading-practice', slug: 'german-reading-practice', label: 'Reading practice',
    title: 'German Reading Practice for Beginners | DeutschLernen AI',
    description: 'Improve beginner German reading with levelled practice, short texts, useful vocabulary, and comprehension questions for A1–B1 learners.',
    h1: 'Read German with a clear purpose',
    intro: 'Reading practice is more manageable when you know what to look for. Start with familiar language, identify the main idea, and use context to understand new words before checking details.',
    suitable: 'A1–B1 learners who want to understand everyday texts, short messages, and more connected passages.',
    practice: ['Read for the main idea before translating every word.', 'Notice familiar grammar and vocabulary in complete sentences.', 'Look for names, times, places, and other useful details.', 'Use comprehension questions to check what you understood.'],
    outcomes: 'The reading practice area includes levelled activities and original questions. Pair reading with the A1, A2, or B1 lesson path and keep a short list of useful new words.',
    topics: ['Beginner reading strategies', 'Everyday messages and notices', 'Vocabulary in context', 'Main idea and supporting details', 'Reading by CEFR level'],
    faqs: [
      ['How do I start German reading practice as a beginner?', 'Choose a short A1 text, read once for its general topic, then read again to find details. Avoid stopping for every unfamiliar word.'],
      ['Should I translate every German word?', 'Usually not. Try to understand the sentence from context first, then look up only words that matter to the main idea or task.'],
    ],
    related: ['learn-german-a1', 'learn-german-a2', 'german-vocabulary', 'german-listening-practice', 'goethe-exam-preparation'],
  },
  {
    path: '/german-listening-practice', slug: 'german-listening-practice', label: 'Listening practice',
    title: 'German Listening Exercises with Answers | DeutschLernen AI',
    description: 'Practise German listening at A1–B1 with levelled audio activities, comprehension tasks, transcripts, and strategies for catching key details.',
    h1: 'Train your ear with German listening practice',
    intro: 'German listening takes practice because spoken language moves quickly and sounds change in connected speech. Listen first for the situation, then listen again for details that answer a question.',
    suitable: 'Beginners and intermediate learners who want a repeatable way to understand spoken German.',
    practice: ['Predict the topic before you listen.', 'Listen once for who, where, and what is happening.', 'Listen again for numbers, times, names, and reasons.', 'Use transcripts after listening to check what you heard.'],
    outcomes: 'The listening area offers levelled practice and a resource library. Some external resources link to their publisher for audio or transcripts; availability and answer formats depend on each source.',
    topics: ['A1 everyday conversations', 'Listening for key information', 'Repeated listening strategies', 'Audio and transcript resources', 'Goethe-format listening preparation'],
    faqs: [
      ['How can I improve German listening as a beginner?', 'Use short audio, listen more than once, and set a small goal for each listen. First identify the situation, then focus on a few specific details.'],
      ['Do German listening exercises include answers?', 'Practice activities include comprehension checks where available. External listening resources may provide their own tasks, transcripts, or answer materials.'],
    ],
    related: ['learn-german-a1', 'learn-german-a2', 'german-reading-practice', 'german-speaking-practice', 'goethe-exam-preparation'],
  },
  {
    path: '/german-writing-practice', slug: 'german-writing-practice', label: 'Writing practice',
    title: 'German Writing Practice for A1–B1 Learners | DeutschLernen AI',
    description: 'Practise German writing from A1 to B1 with useful prompts for messages, descriptions, requests, opinions, and connected sentences.',
    h1: 'Practise writing useful German',
    intro: 'Good writing practice starts with a clear purpose. Decide who you are writing to, organise the information the reader needs, and check a few grammar points instead of trying to fix everything at once.',
    suitable: 'A1–B1 learners who want to write clearer messages and build confidence expressing ideas in German.',
    practice: ['Write short introductions, messages, and everyday requests.', 'Organise details in a useful order.', 'Connect ideas with simple reasons and clauses.', 'Review word order, articles, endings, and verb forms.'],
    outcomes: 'Writing practice progresses from short everyday texts to longer descriptions and opinions. Tasks are learning activities; any automated feedback is support for study, not an official exam score.',
    topics: ['A1 forms and short messages', 'A2 emails and everyday plans', 'B1 opinions and reasons', 'Sentence order and connectors', 'Editing for clarity'],
    faqs: [
      ['What should I write in German at A1?', 'Begin with short introductions, forms, simple messages, and familiar details such as where you live or what you need.'],
      ['How do I make my German writing clearer?', 'Plan the message before writing. Keep each sentence focused, use connectors you know, and check verb position and noun articles.'],
    ],
    related: ['learn-german-a1', 'learn-german-a2', 'learn-german-b1', 'german-grammar', 'goethe-exam-preparation'],
  },
  {
    path: '/german-speaking-practice', slug: 'german-speaking-practice', label: 'Speaking practice',
    title: 'German Speaking Practice for Beginners | DeutschLernen AI',
    description: 'Build German speaking confidence with beginner prompts, introductions, everyday role plays, pronunciation practice, and B1 opinions.',
    h1: 'Build confidence speaking German',
    intro: 'Speaking becomes easier when you practise useful language in small steps. Prepare a few phrases, say a short answer aloud, and add detail as your vocabulary grows.',
    suitable: 'A1–B1 learners who want to speak in familiar situations and prepare ideas for longer conversations.',
    practice: ['Introduce yourself and answer familiar questions.', 'Practise everyday role plays and polite requests.', 'Describe experiences and explain simple opinions.', 'Use browser speech tools to hear German pronunciation where supported.'],
    outcomes: 'Speaking activities focus on practical communication and structured prompts. Browser speech features depend on the device and browser; they do not replace feedback from a qualified examiner.',
    topics: ['A1 introductions', 'Everyday questions and answers', 'Role-play situations', 'B1 opinions and reasons', 'Pronunciation and fluency routines'],
    faqs: [
      ['How can I practise German speaking alone?', 'Use a short prompt, prepare a few key words, then answer aloud in complete sentences. Repeat the same prompt and add one extra detail.'],
      ['Can my browser read German aloud?', 'The app can use your browser’s speech synthesis when the device supports a German voice. Availability and voice quality vary by browser and operating system.'],
    ],
    related: ['learn-german-a1', 'learn-german-a2', 'learn-german-b1', 'german-listening-practice', 'goethe-exam-preparation'],
  },
  {
    path: '/goethe-exam-preparation', slug: 'goethe-exam-preparation', label: 'Goethe exam preparation',
    title: 'Goethe German Exam Preparation and Mock Tests | DeutschLernen AI',
    description: 'Prepare for Goethe-format German exams with original A1, A2, and B1 mock-test practice across reading, listening, writing, and speaking.',
    h1: 'Prepare with Goethe-format German exam practice',
    intro: 'Exam preparation works best when you understand the task types and practise all four skills. Use timed practice to find areas to review, then return to lessons for focused study.',
    suitable: 'Learners preparing for German exams at A1, A2, or B1 who want additional structured practice.',
    practice: ['Review reading and listening comprehension tasks.', 'Practise writing and speaking prompts by level.', 'Use original mock tests to identify topics for further study.', 'Compare your preparation with official guidance from the Goethe-Institut.'],
    outcomes: 'The app offers original Goethe-format practice tests; it is independent and is not affiliated with Goethe-Institut. Practice scores and feedback are for self-study and do not represent an official examination result.',
    topics: ['Goethe A1 mock test practice', 'Goethe A2 preparation', 'Goethe B1 exam practice', 'Reading, listening, writing, and speaking', 'Study plans based on practice results'],
    faqs: [
      ['Are these official Goethe exam mock tests?', 'No. The app provides original Goethe-format practice and is not affiliated with or endorsed by Goethe-Institut. For official exam information and sample materials, visit Goethe-Institut.'],
      ['Can I practise all four exam skills?', 'The preparation area covers reading, listening, writing, and speaking practice at A1, A2, and B1. Specific tasks and feedback vary by activity.'],
    ],
    related: ['learn-german-a1', 'learn-german-a2', 'learn-german-b1', 'german-reading-practice', 'german-listening-practice'],
  },
];

export function getSeoPage(pathname) {
  const normalizedPath = pathname.length > 1 ? pathname.replace(/\/+$/, '') : pathname;
  return SEO_PAGES.find((page) => page.path === normalizedPath) || null;
}

export function buildSeoJsonLd(page) {
  const canonical = `${SEO_SITE_URL}${page.path}`;
  const items = [{ '@type': 'ListItem', position: 1, name: 'Home', item: SEO_SITE_URL }];
  if (page.path !== '/') items.push({ '@type': 'ListItem', position: 2, name: page.label, item: canonical });
  const graph = [
    { '@type': 'WebSite', '@id': `${SEO_SITE_URL}/#website`, url: SEO_SITE_URL, name: 'DeutschLernen AI', inLanguage: 'en' },
    { '@type': 'WebPage', '@id': `${canonical}#webpage`, url: canonical, name: page.title, description: page.description, isPartOf: { '@id': `${SEO_SITE_URL}/#website` }, inLanguage: 'en' },
    { '@type': 'BreadcrumbList', itemListElement: items },
  ];
  if (page.path === '/') graph.pop();
  return { '@context': 'https://schema.org', '@graph': graph };
}

function updateMeta(name, content, attribute = 'name') {
  let element = document.head.querySelector(`meta[${attribute}="${name}"]`);
  if (!element) {
    element = document.createElement('meta');
    element.setAttribute(attribute, name);
    document.head.appendChild(element);
  }
  element.setAttribute('content', content);
}

export function SeoLandingPage({ page }) {
  useEffect(() => {
    document.title = page.title;
    document.documentElement.lang = 'en';
    updateMeta('description', page.description);
    updateMeta('robots', import.meta.env.VITE_PREVIEW ? 'noindex,nofollow' : 'index,follow,max-image-preview:large');
    const canonicalHref = `${SEO_SITE_URL}${page.path}`;
    let canonical = document.head.querySelector('link[rel="canonical"]');
    if (!canonical) {
      canonical = document.createElement('link');
      canonical.rel = 'canonical';
      document.head.appendChild(canonical);
    }
    canonical.href = canonicalHref;
    updateMeta('og:type', 'website', 'property');
    updateMeta('og:site_name', 'DeutschLernen AI', 'property');
    updateMeta('og:title', page.title, 'property');
    updateMeta('og:description', page.description, 'property');
    updateMeta('og:url', canonicalHref, 'property');
    updateMeta('twitter:card', 'summary', 'name');
    updateMeta('twitter:title', page.title, 'name');
    updateMeta('twitter:description', page.description, 'name');
  }, [page]);

  const jsonLd = buildSeoJsonLd(page);
  return (
    <div className="seo-site-shell">
      <header className="seo-site-header">
        <a className="seo-brand" href="/" aria-label="DL DeutschLernen AI home"><span className="app-header-mark">DL</span><strong>DeutschLernen AI</strong></a>
        <nav aria-label="Main navigation" className="seo-main-nav">
          <a href="/learn-german-a1">A1</a><a href="/learn-german-a2">A2</a><a href="/learn-german-b1">B1</a>
          <a href="/german-grammar">Grammar</a><a href="/goethe-exam-preparation">Goethe practice</a>
          <a className="btn btn-primary btn-sm" href="/register">Start learning</a>
        </nav>
      </header>
      <main className="seo-page container py-4 py-lg-5" id="main-content">
        <nav aria-label="Breadcrumb" className="mb-4">
          <ol className="breadcrumb small mb-0">
            <li className="breadcrumb-item"><a href="/">Home</a></li>
            {page.path !== '/' && <li className="breadcrumb-item active" aria-current="page">{page.label}</li>}
          </ol>
        </nav>
        {page.sections ? <article style={{maxWidth:'68ch',margin:'auto',overflowWrap:'anywhere'}}>
          <h1>{page.label}</h1>
          <p>Review draft · Version {policyVersion} · Proposed effective date 16 December 2026, subject to approval. This draft is not in force.</p>
          {page.sections.map(([title,text])=><section className="my-4" key={title}><h2 className="h4">{title}</h2><p>{text}</p></section>)}
          <a href="/contact">Contact Us and Grievance Redressal</a>
        </article> : <><section className="seo-hero mb-5">
          <p className="seo-eyebrow">GERMAN LEARNING · A1–B1</p>
          <h1>{page.h1}</h1>
          <p className="seo-intro">{page.intro}</p>
          <a className="btn btn-primary btn-lg mt-2" href="/register">Start learning <span aria-hidden="true">→</span></a>
        </section>
        <div className="row g-4">
          <div className="col-lg-8">
            <section className="seo-content-section mb-4">
              <h2>Who this is for</h2><p>{page.suitable}</p>
            </section>
            <section className="seo-content-section mb-4">
              <h2>What you will practise</h2>
              <ul>{page.practice.map((item) => <li key={item}>{item}</li>)}</ul>
            </section>
            <section className="seo-content-section mb-4">
              <h2>How to use this learning path</h2><p>{page.outcomes}</p>
              <h3>Topics to explore</h3>
              <ul className="seo-topic-list">{page.topics.map((item) => <li key={item}>{item}</li>)}</ul>
            </section>
            <section className="seo-content-section mb-4">
              <h2>Common questions</h2>
              {page.faqs.map(([question, answer]) => <article className="seo-faq" key={question}><h3>{question}</h3><p>{answer}</p></article>)}
            </section>
          </div>
          <aside className="col-lg-4">
            <section className="seo-related-card">
              <h2 className="h5">Continue learning</h2>
              <ul className="list-unstyled mb-0">{page.related.map((slug) => {
                const related = SEO_PAGES.find((item) => item.slug === slug);
                return related && <li key={slug}><a href={related.path}>{related.label} <span aria-hidden="true">→</span></a></li>;
              })}</ul>
            </section>
            <section className="seo-related-card mt-3">
              <h2 className="h5">Ready to practise?</h2>
              <p>Create an account to use interactive lessons and save your progress.</p>
              <a href="/register" className="btn btn-outline-primary">Create a free account</a>
            </section>
          </aside>
        </div>
      </>}</main>
      <footer className="seo-site-footer"><span><strong>DeutschLernen AI</strong> · Independent German self-study resource</span><span>Practice activities do not provide official CEFR certification.</span><PolicyLinks /></footer>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd).replace(/</g, '\\u003c') }} />
    </div>
  );
}
