/** Empty in dev (Next rewrites). native/build.ps1 sets the installed app's backend address. */
export const API_BASE =
  process.env.NODE_ENV === 'development'
    ? ''
    : (process.env.NEXT_PUBLIC_API_BASE ?? 'http://127.0.0.1:10934');

const BASE = `${API_BASE}/api`;

interface LibraryItem {
  id: string;
  name: string;
  type: string;
  itemCount: number;
  lastScanStatus?: string;
}

/** Channel, programme or recording; which fields are set depends on the kind. */
interface LiveTvItem {
  Id: string;
  Name: string;
  Number?: string;
  ChannelName?: string;
  StartTime?: string;
  StartDate?: string;
  Channel?: string;
  Status?: string;
}

interface JellyfinUser {
  Id: string;
  Name: string;
  LastActivityDate?: string;
  Policy?: { IsAdministrator?: boolean };
}

interface MediaItem {
  Id: string;
  Name: string;
  Type: string;
  ProductionYear?: number;
  CommunityRating?: number;
  RunTimeTicks?: number;
}

interface Session {
  Id: string;
  UserName: string;
  Client: string;
  DeviceName: string;
  NowPlayingItem?: MediaItem;
  PlayState: {
    PositionTicks?: number;
    CanSeek: boolean;
    IsPaused: boolean;
    IsMuted: boolean;
    VolumeLevel: number;
    PlayMethod: string;
  };
}

interface PluginInfo {
  Name: string;
  Version: string;
  Description: string;
  Id: string;
}

interface PluginCatalogEntry extends PluginInfo {
  Category: string;
  IsPremium: boolean;
  TargetAbi: string;
}

interface SystemInfo {
  Version: string;
  OperatingSystem: string;
  Id: string;
  ServerName: string;
}

async function fetchAPI(path: string, options?: RequestInit) {
  const res = await fetch(`${BASE}${path}`, options);
  if (!res.ok) {
    const text = await res.text();
    let message = text || `API error: ${res.status}`;
    try {
      const { detail } = JSON.parse(text);
      if (typeof detail === 'string' && detail) message = detail;
    } catch {
      // not JSON: show the text as it is
    }
    throw new Error(message);
  }
  const json = await res.json();
  if (
    json &&
    typeof json === 'object' &&
    !Array.isArray(json) &&
    'success' in json &&
    'data' in json
  ) {
    return json.data;
  }
  return json;
}

export function errorText(err: unknown, fallback: string): string {
  return err instanceof Error && err.message ? err.message : fallback;
}

function asItemArray<T>(data: unknown): T[] {
  if (Array.isArray(data)) {
    return data;
  }
  if (data && typeof data === 'object' && 'Items' in data) {
    const items = (data as { Items?: T[] }).Items;
    return Array.isArray(items) ? items : [];
  }
  return [];
}

export async function fetchSystemInfo(): Promise<SystemInfo> {
  return fetchAPI('/server/info');
}

export async function fetchLibraries(): Promise<LibraryItem[]> {
  return fetchAPI('/libraries') || [];
}

export async function fetchLibraryItems(libraryId: string): Promise<MediaItem[]> {
  return fetchAPI(`/libraries/${libraryId}/items`) || [];
}

export async function fetchMedia(
  type: string,
  params?: Record<string, string>,
): Promise<{ Items: MediaItem[]; TotalRecordCount: number }> {
  const query = new URLSearchParams(params).toString();
  return fetchAPI(`/media/${type}${query ? `?${query}` : ''}`);
}

export async function fetchSearch(query: string): Promise<MediaItem[]> {
  return fetchAPI(`/search?query=${encodeURIComponent(query)}`) || [];
}

export async function fetchSessions(): Promise<Session[]> {
  return fetchAPI('/playback/sessions') || [];
}

export async function sendPlaybackCommand(
  sessionId: string,
  command: string,
  seekPositionTicks?: number,
) {
  return fetchAPI(`/sessions/${sessionId}/command`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      command,
      ...(seekPositionTicks ? { seekPositionTicks } : {}),
    }),
  });
}

