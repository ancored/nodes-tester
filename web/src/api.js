import { ref, reactive } from 'vue'
import { t } from './i18n.js'
const KEY = 'nt_admin_token'
function stored() { try { return localStorage.getItem(KEY) || '' } catch { return '' } }
const token = ref(stored())
export const auth = reactive({ verified: false, checking: false, error: '', capabilities: {}, epoch: 0, dirty: false })
export function useAdminToken() { return token }
export function getToken() { return token.value }
export function setToken(t) { token.value = t || ''; auth.verified = false; auth.epoch++ }
export function logout() { setToken(''); auth.error = ''; try { localStorage.removeItem(KEY) } catch {} }
export function requestLogout() {
  if (auth.dirty && !window.confirm(t('There are unsaved settings. Log out and discard them?'))) return
  logout()
}
async function request(method, path, body, headers = {}, opts = {}) {
  const current = getToken(), reqHeaders = { ...headers }
  if (current) reqHeaders['X-Admin-Token'] = current
  if (body !== undefined) reqHeaders['Content-Type'] = 'application/json'
  const controller = new AbortController()
  let timedOut = false
  const timeout = setTimeout(() => { timedOut = true; controller.abort() }, opts.timeout ?? 12000)
  const onAbort = () => controller.abort()
  if (opts.signal) {
    if (opts.signal.aborted) controller.abort()
    else opts.signal.addEventListener('abort', onAbort, { once: true })
  }
  try {
    const resp = await fetch('/api' + path, { method, headers: reqHeaders, cache: 'no-store', signal: controller.signal,
      body: body !== undefined ? JSON.stringify(body) : undefined })
    let data
    try { data = await resp.json() } catch (e) {
      if (e.name === 'AbortError' || e instanceof TypeError) throw e
      throw new Error(t('Unrecognised server response'))
    }
    if (!resp.ok) {
      if (resp.status === 401 && current === getToken()) auth.verified = false
      const err = new Error(data.error || 'HTTP ' + resp.status); err.status = resp.status; throw err
    }
    return data
  } catch (e) {
    if (e.name === 'AbortError') {
      if (timedOut) throw new Error(t('The server did not respond within 12 seconds. Refresh the data.'))
      throw e
    }
    if (e instanceof TypeError) throw new Error(t('No connection to the admin server. Check the network and refresh the data.'))
    throw e
  } finally {
    clearTimeout(timeout)
    opts.signal?.removeEventListener('abort', onAbort)
  }
}
export const api = { get: (p, opts) => request('GET', p, undefined, {}, opts),
  post: (p,b,h) => request('POST',p,b ?? {},h),
  put: (p,b,h) => request('PUT',p,b ?? {},h), del: (p,h) => request('DELETE',p,undefined,h) }
export async function login(t, remember = false) {
  setToken(t.trim()); const epoch = auth.epoch; auth.checking = true; auth.error = ''
  try {
    const session = await api.get('/session')
    if (epoch !== auth.epoch) return
    auth.capabilities = session.capabilities; auth.verified = true
    try { remember ? localStorage.setItem(KEY,getToken()) : localStorage.removeItem(KEY) } catch {}
  } catch (e) {
    if (epoch !== auth.epoch) return
    // Only a rejected token is discarded; a timeout or server error keeps the remembered one.
    if (e.status === 401) logout()
    auth.error = e.message
  }
  finally { auth.checking = false }
}
export async function initSession() {
  try { auth.capabilities = await api.get('/capabilities') } catch(e) { auth.error = e.message }
  if (getToken()) await retrySession()
}
// Re-check a kept token after a transient failure without resetting the snapshot.
export async function retrySession() {
  if (!getToken() || auth.verified || auth.checking) return
  const epoch = auth.epoch; auth.checking = true
  try {
    const session = await api.get('/session')
    if (epoch !== auth.epoch) return
    auth.capabilities = session.capabilities; auth.verified = true; auth.error = ''
  } catch (e) {
    if (epoch !== auth.epoch) return
    if (e.status === 401) logout()
    auth.error = e.message
  } finally { auth.checking = false }
}
export function can(action) { return auth.verified && !!auth.capabilities[action] }
