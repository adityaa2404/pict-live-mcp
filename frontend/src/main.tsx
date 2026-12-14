import { createRoot } from 'react-dom/client';
import '@fontsource-variable/funnel-display';
import '@fontsource-variable/geist';
import '@fontsource-variable/geist-mono';
import './styles.css';

const root = createRoot(document.getElementById('root')!);
const isConsent = window.location.pathname.replace(/\/$/, '') === '/oauth/consent';

if (isConsent) {
  document.title = 'PL MCP — OAuth 2.1 Authorization & Consent';
  void import('./OAuthConsent').then(({ default: OAuthConsent }) => {
    root.render(<OAuthConsent />);
  });
} else {
  void import('./Home').then(({ default: Home }) => {
    root.render(<Home />);
  });
}
