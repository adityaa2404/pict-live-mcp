const DEFAULT_SUPABASE_URL = 'https://lavdkvurxelpbwpjyuht.supabase.co';

export const supabaseUrl = (import.meta.env.VITE_SUPABASE_URL?.trim() || DEFAULT_SUPABASE_URL).replace(/\/+$/, '');
export const mcpEndpoint = supabaseUrl + '/functions/v1/pict-live-mcp';
