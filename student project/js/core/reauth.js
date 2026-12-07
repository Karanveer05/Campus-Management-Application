/* ====== RE-SIGN-IN: the session ran out while the person was working (writing a notice, answering a quiz, grading).
   Instead of signing them out and losing what they typed, ask for the password over the open page, then send the request again.
   It has its own layer above any open form, so the form and its text stay exactly as they were. */

const Reauth = {
  pending: null,

  /** Resolves true once the same person has signed in again, false if they chose to sign out (or it cannot be offered). */
  ask() {
    if (this.pending) return this.pending;                                       // several requests failed at once: one prompt for all of them
    if (typeof Portal === 'undefined' || !Portal.user || !Portal.user.email) return Promise.resolve(false);
    this.pending = new Promise(resolve => this.show(resolve)).finally(() => { this.pending = null; });
    return this.pending;
  },

  show(resolve) {
    const box = document.createElement('div');
    box.className = 'modal-container'; box.id = 'reauth'; box.style.zIndex = 9500;
    box.innerHTML = `<div class="modal-backdrop"></div>
      <div class="modal-box" role="dialog" aria-modal="true" aria-labelledby="ra-title" style="max-width:420px">
        <h3 id="ra-title">Please sign in again</h3>
        <p class="muted">Your session ran out. Nothing on this page is lost: sign in and it carries on where you were.</p>
        <form id="ra-form" autocomplete="on">
          <div class="form-group"><label>Account</label><input class="form-control" value="${esc(Portal.user.email)}" readonly autocomplete="username"></div>
          <div class="form-group" id="ra-pw-row"><label for="ra-pw">Password</label><input class="form-control" type="password" id="ra-pw" autocomplete="current-password" required></div>
          <div class="form-group hidden" id="ra-code-row"><label for="ra-code">Code</label><input class="form-control" id="ra-code" inputmode="numeric" maxlength="6" autocomplete="one-time-code"><small class="muted" id="ra-code-note"></small></div>
          <p class="portal-error" id="ra-err" role="alert"></p>
          <div class="modal-actions"><button type="button" class="btn btn-secondary" id="ra-out">Sign out</button><button type="submit" class="btn btn-primary" id="ra-go">Sign in and continue</button></div>
        </form>
      </div>`;
    document.body.appendChild(box);
    const $ = id => box.querySelector('#' + id);
    let challenge = null;
    const finish = ok => { box.remove(); resolve(ok); };
    $('ra-pw').focus();
    $('ra-out').onclick = () => finish(false);
    $('ra-form').onsubmit = async e => {
      e.preventDefault();
      const btn = $('ra-go'); $('ra-err').textContent = ''; btn.disabled = true;
      try {
        // straight to the server, not through Api.request: a wrong password here must not start another prompt
        const call = (path, body) => fetch(Api.base + path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
          .then(async r => { const d = await r.json().catch(() => null); if (!r.ok) throw new ApiError(r.status, Api.messageFrom(d) || `Request failed (${r.status})`); return d; });
        let res = challenge ? await call('/api/auth/login/verify', { challenge, code: $('ra-code').value.trim() })
          : await call('/api/auth/login', { email: Portal.user.email, password: $('ra-pw').value });
        if (res.two_step) {                                                       // two-step sign-in: the code, then done
          challenge = res.challenge;
          $('ra-pw-row').classList.add('hidden'); $('ra-code-row').classList.remove('hidden');
          $('ra-code-note').textContent = res.message || ''; $('ra-code').focus();
          return;
        }
        Api.setToken(res.access_token);                                           // the "keep me signed in" choice stays as it was
        if (typeof RoleWatch !== 'undefined') RoleWatch.over = false;
        finish(true);
      } catch (err) {
        $('ra-err').textContent = err.status === 0 || err instanceof TypeError ? 'Cannot reach the server. Check your connection and try again.' : err.message;
      } finally { btn.disabled = false; }
    };
  },
};
