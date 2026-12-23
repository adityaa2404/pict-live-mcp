export const prepToolDescription =
  'Call this first for any interview preparation request, even if reports were already fetched. ' +
  'Return a source-linked preparation pack from stored PICT Live reports without crawling. ' +
  'Reuse an existing preparation pack for the same target when the user follows up for a document.';

export const prepDocumentGuidance = {
  before_writing:
    'Before writing a preparation document, ask for the next assessment date (including the year) and current preparation level in one message. Ask for the interview date if it is different. Reuse explicit answers already given. Offer Beginner, Intermediate, Advanced, Revision mode, or Not sure — assess me. For Not sure, give a short role-relevant diagnostic before assigning a level. If the user asks to skip an input, label the plan provisional. If the date is unscheduled, use an undated roadmap.',
  sections: [
    'Candidate profile, target role, and evidence coverage',
    'Reported hiring stages, rounds, and questions with source links',
    'Prioritized study topics with concrete practice and readiness checks',
    'Relevant role fundamentals, projects, and behavioral preparation',
    'A schedule tied to the assessment date or an ordered study roadmap',
    'An editable Markdown readiness checklist, sources, and assumptions',
  ],
  depth:
    'Write the applicable sections in full. Give each priority a reason, a concrete practice task, and a readiness check. Label recommended practice and general role advice clearly. Preserve each candidate report’s attribution and state coverage gaps.',
};

export const serverInstructions = [
  'For a first greeting by itself or a question about what PL MCP does, use pl-mcp-welcome if skills are available. Briefly say that PL MCP helps find candidate-reported PICT Live interviews and prepare with source links. Give one example prompt, such as “Find Comprinno interview experiences.” A greeting needs no tool call or intake question.',
  'When a message contains a concrete PICT Live request, act on that intent in the same turn, including when it starts with a greeting. Use the matching skill when available. Follow the tool routing below even when skills are unavailable.',
  prepToolDescription,
  'For a chat prep brief, use prepare-for-company when available and give the evidence-backed brief without asking for the assessment date or preparation level. Collect those inputs only after the user requests or accepts a prep document.',
  'For a prep document, use interview-prep-md when available and follow the prep result’s document outline.',
  prepDocumentGuidance.before_writing,
  'When stored prep evidence is missing, give clearly labeled general preparation without initiating or offering a refresh.',
  'For raw reports, use find-company-experiences when available and call search_experiences, then get_experience for requested full rounds and questions. Use company_overview for one company’s trends, compare_companies for comparisons, list_companies for which companies are stored, and data_status for overall coverage. Cite original interview URLs and keep outside sources out of PICT Live results.',
  'Search stored evidence first. Use request_company_refresh only after the user asks again for newer or additional reports for the same company, after seeing the available results or hearing that none matched. A first request for a company or for recent reports is a search. Never set repeated_request to true unless the user actually asked again.',
  'A queued refresh is pending. Use company_refresh_status when the user asks to check an existing refresh. After it finishes, search again for the requested company and compare dates or source URLs when the user asked for new material. If you still find no matching or newer report, say briefly that you are sorry and explain what you checked. If the crawl failed, state that you could not verify newer data. Keep any general prep advice clearly labeled.',
].join(' ');
