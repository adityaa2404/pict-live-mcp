import { useEffect, useRef, useState } from 'react';
import { Brand, Footer } from './Shell';
import ProjectNotice from './ProjectNotice';
import { mcpEndpoint } from './config';

export default function Home() {
  return (
    <div className="min-h-[1024px] flex flex-col">
      <Header />
      <main id="top" className="flex-1">
        <Hero />
        <ConnectGuide />
        <Stack />
        <Pipeline />
        <Clients />
      </main>
      <Footer detail="Crawl4AI · Supabase · Deno · OAuth 2.1" />
    </div>
  );
}

function Header() {
  return (
    <header className="sticky top-0 z-30 bg-surface border-b border-outline-variant">
      <ProjectNotice />
      <div className="max-w-7xl mx-auto px-xl py-md flex items-center justify-between gap-lg">
        <Brand href="#top" badge="LIVE" />

        <nav aria-label="Primary navigation" className="hidden md:flex items-center gap-lg">
          <a href="#stack" className="font-label text-label-md uppercase text-on-surface-variant hover:text-on-surface transition-colors duration-state-change">
            <span>Stack</span>
          </a>
          <a href="#pipeline" className="font-label text-label-md uppercase text-on-surface-variant hover:text-on-surface transition-colors duration-state-change">
            <span>Pipeline</span>
          </a>
          <a href="#query" className="font-label text-label-md uppercase text-on-surface-variant hover:text-on-surface transition-colors duration-state-change">
            <span>Evidence</span>
          </a>
          <a href="/oauth/consent" className="font-label text-label-md uppercase text-on-surface-variant hover:text-on-surface transition-colors duration-state-change">
            <span>Security</span>
          </a>
        </nav>

        <a href="#connect" className="inline-flex items-center gap-sm bg-primary text-on-primary rounded-full px-md py-xs font-body text-label-lg hover:bg-primary-container hover:text-on-primary-container transition-colors duration-state-change">
          <span className="material-symbols-outlined text-title-md" aria-hidden="true">terminal</span>
          <span>Connect PL MCP</span>
        </a>
      </div>
    </header>
  );
}

