import React, { useEffect, useRef, useState } from 'react';
import ReactDOM, { hydrateRoot } from 'react-dom/client';
import { BrowserRouter, useLocation } from 'react-router-dom';
import 'bootstrap/dist/css/bootstrap.min.css';
import 'bootstrap-icons/font/bootstrap-icons.css';
import './index.css';
import { ThemeProvider } from './context/ThemeContext';
import { getCurrentUser } from './services/api';
import { getSeoPage, SeoLandingPage } from './pages/SeoLandingPages';

function RouteEntry() {
  const location = useLocation();
  const page = getSeoPage(location.pathname);
  const [App, setApp] = useState(null);
  const [initialUser, setInitialUser] = useState(null);
  const appLoad = useRef(null);
  const rootSessionCheck = useRef(false);

  useEffect(() => {
    const loadApplication = (user = null) => {
      if (user) setInitialUser(user);
      if (!appLoad.current) {
        appLoad.current = import('./App.jsx').then((module) => {
          setApp(() => module.default);
          return module.default;
        });
      }
    };

    if (page) {
      if (location.pathname === '/' && !rootSessionCheck.current && !App) {
        rootSessionCheck.current = true;
        if (!document.cookie.includes('deutsch_csrf=')) return;
        getCurrentUser().then((user) => {
          if (user) loadApplication(user);
        }).catch(() => {});
      }
      return;
    }

    loadApplication();
  }, [location.pathname, page, App]);

  if (page && !(location.pathname === '/' && App)) {
    return <SeoLandingPage page={page} />;
  }
  if (!App) {
    return <div className="min-vh-100 d-flex align-items-center justify-content-center" role="status">Loading your learning workspace…</div>;
  }
  return <App initialUser={initialUser} />;
}

const rootElement = document.getElementById('root');
const application = (
  <React.StrictMode>
    <ThemeProvider>
      <BrowserRouter>
        <RouteEntry />
      </BrowserRouter>
    </ThemeProvider>
  </React.StrictMode>
);

if (rootElement.dataset.prerendered === 'true' && getSeoPage(window.location.pathname)) {
  delete rootElement.dataset.prerendered;
  hydrateRoot(rootElement, application);
} else {
  ReactDOM.createRoot(rootElement).render(application);
}
