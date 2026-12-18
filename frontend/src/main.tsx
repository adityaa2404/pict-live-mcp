import { createRoot } from 'react-dom/client';
import '@fontsource-variable/funnel-display';
import '@fontsource-variable/geist';
import '@fontsource-variable/geist-mono';
import './styles.css';

const root = createRoot(document.getElementById('root')!);
const path = window.location.pathname.replace(/\/$/, '');

if (path === '/oauth/consent') {
  document.title = 'PL MCP — OAuth 2.1 Authorization & Consent';
  void import('./OAuthConsent').then(({ default: OAuthConsent }) => {
    root.render(<OAuthConsent />);
  });
} else if (path === '/how-to') {
  document.title = 'PL MCP — How to use';
  void import('./HowTo').then(({ default: HowTo }) => {
    root.render(<HowTo />);
  });
} else {
  void import('./Home').then(({ default: Home }) => {
    root.render(<Home />);
  });
}