function Hero() {
  return (
    <section className="border-b border-outline-variant py-3xl">
      <div className="max-w-7xl mx-auto px-xl grid grid-cols-1 lg:grid-cols-12 gap-xl items-center">
        <div className="lg:col-span-7 flex flex-col gap-lg">
          <div className="inline-flex items-center gap-sm self-start bg-surface-container-lowest border border-outline-variant rounded-full px-md py-xs">
            <span className="w-2 h-2 rounded-full bg-primary animate-scan-dot"></span>
            <span className="font-label text-label-sm uppercase text-on-surface-variant">PICT LIVE · MODEL CONTEXT PROTOCOL</span>
          </div>

          <h1 className="font-headline text-display-lg-mobile md:text-display-lg text-balance">
            <span className="block text-on-surface">PICT Live, wired</span>
            <span className="block text-primary">directly into AI.</span>
          </h1>

          <p className="font-body text-body-lg text-on-surface-variant max-w-prose text-pretty">
            Get candidate-reported PICT Live interviews in your AI chat without opening and copying every post. Find reported rounds and questions, compare companies, and turn the evidence into a prep plan with links to the original reports.
          </p>

          <div className="flex flex-wrap items-center gap-md">
            <a href="#connect" className="inline-flex items-center justify-center gap-sm bg-primary text-on-primary rounded-full px-xl py-sm font-body text-label-lg hover:bg-primary-container hover:text-on-primary-container transition-colors duration-state-change">
              <span>Get started</span>
            </a>

            <a href="#query" className="inline-flex items-center justify-center gap-sm bg-surface-container-lowest text-on-surface border border-outline-variant rounded-full px-xl py-sm font-body text-label-lg hover:bg-surface-container transition-colors duration-state-change">
              <span>Explore Evidence Pack</span>
            </a>
          </div>
        </div>

        {/* MCP Protocol Preview Card */}
        <div id="query" className="min-w-0 lg:col-span-5 bg-surface-container-lowest border border-outline-variant rounded-md overflow-hidden">
          <div className="bg-surface-container-low px-lg py-sm border-b border-outline-variant flex items-center justify-between">
            <span className="font-label text-label-sm uppercase text-on-surface-variant">STREAMABLE HTTP MCP</span>
            <span className="font-label text-label-sm uppercase text-tertiary">EXAMPLE RESPONSE</span>
          </div>
          <div className="p-lg flex flex-col gap-md">
            <div className="bg-surface-dim border border-outline-variant rounded-sm p-md">
              <span className="font-label text-label-sm uppercase text-primary block mb-xs">CLIENT → TOOL CALL</span>
              <p className="font-label text-label-md text-on-surface break-words">
                prepare_for_company(company=&#34;Persistent&#34;, role=&#34;Backend&#34;)
              </p>
            </div>
            <div className="bg-surface-container-low border border-outline-variant rounded-sm p-md flex flex-col gap-xs">
              <span className="font-label text-label-sm uppercase text-tertiary block">EVIDENCE RETURNED</span>
              <p className="font-body text-body-md text-on-surface">
                  Reported rounds, interview questions, and recurring technologies
              </p>
              <span className="font-label text-label-sm text-on-surface-variant">
                Source links included with each experience
              </span>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

function ConnectGuide() {
  const [feedback, setFeedback] = useState('');

  async function copyEndpoint() {
    try {
      await navigator.clipboard.writeText(mcpEndpoint);
      setFeedback('MCP URL copied.');
    } catch {
      setFeedback('Select and copy the URL from the field.');
    }
  }

  return (
    <section id="connect" className="border-b border-outline-variant py-3xl">
      <div className="max-w-7xl mx-auto px-xl grid gap-xl lg:grid-cols-2 lg:items-center">
        <div className="flex flex-col gap-md">
          <h2 className="font-headline text-headline-lg-mobile md:text-headline-lg">Prep right from your chat</h2>
          <ul className="list-disc pl-lg space-y-sm font-body text-body-md text-on-surface-variant">
            <li>Find candidate experiences by company and dig into the reported rounds.</li>
            <li>Compare interview topics or ask for a source-linked study plan.</li>
            <li>If the reports are older than you need, ask again for newer ones to request a refresh.</li>
          </ul>
          <p className="font-body text-body-md text-on-surface">
            Try asking “Find Amazon SDE Intern experiences and show the reported rounds with sources.”
          </p>
        </div>
        <div className="min-w-0 rounded-md border border-outline-variant bg-surface-container-lowest p-lg flex flex-col gap-md">
          <h3 className="font-title text-title-lg">Connect your MCP client</h3>
          <p className="font-body text-body-md text-on-surface-variant">
            Add this URL as a Streamable HTTP server in your MCP client, then sign in and approve access.
          </p>
          <label htmlFor="mcp-server-url" className="font-label text-label-sm uppercase text-on-surface-variant">MCP server URL</label>
          <div className="flex flex-col sm:flex-row gap-sm">
            <input id="mcp-server-url" type="text" readOnly value={mcpEndpoint} onFocus={(event) => event.currentTarget.select()} className="min-w-0 w-full rounded-sm border border-outline-variant bg-surface-dim px-sm py-xs font-label text-label-sm text-on-surface focus:border-primary" />
            <button type="button" onClick={copyEndpoint} className="shrink-0 rounded-full bg-primary px-md py-xs font-body text-label-lg text-on-primary hover:bg-primary-container hover:text-on-primary-container">
              Copy MCP URL
            </button>
          </div>
          <p role="status" hidden={!feedback} className="font-body text-body-md text-on-surface-variant">{feedback}</p>
        </div>
      </div>
    </section>
  );
}

function Stack() {
  return (
    <section id="stack" className="border-b border-outline-variant bg-surface-container-lowest py-xl">
      <div className="max-w-7xl mx-auto px-xl flex flex-col gap-lg">
        <div className="flex items-center justify-between">
          <span className="font-label text-label-md uppercase text-on-surface-variant">POWERED BY</span>
          <span className="font-label text-label-md uppercase text-on-surface-variant">PYTHON · DENO · SUPABASE</span>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-md">
          {/* Python */}
          <div className="bg-surface-container-low border border-outline-variant rounded-sm p-md flex flex-col items-center justify-center gap-sm hover:bg-surface-container transition-colors duration-state-change">
            <svg width="28" height="28" viewBox="0 0 24 24" fill="#3776AB" role="img" aria-label="Python">
              <path d="M14.25.18l.9.2.73.26.59.3.45.32.34.34.25.34.16.33.1.3.04.26.02.2-.01.13V8.5l-.05.63-.13.55-.21.46-.26.38-.3.31-.33.25-.35.19-.35.14-.33.1-.3.07-.26.04-.21.02H8.77l-.69.05-.59.14-.5.22-.41.27-.33.32-.27.35-.2.36-.15.37-.1.35-.07.32-.04.27-.02.21v3.06H3.17l-.21-.03-.28-.07-.32-.12-.35-.18-.36-.26-.36-.36-.35-.46-.32-.59-.28-.73-.21-.88-.14-1.05-.05-1.23.06-1.22.16-1.04.24-.87.32-.71.36-.57.4-.44.42-.33.42-.24.4-.16.36-.1.32-.05.24-.01h.16l.06.01h8.16v-.83H6.18l-.01-2.75-.02-.37.05-.34.11-.31.17-.28.25-.26.31-.23.38-.2.44-.18.51-.15.58-.12.64-.1.71-.06.77-.04.84-.02 1.27.05zm-6.3 1.98l-.23.33-.08.41.08.41.23.34.33.22.41.09.41-.09.33-.22.23-.34.08-.41-.08-.41-.23-.33-.33-.22-.41-.09-.41.09zm13.09 3.95l.28.06.32.12.35.18.36.27.36.35.35.47.32.59.28.73.21.88.14 1.04.05 1.23-.06 1.23-.16 1.04-.24.86-.32.71-.36.57-.4.45-.42.33-.42.24-.4.16-.36.09-.32.05-.24.02-.16-.01h-8.22v.82h5.84l.01 2.76.02.36-.05.34-.11.31-.17.29-.25.25-.31.24-.38.2-.44.17-.51.15-.58.13-.64.09-.71.07-.77.04-.84.01-1.27-.04-1.07-.14-.9-.2-.73-.25-.59-.3-.45-.33-.34-.34-.25-.34-.16-.33-.1-.3-.04-.25-.02-.2.01-.13v-5.34l.05-.64.13-.54.21-.46.26-.38.3-.32.33-.24.35-.2.35-.14.33-.1.3-.06.26-.04.21-.02.13-.01h5.84l.69-.05.59-.14.5-.21.41-.28.33-.32.27-.35.2-.36.15-.36.1-.35.07-.32.04-.28.02-.21V6.07h2.09l.14.01zm-6.47 14.25l-.23.33-.08.41.08.41.23.33.33.23.41.08.41-.08.33-.23.23-.33.08-.41-.08-.41-.23-.33-.33-.23-.41-.08-.41.08z"></path>
            </svg>
            <span className="font-label text-label-sm text-on-surface">Python</span>
          </div>

          {/* Crawl4AI (Exact Logo from uploaded image) */}
          <div className="bg-surface-container-low border border-outline-variant rounded-sm p-md flex flex-col items-center justify-center gap-sm hover:bg-surface-container transition-colors duration-state-change">
            <svg width="28" height="28" viewBox="0 0 24 24" fill="#2CE6E0" role="img" aria-label="Crawl4AI">
              <path d="M3.4 3.5H6.8L20.6 20.5H17.2L3.4 3.5Z"></path>
              <path d="M20.6 3.5H17.2L3.4 20.5H6.8L20.6 3.5Z"></path>
              <path d="M1.2 7.5H3.7L7.1 12L3.7 16.5H1.2L4.6 12L1.2 7.5Z"></path>
              <path d="M22.8 7.5H20.3L16.9 12L20.3 16.5H22.8L19.4 12L22.8 7.5Z"></path>
            </svg>
            <span className="font-label text-label-sm text-on-surface">Crawl4AI</span>
          </div>

          {/* Pydantic */}
          <div className="bg-surface-container-low border border-outline-variant rounded-sm p-md flex flex-col items-center justify-center gap-sm hover:bg-surface-container transition-colors duration-state-change">
            <svg width="28" height="28" viewBox="0 0 24 24" fill="#E92063" role="img" aria-label="Pydantic">
              <path d="m23.826 17.316-4.23-5.866-6.847-9.496c-.348-.48-1.151-.48-1.497 0l-6.845 9.494-4.233 5.868a.925.925 0 0 0 .46 1.417l11.078 3.626h.002a.92.92 0 0 0 .572 0h.002l11.077-3.626c.28-.092.5-.31.59-.592a.916.916 0 0 0-.13-.825h.002ZM12.001 4.07l4.44 6.158-4.152-1.36c-.032-.01-.066-.008-.098-.016a.8.8 0 0 0-.096-.016c-.032-.004-.062-.016-.094-.016s-.062.012-.094.016a.74.74 0 0 0-.096.016c-.032.006-.066.006-.096.016L7.59 10.221l-.026.008 4.44-6.158h-.002Zm-6.273 8.7 4.834-1.583.516-.168v9.19L2.41 17.372l3.317-4.6Zm7.197 7.437V11.02l5.35 1.752 3.316 4.598-8.666 2.838Z"></path>
            </svg>
            <span className="font-label text-label-sm text-on-surface">Pydantic</span>
          </div>

          {/* Supabase */}
          <div className="bg-surface-container-low border border-outline-variant rounded-sm p-md flex flex-col items-center justify-center gap-sm hover:bg-surface-container transition-colors duration-state-change">
            <svg width="28" height="28" viewBox="0 0 24 24" fill="#3FCF8E" role="img" aria-label="Supabase">
              <path d="M11.9 1.036c-.015-.986-1.26-1.41-1.874-.637L.764 12.05C-.33 13.427.65 15.455 2.409 15.455h9.579l.113 7.51c.014.985 1.259 1.408 1.873.636l9.262-11.653c1.093-1.375.113-3.403-1.645-3.403h-9.642z"></path>
            </svg>
            <span className="font-label text-label-sm text-on-surface">Supabase</span>
          </div>

          {/* PostgreSQL */}
          <div className="bg-surface-container-low border border-outline-variant rounded-sm p-md flex flex-col items-center justify-center gap-sm hover:bg-surface-container transition-colors duration-state-change">
            <svg width="28" height="28" viewBox="0 0 24 24" fill="#4169E1" role="img" aria-label="PostgreSQL">
              <path d="M23.5594 14.7228a.5269.5269 0 0 0-.0563-.1191c-.139-.2632-.4768-.3418-1.0074-.2321-1.6533.3411-2.2935.1312-2.5256-.0191 1.342-2.0482 2.445-4.522 3.0411-6.8297.2714-1.0507.7982-3.5237.1222-4.7316a1.5641 1.5641 0 0 0-.1509-.235C21.6931.9086 19.8007.0248 17.5099.0005c-1.4947-.0158-2.7705.3461-3.1161.4794a9.449 9.449 0 0 0-.5159-.0816 8.044 8.044 0 0 0-1.3114-.1278c-1.1822-.0184-2.2038.2642-3.0498.8406-.8573-.3211-4.7888-1.645-7.2219.0788C.9359 2.1526.3086 3.8733.4302 6.3043c.0409.818.5069 3.334 1.2423 5.7436.4598 1.5065.9387 2.7019 1.4334 3.582.553.9942 1.1259 1.5933 1.7143 1.7895.4474.1491 1.1327.1441 1.8581-.7279.8012-.9635 1.5903-1.8258 1.9446-2.2069.4351.2355.9064.3625 1.39.3772a.0569.0569 0 0 0 .0004.0041 11.0312 11.0312 0 0 0-.2472.3054c-.3389.4302-.4094.5197-1.5002.7443-.3102.064-1.1344.2339-1.1464.8115-.0025.1224.0329.2309.0919.3268.2269.4231.9216.6097 1.015.6331 1.3345.3335 2.5044.092 3.3714-.6787-.017 2.231.0775 4.4174.3454 5.0874.2212.5529.7618 1.9045 2.4692 1.9043.2505 0 .5263-.0291.8296-.0941 1.7819-.3821 2.5557-1.1696 2.855-2.9059.1503-.8707.4016-2.8753.5388-4.1012.0169-.0703.0357-.1207.057-.1362.0007-.0005.0697-.0471.4272.0307a.3673.3673 0 0 0 .0443.0068l.2539.0223.0149.001c.8468.0384 1.9114-.1426 2.5312-.4308.6438-.2988 1.8057-1.0323 1.5951-1.6698zM2.371 11.8765c-.7435-2.4358-1.1779-4.8851-1.2123-5.5719-.1086-2.1714.4171-3.6829 1.5623-4.4927 1.8367-1.2986 4.8398-.5408 6.108-.13-.0032.0032-.0066.0061-.0098.0094-2.0238 2.044-1.9758 5.536-1.9708 5.7495-.0002.0823.0066.1989.0162.3593.0348.5873.0996 1.6804-.0735 2.9184-.1609 1.1504.1937 2.2764.9728 3.0892.0806.0841.1648.1631.2518.2374-.3468.3714-1.1004 1.1926-1.9025 2.1576-.5677.6825-.9597.5517-1.0886.5087-.3919-.1307-.813-.5871-1.2381-1.3223-.4796-.839-.9635-2.0317-1.4155-3.5126zm6.0072 5.0871c-.1711-.0428-.3271-.1132-.4322-.1772.0889-.0394.2374-.0902.4833-.1409 1.2833-.2641 1.4815-.4506 1.9143-1.0002.0992-.126.2116-.2687.3673-.4426a.3549.3549 0 0 0 .0737-.1298c.1708-.1513.2724-.1099.4369-.0417.156.0646.3078.26.3695.4752.0291.1016.0619.2945-.0452.4444-.9043 1.2658-2.2216 1.2494-3.1676 1.0128zm2.094-3.988-.0525.141c-.133.3566-.2567.6881-.3334 1.003-.6674-.0021-1.3168-.2872-1.8105-.8024-.6279-.6551-.9131-1.5664-.7825-2.5004.1828-1.3079.1153-2.4468.079-3.0586-.005-.0857-.0095-.1607-.0122-.2199.2957-.2621 1.6659-.9962 2.6429-.7724.4459.1022.7176.4057.8305.928.5846 2.7038.0774 3.8307-.3302 4.7363-.084.1866-.1633.3629-.2311.5454zm7.3637 4.5725c-.0169.1768-.0358.376-.0618.5959l-.146.4383a.3547.3547 0 0 0-.0182.1077c-.0059.4747-.054.6489-.115.8693-.0634.2292-.1353.4891-.1794 1.0575-.11 1.4143-.8782 2.2267-2.4172 2.5565-1.5155.3251-1.7843-.4968-2.0212-1.2217a6.5824 6.5824 0 0 0-.0769-.2266c-.2154-.5858-.1911-1.4119-.1574-2.5551.0165-.5612-.0249-1.9013-.3302-2.6462.0044-.2932.0106-.5909.019-.8918a.3529.3529 0 0 0-.0153-.1126 1.4927 1.4927 0 0 0-.0439-.208c-.1226-.4283-.4213-.7866-.7797-.9351-.1424-.059-.4038-.1672-.7178-.0869.067-.276.1831-.5875.309-.9249l.0529-.142c.0595-.16.134-.3257.213-.5012.4265-.9476 1.0106-2.2453.3766-5.1772-.2374-1.0981-1.0304-1.6343-2.2324-1.5098-.7207.0746-1.3799.3654-1.7088.5321a5.6716 5.6716 0 0 0-.1958.1041c.0918-1.1064.4386-3.1741 1.7357-4.4823a4.0306 4.0306 0 0 1 .3033-.276.3532.3532 0 0 0 .1447-.0644c.7524-.5706 1.6945-.8506 2.802-.8325.4091.0067.8017.0339 1.1742.081 1.939.3544 3.2439 1.4468 4.0359 2.3827.8143.9623 1.2552 1.9315 1.4312 2.4543-1.3232-.1346-2.2234.1268-2.6797.779-.9926 1.4189.543 4.1729 1.2811 5.4964.1353.2426.2522.4522.2889.5413.2403.5825.5515.9713.7787 1.2552.0696.087.1372.1714.1885.245-.4008.1155-1.1208.3825-1.0552 1.717-.0123.1563-.0423.4469-.0834.8148-.0461.2077-.0702.4603-.0994.7662zm.8905-1.6211c-.0405-.8316.2691-.9185.5967-1.0105a2.8566 2.8566 0 0 0 .135-.0406 1.202 1.202 0 0 0 .1342.103c.5703.3765 1.5823.4213 3.0068.1344-.2016.1769-.5189.3994-.9533.6011-.4098.1903-1.0957.333-1.7473.3636-.7197.0336-1.0859-.0807-1.1721-.151zm.5695-9.2712c-.0059.3508-.0542.6692-.1054 1.0017-.055.3576-.112.7274-.1264 1.1762-.0142.4368.0404.8909.0932 1.3301.1066.887.216 1.8003-.2075 2.7014a3.5272 3.5272 0 0 1-.1876-.3856c-.0527-.1276-.1669-.3326-.3251-.6162-.6156-1.1041-2.0574-3.6896-1.3193-4.7446.3795-.5427 1.3408-.5661 2.1781-.463zm.2284 7.0137a12.3762 12.3762 0 0 0-.0853-.1074l-.0355-.0444c.7262-1.1995.5842-2.3862.4578-3.4385-.0519-.4318-.1009-.8396-.0885-1.2226.0129-.4061.0666-.7543.1185-1.0911.0639-.415.1288-.8443.1109-1.3505.0134-.0531.0188-.1158.0118-.1902-.0457-.4855-.5999-1.938-1.7294-3.253-.6076-.7073-1.4896-1.4972-2.6889-2.0395.5251-.1066 1.2328-.2035 2.0244-.1859 2.0515.0456 3.6746.8135 4.8242 2.2824a.908.908 0 0 1 .0667.1002c.7231 1.3556-.2762 6.2751-2.9867 10.5405zm-8.8166-6.1162c-.025.1794-.3089.4225-.6211.4225a.5821.5821 0 0 1-.0809-.0056c-.1873-.026-.3765-.144-.5059-.3156-.0458-.0605-.1203-.178-.1055-.2844.0055-.0401.0261-.0985.0925-.1488.1182-.0894.3518-.1226.6096-.0867.3163.0441.6426.1938.6113.4186zm7.9305-.4114c.0111.0792-.049.201-.1531.3102-.0683.0717-.212.1961-.4079.2232a.5456.5456 0 0 1-.075.0052c-.2935 0-.5414-.2344-.5607-.3717-.024-.1765.2641-.3106.5611-.352.297-.0414.6111.0088.6356.1851z"></path>
            </svg>
            <span className="font-label text-label-sm text-on-surface">PostgreSQL</span>
          </div>

          {/* Deno */}
          <div className="bg-surface-container-low border border-outline-variant rounded-sm p-md flex flex-col items-center justify-center gap-sm hover:bg-surface-container transition-colors duration-state-change">
            <svg width="28" height="28" viewBox="0 0 24 24" fill="#F3F4F6" role="img" aria-label="Deno">
              <path d="M1.105 18.02A11.9 11.9 0 0 1 0 12.985q0-.698.078-1.376a12 12 0 0 1 .231-1.34A12 12 0 0 1 4.025 4.02a12 12 0 0 1 5.46-2.771 12 12 0 0 1 3.428-.23c1.452.112 2.825.477 4.077 1.05a12 12 0 0 1 2.78 1.774 12.02 12.02 0 0 1 4.053 7.078A12 12 0 0 1 24 12.985q0 .454-.036.914a12 12 0 0 1-.728 3.305 12 12 0 0 1-2.38 3.875c-1.33 1.357-3.02 1.962-4.43 1.936a4.4 4.4 0 0 1-2.724-1.024c-.99-.853-1.391-1.83-1.53-2.919a5 5 0 0 1 .128-1.518c.105-.38.37-1.116.76-1.437-.455-.197-1.04-.624-1.226-.829-.045-.05-.04-.13 0-.183a.155.155 0 0 1 .177-.053c.392.134.869.267 1.372.35.66.111 1.484.25 2.317.292 2.03.1 4.153-.813 4.812-2.627s.403-3.609-1.96-4.685-3.454-2.356-5.363-3.128c-1.247-.505-2.636-.205-4.06.582-3.838 2.121-7.277 8.822-5.69 15.032a.191.191 0 0 1-.315.19 12 12 0 0 1-1.25-1.634 12 12 0 0 1-.769-1.404M11.57 6.087c.649-.051 1.214.501 1.31 1.236.13.979-.228 1.99-1.41 2.013-1.01.02-1.315-.997-1.248-1.614.066-.616.574-1.575 1.35-1.635"></path>
            </svg>
            <span className="font-label text-label-sm text-on-surface">Deno</span>
          </div>

          {/* OAuth 2.1 (OpenID) */}
          <div className="bg-surface-container-low border border-outline-variant rounded-sm p-md flex flex-col items-center justify-center gap-sm hover:bg-surface-container transition-colors duration-state-change">
            <svg width="28" height="28" viewBox="0 0 24 24" fill="#F78C40" role="img" aria-label="OAuth 2.1">
              <path d="M14.54.889l-3.63 1.773v18.17c-4.15-.52-7.27-2.78-7.27-5.5 0-2.58 2.8-4.75 6.63-5.41v-2.31C4.42 8.322 0 11.502 0 15.332c0 3.96 4.74 7.24 10.91 7.78l3.63-1.71V.888m.64 6.724v2.31c1.43.25 2.71.7 3.76 1.31l-1.97 1.11 7.03 1.53-.5-5.21-1.87 1.06c-1.74-1.06-3.96-1.81-6.45-2.11z"></path>
            </svg>
            <span className="font-label text-label-sm text-on-surface">OAuth 2.1</span>
          </div>

          {/* Model Context Protocol */}
          <div className="bg-surface-container-low border border-outline-variant rounded-sm p-md flex flex-col items-center justify-center gap-sm hover:bg-surface-container transition-colors duration-state-change">
            <svg width="28" height="28" viewBox="0 0 24 24" fill="#A78BFA" role="img" aria-label="MCP + Graph">
              <path d="M13.85 0a4.16 4.16 0 0 0-2.95 1.217L1.456 10.66a.835.835 0 0 0 0 1.18.835.835 0 0 0 1.18 0l9.442-9.442a2.49 2.49 0 0 1 3.541 0 2.49 2.49 0 0 1 0 3.541L8.59 12.97l-.1.1a.835.835 0 0 0 0 1.18.835.835 0 0 0 1.18 0l.1-.098 7.03-7.034a2.49 2.49 0 0 1 3.542 0l.049.05a2.49 2.49 0 0 1 0 3.54l-8.54 8.54a1.96 1.96 0 0 0 0 2.755l1.753 1.753a.835.835 0 0 0 1.18 0 .835.835 0 0 0 0-1.18l-1.753-1.753a.266.266 0 0 1 0-.394l8.54-8.54a4.185 4.185 0 0 0 0-5.9l-.05-.05a4.16 4.16 0 0 0-2.95-1.218c-.2 0-.401.02-.6.048a4.17 4.17 0 0 0-1.17-3.552A4.16 4.16 0 0 0 13.85 0m0 3.333a.84.84 0 0 0-.59.245L6.275 10.56a4.186 4.186 0 0 0 0 5.902 4.186 4.186 0 0 0 5.902 0L19.16 9.48a.835.835 0 0 0 0-1.18.835.835 0 0 0-1.18 0l-6.985 6.984a2.49 2.49 0 0 1-3.54 0 2.49 2.49 0 0 1 0-3.54l6.983-6.985a.835.835 0 0 0 0-1.18.84.84 0 0 0-.59-.245"></path>
            </svg>
            <span className="font-label text-label-sm text-on-surface">MCP + Graph</span>
          </div>
        </div>
      </div>
    </section>
  );
}

function Pipeline() {
  const [processed, setProcessed] = useState(4);
  const [activeStage, setActiveStage] = useState(1);
  const timer = useRef<number | undefined>(undefined);

  useEffect(() => () => window.clearInterval(timer.current), []);

  function replay() {
    window.clearInterval(timer.current);
    setProcessed(0);
    setActiveStage(1);

    let stage = 0;
    timer.current = window.setInterval(() => {
      stage += 1;
      setActiveStage(stage);
      setProcessed(stage);
      if (stage === 4) window.clearInterval(timer.current);
    }, 550);
  }

  return (
    <section id="pipeline" className="border-b border-outline-variant py-3xl">
      <div className="max-w-7xl mx-auto px-xl flex flex-col gap-xl">
        <div className="flex flex-col md:flex-row md:items-end justify-between gap-md">
          <div className="flex flex-col gap-xs">
            <span className="font-label text-label-md uppercase text-primary">INGESTION ENGINE</span>
            <h2 className="font-headline text-headline-lg-mobile md:text-headline-lg text-on-surface">
              How pages become evidence
            </h2>
          </div>

          <button type="button" onClick={replay} className="inline-flex items-center gap-sm bg-surface-container-lowest text-on-surface border border-outline-variant rounded-full px-lg py-xs font-label text-label-md hover:bg-surface-container transition-colors duration-state-change">
            <span className="material-symbols-outlined text-title-md text-tertiary" aria-hidden="true">play_arrow</span>
            <span>Replay Crawl Animation</span>
          </button>
        </div>

        {/* Animated 4-Stage Pipeline Flow */}
        <div className="bg-surface-container-lowest border border-outline-variant rounded-md p-xl flex flex-col gap-xl">
          <div className="grid grid-cols-1 lg:grid-cols-11 gap-md items-center">

            {/* Stage 1 */}
            <div className={`lg:col-span-2 bg-surface-container-low border ${activeStage === 1 ? "border-primary" : "border-outline-variant"} rounded-sm p-md flex flex-col gap-xs transition-colors duration-panel-switch`}>
              <div className="flex items-center justify-between">
                <span className="font-label text-label-sm text-on-surface-variant">01 · DISCOVER</span>
                <span className="w-2 h-2 rounded-full bg-primary animate-scan-dot"></span>
              </div>
              <span className="font-title text-title-md text-on-surface">Sitemap &amp; Index</span>
              <span className="font-label text-label-sm text-on-surface-variant">pict.live/companies</span>
            </div>

            {/* Animated Connector 1 */}
            <div className="hidden lg:flex lg:col-span-1 items-center justify-center relative overflow-hidden h-6">
              <div className="w-full h-px bg-outline-variant"></div>
              <span className="absolute left-0 w-3 h-1.5 rounded-full bg-secondary animate-packet"></span>
            </div>

            {/* Stage 2 */}
            <div className={`lg:col-span-2 bg-surface-container-low border ${activeStage === 2 ? "border-primary" : "border-outline-variant"} rounded-sm p-md flex flex-col gap-xs transition-colors duration-panel-switch`}>
              <div className="flex items-center justify-between">
                <span className="font-label text-label-sm text-on-surface-variant">02 · CRAWL4AI</span>
                <span className="w-2 h-2 rounded-full bg-secondary animate-scan-dot"></span>
              </div>
              <span className="font-title text-title-md text-on-surface">Headless Browser</span>
              <span className="font-label text-label-sm text-on-surface-variant">robots.txt + pacing</span>
            </div>

            {/* Animated Connector 2 */}
            <div className="hidden lg:flex lg:col-span-1 items-center justify-center relative overflow-hidden h-6">
              <div className="w-full h-px bg-outline-variant"></div>
              <span className="absolute left-0 w-3 h-1.5 rounded-full bg-tertiary animate-packet-delay-1"></span>
            </div>

            {/* Stage 3 */}
            <div className={`lg:col-span-2 bg-surface-container-low border ${activeStage === 3 ? "border-primary" : "border-outline-variant"} rounded-sm p-md flex flex-col gap-xs transition-colors duration-panel-switch`}>
              <div className="flex items-center justify-between">
                <span className="font-label text-label-sm text-on-surface-variant">03 · PARSE</span>
                <span className="w-2 h-2 rounded-full bg-tertiary animate-scan-dot"></span>
              </div>
              <span className="font-title text-title-md text-on-surface">BS4 + Pydantic</span>
              <span className="font-label text-label-sm text-on-surface-variant">SHA-256 dedup</span>
            </div>

            {/* Animated Connector 3 */}
            <div className="hidden lg:flex lg:col-span-1 items-center justify-center relative overflow-hidden h-6">
              <div className="w-full h-px bg-outline-variant"></div>
              <span className="absolute left-0 w-3 h-1.5 rounded-full bg-primary animate-packet-delay-2"></span>
            </div>

            {/* Stage 4 */}
            <div className={`lg:col-span-2 bg-surface-container-low border ${activeStage === 4 ? "border-primary" : "border-outline-variant"} rounded-sm p-md flex flex-col gap-xs transition-colors duration-panel-switch`}>
              <div className="flex items-center justify-between">
                <span className="font-label text-label-sm text-on-surface-variant">04 · SERVE</span>
                <span className="w-2 h-2 rounded-full bg-primary animate-scan-dot"></span>
              </div>
              <span className="font-title text-title-md text-on-surface">Supabase → AI</span>
              <span className="font-label text-label-sm text-on-surface-variant">Deno MCP + ChatGPT</span>
            </div>

          </div>

          {/* Live Crawl Stream Console */}
          <div className="bg-surface-dim border border-outline-variant rounded-sm overflow-hidden">
            <div className="px-lg py-sm border-b border-outline-variant flex items-center justify-between">
              <div className="flex items-center gap-sm">
                <span className="w-2 h-2 rounded-full bg-tertiary animate-scan-dot"></span>
                <span id="crawl-status-label" className="font-label text-label-sm uppercase text-on-surface">STREAMING CRAWL4AI INGESTION LOG</span>
              </div>
              <span role="status" className="font-label text-label-sm text-on-surface-variant tabular-nums">{processed} / 4 PAGES PROCESSED</span>
            </div>

            {/* Animated Progress Bar */}
            <div className="w-full h-1 bg-surface-container">
              <div style={{ transform: `scaleX(${processed === 0 ? 0.15 : processed / 4})` }} className="h-1 bg-tertiary w-full origin-left transition-transform duration-panel-switch"></div>
            </div>

            <div id="crawl-log-rows" className="divide-y divide-outline-variant">
              <div className="px-lg py-sm flex flex-wrap items-center justify-between gap-sm">
                <span className="min-w-0 break-words font-label text-label-md text-on-surface">/single/persistent-systems-backend</span>
                <span className="font-label text-label-sm text-on-surface-variant">4 rounds · 11 questions · SHA-256 created</span>
                <span className="font-label text-label-sm uppercase bg-tertiary text-on-tertiary px-sm py-xs rounded-sm">PARSED</span>
              </div>
              <div className="px-lg py-sm flex flex-wrap items-center justify-between gap-sm">
                <span className="min-w-0 break-words font-label text-label-md text-on-surface">/single/phonepe-sde-drive</span>
                <span className="font-label text-label-sm text-on-surface-variant">3 rounds · 9 questions · SHA-256 unchanged</span>
                <span className="font-label text-label-sm uppercase bg-surface-container text-on-surface px-sm py-xs rounded-sm">UNCHANGED</span>
              </div>
              <div className="px-lg py-sm flex flex-wrap items-center justify-between gap-sm">
                <span className="min-w-0 break-words font-label text-label-md text-on-surface">/single/barclays-graduate-analyst</span>
                <span className="font-label text-label-sm text-on-surface-variant">3 rounds · 8 questions · SHA-256 updated</span>
                <span className="font-label text-label-sm uppercase bg-primary text-on-primary px-sm py-xs rounded-sm">UPDATED</span>
              </div>
              <div className="px-lg py-sm flex flex-wrap items-center justify-between gap-sm">
                <span className="min-w-0 break-words font-label text-label-md text-on-surface">/single/mastercard-ppo-conversion</span>
                <span className="font-label text-label-sm text-on-surface-variant">Retry scheduled · 7-day max backoff</span>
                <span className="font-label text-label-sm uppercase bg-secondary text-on-secondary px-sm py-xs rounded-sm">BACKOFF</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

function Clients() {
  return (
    <section id="clients" className="py-3xl bg-surface">
      <div className="max-w-7xl mx-auto px-xl flex flex-col gap-xl">
        <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-md">
          <div className="flex flex-col gap-xs">
            <span className="font-label text-label-md uppercase text-primary">CAN BE USED WITH</span>
            <h2 className="font-headline text-headline-lg-mobile md:text-headline-lg text-on-surface">
              Works across your AI stack
            </h2>
          </div>
          <span className="font-label text-label-sm uppercase text-on-surface-variant">STREAMABLE HTTP · REMOTE MCP</span>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-md items-stretch">
          {/* Claude */}
          <div className="group bg-surface-container-lowest border border-outline-variant rounded-md p-lg flex flex-col items-center justify-center gap-sm hover:bg-surface-container-low hover:border-outline transition-colors duration-state-change">
            <div className="grayscale opacity-60 group-hover:grayscale-0 group-hover:opacity-100 transition-[filter,opacity] duration-state-change">
              <svg width="32" height="32" viewBox="0 0 24 24" fill="#D97757" role="img" aria-label="Claude">
                <path d="m4.7144 15.9555 4.7174-2.6471.079-.2307-.079-.1275h-.2307l-.7893-.0486-2.6956-.0729-2.3375-.0971-2.2646-.1214-.5707-.1215-.5343-.7042.0546-.3522.4797-.3218.686.0608 1.5179.1032 2.2767.1578 1.6514.0972 2.4468.255h.3886l.0546-.1579-.1336-.0971-.1032-.0972L6.973 9.8356l-2.55-1.6879-1.3356-.9714-.7225-.4918-.3643-.4614-.1578-1.0078.6557-.7225.8803.0607.2246.0607.8925.686 1.9064 1.4754 2.4893 1.8336.3643.3035.1457-.1032.0182-.0728-.164-.2733-1.3539-2.4467-1.445-2.4893-.6435-1.032-.17-.6194c-.0607-.255-.1032-.4674-.1032-.7285L6.287.1335 6.6997 0l.9957.1336.419.3642.6192 1.4147 1.0018 2.2282 1.5543 3.0296.4553.8985.2429.8318.091.255h.1579v-.1457l.1275-1.706.2368-2.0947.2307-2.6957.0789-.7589.3764-.9107.7468-.4918.5828.2793.4797.686-.0668.4433-.2853 1.8517-.5586 2.9021-.3643 1.9429h.2125l.2429-.2429.9835-1.3053 1.6514-2.0643.7286-.8196.85-.9046.5464-.4311h1.0321l.759 1.1293-.34 1.1657-1.0625 1.3478-.8804 1.1414-1.2628 1.7-.7893 1.36.0729.1093.1882-.0183 2.8535-.607 1.5421-.2794 1.8396-.3157.8318.3886.091.3946-.3278.8075-1.967.4857-2.3072.4614-3.4364.8136-.0425.0304.0486.0607 1.5482.1457.6618.0364h1.621l3.0175.2247.7892.522.4736.6376-.079.4857-1.2142.6193-1.6393-.3886-3.825-.9107-1.3113-.3279h-.1822v.1093l1.0929 1.0686 2.0035 1.8092 2.5075 2.3314.1275.5768-.3218.4554-.34-.0486-2.2039-1.6575-.85-.7468-1.9246-1.621h-.1275v.17l.4432.6496 2.3436 3.5214.1214 1.0807-.17.3521-.6071.2125-.6679-.1214-1.3721-1.9246L14.38 17.959l-1.1414-1.9428-.1397.079-.674 7.2552-.3156.3703-.7286.2793-.6071-.4614-.3218-.7468.3218-1.4753.3886-1.9246.3157-1.53.2853-1.9004.17-.6314-.0121-.0425-.1397.0182-1.4328 1.9672-2.1796 2.9446-1.7243 1.8456-.4128.164-.7164-.3704.0667-.6618.4008-.5889 2.386-3.0357 1.4389-1.882.929-1.0868-.0062-.1579h-.0546l-6.3385 4.1164-1.1293.1457-.4857-.4554.0608-.7467.2307-.2429 1.9064-1.3114Z"></path>
              </svg>
            </div>
            <span className="font-label text-label-md text-on-surface">Claude</span>
          </div>

          {/* Claude Code */}
          <div className="group bg-surface-container-lowest border border-outline-variant rounded-md p-lg flex flex-col items-center justify-center gap-sm hover:bg-surface-container-low hover:border-outline transition-colors duration-state-change">
            <div className="grayscale opacity-60 group-hover:grayscale-0 group-hover:opacity-100 transition-[filter,opacity] duration-state-change">
              <svg width="32" height="32" viewBox="0 0 24 24" fill="none" role="img" aria-label="Claude Code">
                <rect x="2" y="3" width="20" height="18" rx="4" fill="#1C1917" stroke="#D97757" strokeWidth="1.6"></rect>
                <path d="M6.5 9.5L10 12L6.5 14.5" stroke="#D97757" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"></path>
                <path d="M12 14.5H17.5" stroke="#F4F4F5" strokeWidth="1.8" strokeLinecap="round"></path>
              </svg>
            </div>
            <span className="font-label text-label-md text-on-surface">Claude Code</span>
          </div>

          {/* Codex */}
          <div className="group bg-surface-container-lowest border border-outline-variant rounded-md p-lg flex flex-col items-center justify-center gap-sm hover:bg-surface-container-low hover:border-outline transition-colors duration-state-change">
            <div className="grayscale opacity-60 group-hover:grayscale-0 group-hover:opacity-100 transition-[filter,opacity] duration-state-change">
              <svg width="32" height="32" viewBox="0 0 24 24" fill="#10A37F" role="img" aria-label="Codex">
                <path d="M22.2819 9.8211a5.9847 5.9847 0 0 0-.5157-4.9108 6.0462 6.0462 0 0 0-6.5098-2.9A6.0651 6.0651 0 0 0 4.9807 4.1818a5.9847 5.9847 0 0 0-3.9977 2.9 6.0462 6.0462 0 0 0 .7427 7.0966 5.98 5.98 0 0 0 .511 4.9107 6.051 6.051 0 0 0 6.5146 2.9001A5.9847 5.9847 0 0 0 13.2599 24a6.0557 6.0557 0 0 0 5.7718-4.2058 5.9894 5.9894 0 0 0 3.9977-2.9001 6.0557 6.0557 0 0 0-.7475-7.0729zm-9.022 12.6081a4.4755 4.4755 0 0 1-2.8764-1.0408l.1419-.0804 4.7783-2.7582a.7948.7948 0 0 0 .3927-.6813v-6.7369l2.02 1.1686a.071.071 0 0 1 .038.052v5.5826a4.504 4.504 0 0 1-4.4945 4.4944zm-9.6607-4.1254a4.4708 4.4708 0 0 1-.5346-3.0137l.142.0852 4.783 2.7582a.7712.7712 0 0 0 .7806 0l5.8428-3.3685v2.3324a.0804.0804 0 0 1-.0332.0615L9.74 19.9502a4.4992 4.4992 0 0 1-6.1408-1.6464zM2.3408 7.8956a4.485 4.485 0 0 1 2.3655-1.9728V11.6a.7664.7664 0 0 0 .3879.6765l5.8144 3.3543-2.0201 1.1685a.0757.0757 0 0 1-.071 0l-4.8303-2.7865A4.504 4.504 0 0 1 2.3408 7.872zm16.5963 3.8558L13.1038 8.364 15.1192 7.2a.0757.0757 0 0 1 .071 0l4.8303 2.7913a4.4944 4.4944 0 0 1-.6765 8.1042v-5.6772a.79.79 0 0 0-.407-.667zm2.0107-3.0231l-.142-.0852-4.7735-2.7818a.7759.7759 0 0 0-.7854 0L9.409 9.2297V6.8974a.0662.0662 0 0 1 .0284-.0615l4.8303-2.7866a4.4992 4.4992 0 0 1 6.6802 4.66zM8.3065 12.863l-2.02-1.1638a.0804.0804 0 0 1-.038-.0567V6.0742a4.4992 4.4992 0 0 1 7.3757-3.4537l-.142.0805L8.704 5.459a.7948.7948 0 0 0-.3927.6813zm1.0976-2.3654l2.602-1.4998 2.6069 1.4998v2.9994l-2.5974 1.4997-2.6067-1.4997Z"></path>
              </svg>
            </div>
            <span className="font-label text-label-md text-on-surface">Codex</span>
          </div>

          {/* ChatGPT Plugin */}
          <div className="group bg-surface-container-lowest border border-outline-variant rounded-md p-lg flex flex-col items-center justify-center gap-sm hover:bg-surface-container-low hover:border-outline transition-colors duration-state-change">
            <div className="grayscale opacity-60 group-hover:grayscale-0 group-hover:opacity-100 transition-[filter,opacity] duration-state-change">
              <svg width="32" height="32" viewBox="0 0 24 24" fill="none" role="img" aria-label="ChatGPT Plugin">
                <rect x="2" y="2" width="20" height="20" rx="6" fill="#10A37F"></rect>
                <path d="M12 6.5a5.5 5.5 0 0 0-4.76 8.25L6.5 17.5l2.75-.74A5.5 5.5 0 1 0 12 6.5Z" stroke="#FFFFFF" strokeWidth="1.6" strokeLinejoin="round"></path>
                <circle cx="10" cy="12" r="0.9" fill="#FFFFFF"></circle>
                <circle cx="14" cy="12" r="0.9" fill="#FFFFFF"></circle>
              </svg>
            </div>
            <span className="font-label text-label-md text-on-surface">ChatGPT Plugin</span>
          </div>

          {/* VS Code Desktop */}
          <div className="group bg-surface-container-lowest border border-outline-variant rounded-md p-lg flex flex-col items-center justify-center gap-sm hover:bg-surface-container-low hover:border-outline transition-colors duration-state-change">
            <div className="grayscale opacity-60 group-hover:grayscale-0 group-hover:opacity-100 transition-[filter,opacity] duration-state-change">
              <svg width="32" height="32" viewBox="0 0 24 24" fill="#007ACC" role="img" aria-label="VS Code Desktop">
                <path d="M23.15 2.587L18.21.21a1.494 1.494 0 0 0-1.705.29l-9.46 8.63-4.12-3.128a.999.999 0 0 0-1.276.057L.327 7.261A1 1 0 0 0 .326 8.74L3.899 12 .326 15.26a1 1 0 0 0 .001 1.479L1.65 17.94a.999.999 0 0 0 1.276.057l4.12-3.128 9.46 8.63a1.492 1.492 0 0 0 1.704.29l4.942-2.377A1.5 1.5 0 0 0 24 20.06V3.939a1.5 1.5 0 0 0-.85-1.352zm-5.146 14.861L10.826 12l7.178-5.448v10.896z"></path>
              </svg>
            </div>
            <span className="font-label text-label-md text-on-surface">VS Code Desktop</span>
          </div>

          {/* Copilot */}
          <div className="group bg-surface-container-lowest border border-outline-variant rounded-md p-lg flex flex-col items-center justify-center gap-sm hover:bg-surface-container-low hover:border-outline transition-colors duration-state-change">
            <div className="grayscale opacity-60 group-hover:grayscale-0 group-hover:opacity-100 transition-[filter,opacity] duration-state-change">
              <svg width="32" height="32" viewBox="0 0 24 24" fill="#8B5CF6" role="img" aria-label="Copilot">
                <path d="M12 3c-2.62 0-4.88 1.54-5.91 3.77A4.5 4.5 0 0 0 2 11.2V14a3 3 0 0 0 2.34 2.93c1.64 2.4 4.46 4.07 7.66 4.07s6.02-1.67 7.66-4.07A3 3 0 0 0 22 14v-2.8a4.5 4.5 0 0 0-4.09-4.43C16.88 4.54 14.62 3 12 3Zm-3.2 8.2a1.3 1.3 0 1 1 0 2.6 1.3 1.3 0 0 1 0-2.6Zm6.4 0a1.3 1.3 0 1 1 0 2.6 1.3 1.3 0 0 1 0-2.6ZM8.2 15.8h7.6a.75.75 0 0 1 0 1.5H8.2a.75.75 0 0 1 0-1.5Z"></path>
              </svg>
            </div>
            <span className="font-label text-label-md text-on-surface">Copilot</span>
          </div>
        </div>
      </div>
    </section>
  );
}
