import { McpServer } from '@modelcontextprotocol/server';
import { memorySkillFiles, SkillsExtension } from '@modelcontextprotocol/server/ext/skills';
import type { SupabaseClient } from '@supabase/supabase-js';
import type { CompanyRefresh } from './company-refresh.ts';
import { serverInstructions } from './server-instructions.ts';
import { skillFiles } from './skills.generated.ts';
import { registerPictTools } from './tools.ts';

const skills = await SkillsExtension.load(memorySkillFiles(skillFiles), { strict: true });

export function createPictServer(database: SupabaseClient, refresh: CompanyRefresh): McpServer {
  const server = new McpServer(
    { name: 'PL MCP', version: '1.3.0' },
    { instructions: serverInstructions },
  );
  skills.attach(server);
  registerPictTools(server, database, refresh);
  return server;
}
