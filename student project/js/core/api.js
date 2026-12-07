/* ====== API CLIENT (talks to the FastAPI server) ====== */

const Api = {
  // The API lives on port 8000. If the page is opened from another server (e.g. VS Code Live Server,
  // which answers POST with 405) or from a file, talk to the API server directly.
  base: (location.protocol.startsWith('http') && !['5500', '5501', '3000'].includes(location.port)) ? '' : 'http://localhost:8000',
  tokenKey: 'sslp_api_token',

  // Each browser tab keeps its own sign-in (sessionStorage): different people can be signed in in different tabs, and closing the tab or the browser signs out.
  // Only when the person ticks "Keep me signed in on this device" is the sign-in also kept in localStorage, so that a NEW tab or a restarted browser opens signed in
  // (not for /?login, which always starts at the sign-in page). On a shared computer nothing is left behind unless that box was ticked.
  get remembered() { try { return localStorage.getItem('sslp_remember') === '1'; } catch (e) { return false; } },
  get token() {
    try {
      let t = sessionStorage.getItem(this.tokenKey);
      if (!t && !this.fresh) {
        this.fresh = true;                                                      // only a brand-new tab adopts a kept sign-in, and only once
        if (this.remembered && !new URLSearchParams(location.search).has('login') && (t = localStorage.getItem(this.tokenKey))) sessionStorage.setItem(this.tokenKey, t);
        else if (!this.remembered) localStorage.removeItem(this.tokenKey);        // a sign-in left by an older version is not reused
      }
      return t || null;
    } catch (e) { return null; }
  },
  /** remember: true / false when someone signs in (their choice); leave it out when a token is only renewed (a password change), so the choice stays. */
  setToken(t, remember) {
    try {
      this.fresh = true;
      if (remember !== undefined) remember ? localStorage.setItem('sslp_remember', '1') : localStorage.removeItem('sslp_remember');
      const mine = sessionStorage.getItem(this.tokenKey);
      if (t) {
        sessionStorage.setItem(this.tokenKey, t);
        this.remembered ? localStorage.setItem(this.tokenKey, t) : localStorage.removeItem(this.tokenKey);
        return;
      }
      sessionStorage.removeItem(this.tokenKey);
      if (mine && localStorage.getItem(this.tokenKey) === mine) localStorage.removeItem(this.tokenKey);   // other tabs keep their own sign-in
    } catch (e) {}
  },

  SESSION_GONE: ['Not authenticated', 'Invalid or expired session', 'Session is no longer valid'],   // the server's words for "sign in again" (a wrong password is a 401 too, and is not one of these)

  async request(method, path, body, retried) {
    const headers = {};
    if (this.token) headers.Authorization = 'Bearer ' + this.token;
    let payload;
    if (body instanceof FormData) payload = body;
    else if (body !== undefined) { headers['Content-Type'] = 'application/json'; payload = JSON.stringify(body); }

    let res;
    try {
      res = await fetch(this.base + path, { method, headers, body: payload });
    } catch (e) {
      throw new ApiError(0, 'Cannot reach the server. Check your connection and that the server is running.');
    }
    if (res.status === 204) return null;
    let data = null;
    try { data = await res.json(); } catch (e) { /* non-JSON body */ }
    if (!res.ok) {
      if (res.status === 401 && !retried && Api.SESSION_GONE.includes(data?.detail) && typeof Reauth !== 'undefined' && await Reauth.ask())
        return this.request(method, path, body, true);                            // signed in again over the open page: send the same request once more
      if (res.status === 401 && path !== '/api/auth/login') { Api.setToken(null); if (typeof RoleWatch !== 'undefined' && Portal.user) setTimeout(() => RoleWatch.check(), 0); }
      if (res.status === 403 && typeof RoleWatch !== 'undefined') setTimeout(() => RoleWatch.check(), 0);     // maybe a role was taken away: catch up at once
      const err = new ApiError(res.status, Api.messageFrom(data) || `Request failed (${res.status})`);
      err.data = data;                       // e.g. {errors: {question id: message}} when answers need fixing
      throw err;
    }
    return data;
  },

  // FastAPI sends either {detail: "text"} or {detail: [{loc, msg}, ...]} for validation errors.
  messageFrom(data) {
    if (!data || !data.detail) return '';
    if (typeof data.detail === 'string') return data.detail;
    const seen = new Set();                                                       // one sentence per problem, none twice
    return data.detail.map(d => Api.plainError(d)).filter(m => m && !seen.has(m) && seen.add(m)).join(' ');
  },
  FIELD_NAMES: { email: 'Email', password: 'Password', new_password: 'New password', current_password: 'Current password', name: 'Name', phone: 'Mobile number', roll_number: 'Roll number', crn: 'CRN', urn: 'URN',
    year: 'Year', branch: 'Branch', section: 'Section', subsection: 'Group', semester: 'Semester', title: 'Title', body: 'Message', reason: 'Reason', subject: 'Subject', text: 'Text', code: 'Code', note: 'Note',
    from_date: 'The first day', to_date: 'The last day', teacher_id: 'Staff ID', department: 'Department', invite_code: 'Invite code', label: 'Name', kind: 'Type', audience: 'Who it goes to' },
  /** One validation problem from the server as a plain sentence: "Email: write a real email address, like name@college.edu." */
  plainError(d) {
    const loc = (d.loc || []).filter(x => x !== 'body' && x !== 'query' && typeof x === 'string');
    const key = loc[loc.length - 1] || '';
    const field = Api.FIELD_NAMES[key] || (key ? key.replace(/_/g, ' ').replace(/^./, c => c.toUpperCase()) : 'This');
    const c = d.ctx || {}, msg = String(d.msg || '').replace(/^Value error, /, '');
    let what;
    if (d.type === 'missing') what = 'is required';
    else if (d.type === 'string_too_short') what = c.min_length === 1 ? 'cannot be empty' : `needs at least ${c.min_length} characters`;
    else if (d.type === 'string_too_long') what = `can have at most ${c.max_length} characters`;
    else if (d.type === 'too_short') what = `needs at least ${c.min_length} item${c.min_length === 1 ? '' : 's'}`;
    else if (d.type === 'too_long') what = `can have at most ${c.max_length} item${c.max_length === 1 ? '' : 's'}`;
    else if (d.type === 'int_from_float') what = 'must be a whole number (no decimals)';
    else if (/int_|float_|decimal_/.test(d.type || '')) what = 'must be a number';
    else if (d.type === 'greater_than_equal' || d.type === 'greater_than') what = `must be ${c.ge ?? c.gt} or more`;
    else if (d.type === 'less_than_equal' || d.type === 'less_than') what = `must be ${c.le ?? c.lt} or less`;
    else if (d.type === 'string_pattern_mismatch') what = c.pattern === '\\S' ? 'cannot be only spaces' : 'is not in the expected format';
    else if (d.type === 'bool_parsing' || d.type === 'bool_type') what = 'must be yes or no';
    else if (d.type === 'literal_error' || d.type === 'enum') what = 'is not one of the allowed choices';
    else if (/email/i.test(msg)) what = 'does not look like an email address (it should be like name@college.edu)';
    else if (/^(string|dict|list|model|json)_/.test(d.type || '') || /should be a valid|Input should/.test(msg)) what = 'is not filled in correctly';
    else what = msg.replace(/^[a-z]/, ch => ch.toLowerCase()).replace(/\.$/, '');
    return `${field} ${what}.`;
  },

  get: p => Api.request('GET', p),
  post: (p, b) => Api.request('POST', p, b ?? {}),
  put: (p, b) => Api.request('PUT', p, b ?? {}),
  del: p => Api.request('DELETE', p),
};

class ApiError extends Error {
  constructor(status, message) { super(message); this.status = status; }
}

function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}
