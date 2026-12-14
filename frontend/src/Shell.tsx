export function Brand({ href, badge }: { href: string; badge: string }) {
  return (
    <a href={href} className="flex shrink-0 items-center gap-sm">
      <svg width="24" height="24" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <rect x="2" y="2" width="20" height="20" rx="5" stroke="#CCFF00" strokeWidth="1.8"></rect>
        <path d="M8 15V9L12 13L16 9V15" stroke="#F4F4F5" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"></path>
      </svg>
      <span className="font-title text-title-lg text-on-surface">PL MCP</span>
      <span className="hidden sm:inline-flex items-center gap-xs bg-surface-container-low border border-outline-variant rounded-full px-sm py-xs font-label text-label-sm text-tertiary">
        <span className="w-1.5 h-1.5 rounded-full bg-tertiary animate-scan-dot"></span>
        <span>{badge}</span>
      </span>
    </a>
  );
}

export function Footer({ detail }: { detail: string }) {
  return (
    <footer className="border-t border-outline-variant bg-surface-container-lowest">
      <div className="max-w-7xl mx-auto px-xl py-lg flex flex-col sm:flex-row items-center justify-between gap-md">
        <span className="font-label text-label-md text-on-surface-variant">
          PL MCP · PICT Live Model Context Protocol
        </span>
        <span className="font-label text-label-md text-on-surface-variant">
          {detail}
        </span>
      </div>
    </footer>
  );
}