export async function fetchPlugins(): Promise<PluginInfo[]> {
  return fetchAPI('/plugins') || [];
}

export async function fetchPluginCatalog(): Promise<PluginCatalogEntry[]> {
  return fetchAPI('/plugins/catalog') || [];
}

export async function togglePlugin(pluginId: string, enabled: boolean) {
  return fetchAPI(`/plugins/${pluginId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ enabled }),
  });
}

export async function installPlugin(pluginId: string) {
  return fetchAPI(`/plugins/${pluginId}/install`, { method: 'POST' });
}

export async function fetchLiveTvChannels() {
  return asItemArray<LiveTvItem>(await fetchAPI('/livetv/channels'));
}

export async function fetchEpgGuide() {
  return asItemArray<LiveTvItem>(await fetchAPI('/livetv/guide'));
}

export async function fetchRecordings() {
  return asItemArray<LiveTvItem>(await fetchAPI('/livetv/recordings'));
}

export async function fetchUsers(): Promise<JellyfinUser[]> {
  return fetchAPI('/users') || [];
}

export async function createUser(userData: Record<string, unknown>) {
  return fetchAPI('/users/create', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(userData),
  });
}

export async function updateUser(userId: string, userData: Record<string, unknown>) {
  return fetchAPI(`/users/${userId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(userData),
  });
}

export async function deleteUser(userId: string) {
  return fetchAPI(`/users/${userId}`, { method: 'DELETE' });
}

/** Form field -> name in the backend's .env file. */
const SETTING_NAMES: Record<string, string> = {
  jellyfinUrl: 'JELLYFIN_URL',
  apiKey: 'JELLYFIN_API_KEY',
  llmProvider: 'LLM_PROVIDER',
  llmApiKey: 'LLM_API_KEY',
  llmModel: 'LLM_MODEL',
  ragChunkSize: 'RAG_CHUNK_SIZE',
  ragChunkOverlap: 'RAG_CHUNK_OVERLAP',
};

export async function fetchSettings(): Promise<Record<string, string>> {
  const saved = (await fetchAPI('/settings/')) as Record<string, string>;
  const form: Record<string, string> = {};
  for (const [field, name] of Object.entries(SETTING_NAMES)) {
    if (!saved[name]) continue;
    // The backend sends keys shortened. Filling them in would save the short form as the key.
    if (name.endsWith('_KEY')) form[`${field}Saved`] = 'yes';
    else form[field] = saved[name];
  }
  return form;
}

export async function updateSettings(settings: Record<string, string>) {
  const body: Record<string, string> = {};
  for (const [field, name] of Object.entries(SETTING_NAMES)) {
    if (settings[field]) body[name] = settings[field];
  }
  return fetchAPI('/settings/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
}

export async function fetchRagStatus() {
  return fetchAPI('/rag/status');
}

export async function syncRag() {
  return fetchAPI('/rag/sync', { method: 'POST' });
}

export async function searchRag(query: string) {
  return fetchAPI(`/rag/search?query=${encodeURIComponent(query)}`);
}

export async function fetchChatModels(): Promise<{ id: string }[]> {
  return fetchAPI('/llm/models');
}

export async function sendChatMessage(
  messages: { role: string; content: string }[],
  model: string,
): Promise<string> {
  const data = await fetchAPI('/llm/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      model,
      messages: messages.map(({ role, content }) => ({ role, content })),
    }),
  });
  return data.message.content;
}

export async function fetchHelpTopics() {
  return fetchAPI('/help/topics') || [];
}

export async function fetchRecentActivity(): Promise<
  { id: string; type: string; title: string; timestamp: string }[]
> {
  return fetchAPI('/activity/recent') || [];
}

export async function runScan() {
  return fetchAPI('/libraries/scan', { method: 'POST' });
}

export async function refreshMetadata() {
  return fetchAPI('/libraries/refresh-metadata', { method: 'POST' });
}

export { fetchAPI };
export type { JellyfinUser, LibraryItem, LiveTvItem, MediaItem, Session, PluginInfo, SystemInfo };
