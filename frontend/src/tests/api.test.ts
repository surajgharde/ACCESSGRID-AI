import { afterEach, expect, it, vi } from 'vitest';
import { apiFetch } from '@/services/api';

afterEach(() => vi.unstubAllGlobals());

it('rejects an HTML fallback returned by a misconfigured API proxy', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('<html>app</html>', {
    headers: { 'Content-Type': 'text/html' },
  })));
  await expect(apiFetch('/issues')).rejects.toMatchObject({ code: 'INVALID_RESPONSE' });
});
