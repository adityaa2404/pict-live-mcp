import { useEffect, useRef, useState } from 'react';

const dismissalKey = 'pl-mcp-project-notice-dismissed';
const tickerText = 'Educational hobby project · Independent MCP wrapper for pict.live · We own none of the interview data · Credit to the owners and developers of pict.live and everyone who posted an interview experience';

export default function ProjectNotice() {
  const dialog = useRef<HTMLDialogElement>(null);
  const [paused, setPaused] = useState(false);

  useEffect(() => {
    let dismissed = false;
    try {
      dismissed = window.localStorage.getItem(dismissalKey) === 'true';
    } catch {
      // The notice still works when storage is unavailable.
    }
    if (!dismissed) dialog.current?.showModal();
  }, []);

  function rememberDismissal() {
    try {
      window.localStorage.setItem(dismissalKey, 'true');
    } catch {
      // Dismissal still closes the dialog when storage is unavailable.
    }
  }

  return (
    <>
      <aside aria-label="Project notice" className="flex h-8 items-center border-b border-primary/25 bg-primary text-on-primary font-label text-label-sm">
        <div className="min-w-0 flex-1 overflow-hidden">
          <span className="sr-only">{tickerText}</span>
          <div aria-hidden="true" className="project-ticker" style={{ animationPlayState: paused ? 'paused' : 'running' }}>
            <span>{tickerText}</span>
            <span>{tickerText}</span>
          </div>
          <div aria-hidden="true" className="hidden truncate px-md motion-reduce:block">
            Educational hobby project · Credit to pict.live and its contributors
          </div>
        </div>
        <button
          type="button"
          onClick={() => setPaused(!paused)}
          className="h-full shrink-0 border-l border-on-primary/25 px-sm hover:bg-on-primary/10 focus-visible:outline focus-visible:-outline-offset-2 motion-reduce:hidden"
          aria-label={paused ? 'Resume scrolling notice' : 'Pause scrolling notice'}
        >
          {paused ? 'Resume' : 'Pause'}
        </button>
        <button
          type="button"
          onClick={() => dialog.current?.showModal()}
          className="h-full shrink-0 border-l border-on-primary/25 px-md font-semibold hover:bg-on-primary/10 focus-visible:outline focus-visible:-outline-offset-2"
        >
          About
        </button>
      </aside>

      <dialog
        ref={dialog}
        onClose={rememberDismissal}
        aria-labelledby="project-notice-title"
        aria-describedby="project-notice-description"
        className="project-notice-dialog m-auto w-[calc(100%-2rem)] max-w-lg max-h-[calc(100dvh-2rem)] overflow-auto rounded-md border border-outline-variant bg-surface-container-lowest text-on-surface shadow-2xl"
      >
        <form method="dialog">
          <div className="border-b border-outline-variant bg-surface-container-low px-lg py-sm font-label text-label-sm uppercase text-primary">
            Project notice
          </div>
          <div className="flex flex-col gap-md p-lg sm:p-xl">
            <h2 id="project-notice-title" className="font-headline text-headline-md">An educational hobby project</h2>
            <div id="project-notice-description" className="space-y-sm font-body text-body-md text-on-surface-variant">
              <p>PL MCP is an independent MCP wrapper for pict.live, built for learning and interview preparation.</p>
              <p>Ask your AI chat for reported rounds, interview questions, or a source-linked prep plan. PL MCP brings the reports into the conversation so you can skip copying pages by hand.</p>
              <p>We own none of the interview data or original content. All credit goes to the owners and developers of pict.live and the contributors who posted their interview experiences. The content belongs to its original rights holders.</p>
            </div>
            <button type="submit" className="self-start rounded-full bg-primary px-lg py-sm font-body text-label-lg text-on-primary hover:bg-primary-container hover:text-on-primary-container focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary">
              Got it
            </button>
          </div>
        </form>
      </dialog>
    </>
  );
}
