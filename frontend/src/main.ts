import { setupCollections, actionMenu, button } from './collections'
import { supabase } from './supabase'
import type { Session } from '@supabase/supabase-js'

type Player = {
  name: string
  club: string
  position: string
  value: number
  id?: string
}

// Illustrative season-end records for the local catalog.
const catalog: Player[] = [
  {
    name: 'Arda Güler',
    club: 'Real Madrid',
    position: 'Midfielder',
    value: 45000000,
  },
  {
    name: 'Jude Bellingham',
    club: 'Real Madrid',
    position: 'Midfielder',
    value: 180000000,
  },
  {
    name: 'Lamine Yamal',
    club: 'Barcelona',
    position: 'Forward',
    value: 180000000,
  },
  {
    name: 'Mohamed Salah',
    club: 'Liverpool',
    position: 'Forward',
    value: 55000000,
  },
  {
    name: 'Achraf Hakimi',
    club: 'Paris Saint-Germain',
    position: 'Defender',
    value: 80000000,
  },
  {
    name: 'Gianluigi Donnarumma',
    club: 'Paris Saint-Germain',
    position: 'Goalkeeper',
    value: 40000000,
  },
]
const money = new Intl.NumberFormat('en-IE', {
  style: 'currency',
  currency: 'EUR',
  maximumFractionDigits: 2,
})
const dateFormat = new Intl.DateTimeFormat('en-GB', {
  dateStyle: 'medium',
  timeZone: 'UTC',
})

function field(name: string, label: string, type = 'text', bounds = '') {
  return `<label><span>${label}</span><input name="${name}" type="${type}" ${bounds}></label>`
}
function stat(name: string, label: string) {
  return field(name, label, 'number', 'min="0" step="1"')
}
const tool = document.querySelector<HTMLElement>('#tool')!
tool.innerHTML = `
  <div class="tabs" role="group" aria-label="Player data source">
    <button type="button" aria-controls="lookup" aria-pressed="true">Player catalog</button>
    <button type="button" aria-controls="manual" aria-pressed="false">Enter own data</button>
  </div>
  <section id="lookup"><label>Search by player name<input id="query" type="search" autocomplete="off" placeholder="Search players"></label>
  <p class="note sample-note">Sample catalog · Illustrative season-end values</p>
  <p class="note search-status" role="status"></p><div class="results"></div></section>
  <form id="manual" hidden>
    <p class="note">The model estimates the market value about six months after the snapshot date. Fields you leave empty are filled from typical values.</p>
    <fieldset><legend>Player profile</legend><div class="form-grid">
    ${field('player', 'Player name')}${field('club_name', 'Club')}${field('competition', 'Competition')}
    <label><span>Position</span><select name="position"><option value="">Select position</option><option>Goalkeeper</option><option>Defence</option><option>Midfield</option><option>Attack</option></select></label>
    ${field('age', 'Age', 'number', 'min="1" max="100"')}${field('nationality', 'Nationality')}
    </div></fieldset>
    <fieldset><legend>Season statistics</legend><div class="form-grid">
    ${stat('appearances', 'Appearances')}${stat('minutes_played', 'Minutes played')}${stat('goals', 'Goals')}${stat('assists', 'Assists')}${stat('yellow_cards', 'Yellow cards')}${stat('red_cards', 'Red cards')}
    </div></fieldset>
    <fieldset><legend>Season-end valuation</legend><div class="form-grid">
    ${field('date', 'Snapshot date', 'date', 'required max="9999-06-30"')}${field('value', 'Last market value (€)', 'number', 'required min="0" step="any"')}${field('previous_market_value', 'Previous market value (€)', 'number', 'min="0" step="any"')}
    </div></fieldset>
  </form>
  <div class="snapshot" aria-live="polite" hidden><span class="note">Last known market value</span>
  <div class="value"></div><strong class="player-name"></strong><p class="note dates"></p></div>
  <button type="button" class="cta generate">Generate forecast <b aria-hidden="true">↗</b></button>`

const lookup = tool.querySelector<HTMLElement>('#lookup')!
const manual = tool.querySelector<HTMLFormElement>('#manual')!
const query = tool.querySelector<HTMLInputElement>('#query')!
const results = tool.querySelector<HTMLElement>('.results')!
const sampleNote = tool.querySelector<HTMLElement>('.sample-note')!
const searchStatus = tool.querySelector<HTMLElement>('.search-status')!
const snapshot = tool.querySelector<HTMLElement>('.snapshot')!
const sourceButtons = tool.querySelectorAll<HTMLButtonElement>('.tabs button')
let selected: Player | undefined
let currentSession: Session | null = null
let searchVersion = 0
let forecastInputVersion = 0
let forecastPending = false
let displayedId: string | undefined
const generate = tool.querySelector<HTMLButtonElement>('.generate')!
const message = document.createElement('p')
message.className = 'note'
message.setAttribute('role', 'status')
generate.before(message)

function updateForecastState() {
  snapshot.hidden = !displayedId
  generate.disabled = forecastPending || !snapshot.hidden
}

function updateSnapshot() {
  displayedId = undefined
  forecastInputVersion++
  updateForecastState()
  message.textContent = ''
}

function setSource(custom: boolean) {
  lookup.hidden = custom
  manual.hidden = !custom
  sourceButtons.forEach((button, index) =>
    button.setAttribute('aria-pressed', String(index === Number(custom))),
  )
  updateSnapshot()
}
function normalize(value: string) {
  return value
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .trim()
}
function clearSearch() {
  searchStatus.textContent = ''
  results.replaceChildren()
  return ++searchVersion
}
function selectPlayer(player: Player) {
  clearSearch()
  selected = player
  query.value = player.name
  setSource(false)
  query.focus()
}

function openRecord(player: Player) {
  selectPlayer(player)
  document.getElementById('workspace')!.scrollIntoView({ block: 'start' })
}

for (const link of document.querySelectorAll<HTMLButtonElement>(
  '[data-player]',
)) {
  const player = catalog.find(
    (candidate) => candidate.name === link.dataset.player,
  )
  if (player) link.addEventListener('click', () => openRecord(player))
}

async function showPlayers() {
  const version = clearSearch()
  const term = query.value.trim()
  if (currentSession) {
    if (!term) return
    searchStatus.textContent = 'Searching players…'
    try {
      const response = await fetch(`/api/players?q=${encodeURIComponent(term)}`, { headers: { Authorization: `Bearer ${currentSession.access_token}` } })
      if (!response.ok) throw new Error()
      const players: { player_id: string; player_name: string; snapshot_details: Record<string, string> }[] = await response.json()
      if (version !== searchVersion) return
      if (selected && !selected.id) {
        const match = players.find((player) => player.player_name === selected?.name)
        if (match) selected.id = match.player_id
      }
      const matches = document.createDocumentFragment()
      for (const player of players) {
        const button = document.createElement('button')
        button.type = 'button'
        const detail = document.createElement('small')
        detail.textContent = [player.snapshot_details.club_name, player.snapshot_details.position].filter(Boolean).join(' · ')
        button.append(player.player_name, detail)
        button.addEventListener('click', () => selectPlayer({ id: player.player_id, name: player.player_name, club: '', position: '', value: 0 }))
        matches.append(button)
      }
      results.append(matches)
      searchStatus.textContent = players.length ? '' : 'No matching players found.'
    } catch {
      if (version === searchVersion) searchStatus.textContent = 'Could not search players. Please try again.'
    }
    return
  }
  const matches = catalog.filter((player) =>
    normalize(player.name).includes(normalize(term)),
  )
  for (const player of matches) {
    const button = document.createElement('button')
    const detail = document.createElement('small')
    detail.textContent = player.club + ' · ' + player.position
    button.append(player.name, detail)
    button.addEventListener('click', () => selectPlayer(player))
    results.append(button)
  }
  if (!matches.length) {
    const button = document.createElement('button')
    button.textContent = 'No matching player. Enter your own data →'
    button.addEventListener('click', () => {
      const name = manual.elements.namedItem('player') as HTMLInputElement
      if (!name.value) name.value = query.value
      setSource(true)
      name.focus()
    })
    results.append(button)
  }
}
query.addEventListener('input', () => {
  selected = undefined
  updateSnapshot()
  showPlayers()
})
sourceButtons.forEach((button, index) =>
  button.addEventListener('click', () => {
    if (button.getAttribute('aria-pressed') !== 'true') setSource(index === 1)
  }),
)
manual.addEventListener('input', updateSnapshot)
manual.addEventListener('submit', (event) => event.preventDefault())
showPlayers()

const dialog = document.querySelector('dialog')!
const draftKey = 'scoutx-forecast-draft'
function resetForecast() {
  clearSearch()
  selected = undefined
  query.value = ''
  manual.reset()
  setSource(false)
}
for (const trigger of document.querySelectorAll('button[data-auth]')) {
  trigger.addEventListener('click', () => {
    sessionStorage.removeItem(draftKey)
    resetForecast()
    dialog.showModal()
  })
}
generate.addEventListener('click', async () => {
  if (generate.disabled || (!manual.hidden && !manual.reportValidity())) return
  if (!currentSession) {
    sessionStorage.setItem(draftKey, JSON.stringify({ query: query.value, selected, custom: !manual.hidden, fields: Object.fromEntries(new FormData(manual)) }))
    dialog.showModal()
    return
  }
  const fields = Object.fromEntries(new FormData(manual))
  const details: Record<string, string | number> = {}
  for (const input of manual.querySelectorAll<HTMLInputElement | HTMLSelectElement>('input, select')) {
    if (['player', 'date', 'value'].includes(input.name) || !input.value.trim()) continue
    details[input.name] = input.type === 'number' ? Number(input.value) : input.value.trim()
  }
  if (manual.hidden && !selected?.id) {
    message.textContent = 'Select a player from the catalog to generate a forecast.'
    return
  }
  const owner = currentSession.user.id
  const payload = manual.hidden ? { player_id: selected?.id } : {
    source: 'manual', player_name: String(fields.player).trim() || null,
    snapshot_date: fields.date, snapshot_value_eur: Number(fields.value), snapshot_details: details,
  }
  const inputVersion = forecastInputVersion
  forecastPending = true
  updateForecastState()
  message.textContent = 'Generating forecast…'
  try {
    const submit = (token: string) => fetch('/api/predictions', {
      method: 'POST',
      headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
    const token = currentSession.access_token
    let response = await submit(token)
    if (response.status === 401 && supabase) {
      if (inputVersion !== forecastInputVersion || currentSession?.user.id !== owner) return
      const session = currentSession.access_token !== token
        ? currentSession
        : (await supabase.auth.refreshSession()).data.session
      if (!currentSession && !session) {
        restoreNotice.textContent = 'Your session ended. Sign in again to generate a forecast.'
      }
      if (inputVersion !== forecastInputVersion || currentSession?.user.id !== owner) return
      if (session?.user.id === owner && session.access_token !== token) {
        response = await submit(session.access_token)
      }
    }
    if (response.status === 401) {
      if (inputVersion === forecastInputVersion) {
        message.textContent = 'ScoutX could not verify your session. Sign out and sign in again.'
      }
      return
    }
    if (!response.ok) throw new Error()
    const forecast: Forecast = await response.json()
    if (currentSession?.user.id !== owner) return
    void loadHistory(true)
    if (inputVersion !== forecastInputVersion) return
    renderForecast(snapshot, forecast)
    displayedId = forecast.id
    message.textContent = ''
  } catch {
    if (inputVersion === forecastInputVersion) {
      message.textContent = 'Could not generate the forecast. Please try again.'
    }
  } finally {
    forecastPending = false
    updateForecastState()
  }
})
dialog.querySelector('.close')!.addEventListener('click', () => dialog.close())
dialog.addEventListener('click', (event) => {
  if (event.target !== dialog) return
  const box = dialog.getBoundingClientRect()
  if (
    event.clientX < box.left ||
    event.clientX > box.right ||
    event.clientY < box.top ||
    event.clientY > box.bottom
  )
    dialog.close()
})


const shell = document.querySelector<HTMLElement>('#app-shell')!
const landing = [document.querySelector<HTMLElement>('body > header')!, document.querySelector<HTMLElement>('body > main')!, document.querySelector<HTMLElement>('body > footer')!]
const authForm = document.querySelector<HTMLFormElement>('#auth-form')!
const authMessage = document.querySelector<HTMLElement>('#auth-message')!
const authSwitch = document.querySelector<HTMLButtonElement>('#auth-switch')!
const authSubmit = authForm.querySelector<HTMLButtonElement>('[type=submit]')!
const restoreNotice = document.querySelector<HTMLElement>('#restore-notice')!
const apiSessionNotice = document.querySelector<HTMLElement>('#api-session-notice')!
const accountActionsToggle = document.querySelector<HTMLButtonElement>('#account-actions-toggle')!
const accountActions = document.querySelector<HTMLElement>('#account-actions')!
let signingUp = false
let checkedToken: string | undefined
let sessionCheck: AbortController | undefined

async function checkApiSession(session: Session, signal: AbortSignal) {
  let message = ''
  try {
    const response = await fetch('/api/session', {
      headers: { Authorization: `Bearer ${session.access_token}` },
      cache: 'no-store',
      redirect: 'error',
      signal,
    })
    if (response.status === 401 || response.status === 403) {
      message = 'ScoutX could not verify your session. Sign out and sign in again.'
    } else if (!response.ok || (await response.json()).account_id !== session.user.id) {
      message = 'ScoutX could not check your session. Refresh the page to try again.'
    }
  } catch {
    message = 'ScoutX could not check your session. Refresh the page to try again.'
  }
  if (!signal.aborted) apiSessionNotice.textContent = message
}

function renderSession(session: Session | null) {
  const wasSignedIn = !!currentSession
  const ownerChanged = currentSession?.user.id !== session?.user.id
  currentSession = session
  if (ownerChanged) {
    collections.reset()
    resetForecast()
    void loadHistory(true)
    void openDetails()
  }
  shell.hidden = !session
  sampleNote.hidden = !!session
  landing.forEach((element) => { element.hidden = !!session })
  if (session) {
    if (!wasSignedIn) {
      const draft = sessionStorage.getItem(draftKey)
      resetForecast()
      if (draft) {
        try {
          const saved = JSON.parse(draft) as { query: string; selected?: Player; custom: boolean; fields: Record<string, string> }
          query.value = saved.query
          selected = saved.selected
          for (const [name, value] of Object.entries(saved.fields)) {
            const legacyNames: Record<string, string> = { club: 'club_name', minutes: 'minutes_played', yellow: 'yellow_cards', red: 'red_cards' }
            const input = manual.elements.namedItem(legacyNames[name] ?? name) as HTMLInputElement | HTMLSelectElement | null
            if (input) input.value = value
          }
          setSource(saved.custom)
        } catch { resetForecast() }
        sessionStorage.removeItem(draftKey)
      }
      void showPlayers()
    }
    shell.querySelector('.workspace-forecast')!.append(tool)
    restoreNotice.textContent = ''
    shell.querySelector('.account-email')!.textContent = session.user.email ?? 'Account'
    shell.querySelector('.avatar')!.textContent = (session.user.email ?? 'A').slice(0, 1).toUpperCase()
    if (dialog.open) dialog.close()
  } else {
    document.querySelector('.forecast-sheet')!.append(tool)
    if (wasSignedIn) { resetForecast(); void showPlayers() }
    setAccountActionsOpen(false)
  }
  if (session?.access_token === checkedToken) return
  checkedToken = session?.access_token
  sessionCheck?.abort()
  apiSessionNotice.textContent = ''
  if (session) {
    sessionCheck = new AbortController()
    void checkApiSession(session, sessionCheck.signal)
  }
}
authSwitch.addEventListener('click', () => {
  signingUp = !signingUp
  document.querySelector('#auth-title')!.textContent = signingUp ? 'Create your account' : 'Sign in to ScoutX'
  authSubmit.textContent = signingUp ? 'Sign up' : 'Sign in'
  authSwitch.textContent = signingUp ? 'Already have an account? Sign in' : 'Create account'
  authForm.querySelector<HTMLInputElement>('[name=password]')!.autocomplete = signingUp ? 'new-password' : 'current-password'
  authMessage.textContent = ''
})
authForm.addEventListener('submit', async (event) => {
  event.preventDefault()
  if (authSubmit.disabled) return
  if (!supabase) { authMessage.textContent = 'Sign-in is unavailable. Configure Supabase in the frontend environment.'; return }
  const data = new FormData(authForm)
  const credentials = { email: String(data.get('email')).trim(), password: String(data.get('password')) }
  authSubmit.disabled = true
  authSwitch.disabled = true
  authMessage.textContent = 'Please wait?'
  try {
    const result = signingUp ? await supabase.auth.signUp(credentials) : await supabase.auth.signInWithPassword(credentials)
    if (result.error) {
      const { code, message } = result.error
      if (signingUp && code === 'email_address_not_authorized') {
        authMessage.textContent = 'ScoutX can’t send a confirmation email to this address yet. Contact the ScoutX team for help signing up.'
      } else if (signingUp && code === 'email_address_invalid') {
        authMessage.textContent = 'This email address was rejected. Check the full address for typos and try again.'
      } else if (signingUp && code === 'over_email_send_rate_limit') {
        authMessage.textContent = 'ScoutX has reached its email sending limit. Please try signing up again later.'
      } else {
        authMessage.textContent = message
      }
    }
    else if (!result.data.session) authMessage.textContent = 'Check your email to confirm your account, then sign in.'
    else authMessage.textContent = ''
  } catch { authMessage.textContent = 'Could not reach the authentication service. Please try again.' }
  finally {
    authSubmit.disabled = false
    authSwitch.disabled = false
  }
})
function setAccountActionsOpen(open: boolean) {
  accountActions.hidden = !open
  accountActionsToggle.setAttribute('aria-expanded', String(open))
}

accountActionsToggle.addEventListener('click', () => setAccountActionsOpen(accountActions.hasAttribute('hidden')))
document.addEventListener('click', (event) => {
  if (accountActions.hidden) return
  if (event.composedPath().includes(accountActionsToggle) ||
      event.composedPath().includes(accountActions)) return
  setAccountActionsOpen(false)
})
document.addEventListener('keydown', (event) => {
  if (event.key !== 'Escape' || accountActions.hidden) return
  setAccountActionsOpen(false)
  accountActionsToggle.focus()
})
document.querySelector('#sign-out')!.addEventListener('click', async () => {
  if (!supabase) return
  const { error } = await supabase.auth.signOut()
  if (error) { authMessage.textContent = `Could not sign out: ${error.message}`; dialog.showModal() }
})
const toggle = document.querySelector<HTMLButtonElement>('.sidebar-toggle')!
toggle.setAttribute('aria-controls', 'workspace-sidebar')
shell.querySelector('.sidebar')!.id = 'workspace-sidebar'
const sidebar = shell.querySelector<HTMLElement>('.sidebar')!
const mobileSidebar = window.matchMedia('(max-width: 740px)')
function updateSidebarAccess() {
  sidebar.inert = mobileSidebar.matches && !shell.classList.contains('sidebar-open')
}
mobileSidebar.addEventListener('change', updateSidebarAccess)
updateSidebarAccess()
toggle.addEventListener('click', () => {
  const open = shell.classList.toggle('sidebar-open')
  toggle.setAttribute('aria-expanded', String(open))
  updateSidebarAccess()
})
type Forecast = {
  id: string
  player_name: string | null
  source: 'catalog' | 'manual'
  snapshot_details: Record<string, string | number | null>
  snapshot_date: string
  forecast_date: string
  snapshot_value_eur: number
  predicted_value_eur: number
}

function element(tag: string, text: string, className = '') {
  const node = document.createElement(tag)
  node.className = className
  node.textContent = text
  return node
}

function renderForecast(target: HTMLElement, forecast: Forecast) {
  target.dataset.predictionId = forecast.id
  target.replaceChildren(element('strong', forecast.player_name || 'Unnamed player', 'player-name'),
    element('div', 'Forecast value', 'note'), element('div', money.format(forecast.predicted_value_eur), 'value'),
    element('p', 'Forecast date · ' + dateFormat.format(new Date(forecast.forecast_date)), 'note'))
  if (target === snapshot || target === detail) target.append(button('Add to collection', () => collections.pick(forecast.id)))
  for (const group of manual.querySelectorAll('fieldset')) {
    const list = document.createElement('dl')
    for (const input of group.querySelectorAll<HTMLInputElement | HTMLSelectElement>('input, select')) {
      let label = input.labels![0].querySelector('span')!.textContent!
      let value = forecast.snapshot_details[input.name]
      if (input.name === 'player') value = forecast.player_name
      if (input.name === 'nationality') value ??= forecast.snapshot_details.country_of_citizenship
      if (input.name === 'date') value = dateFormat.format(new Date(forecast.snapshot_date))
      if (input.name === 'value') {
        label = forecast.source === 'manual' ? 'Entered value' : 'Last known value'
        value = money.format(forecast.snapshot_value_eur)
      }
      const row = document.createElement('div')
      row.append(element('dt', label), element('dd', String(value ?? 'Unavailable')))
      list.append(row)
    }
    if (group.querySelector('[name="position"]')) {
      const catalogFields = { sub_position: 'Sub-position', foot: 'Preferred foot', height_in_cm: 'Height (cm)',
        international_caps: 'International caps', international_goals: 'International goals' }
      for (const [key, label] of Object.entries(catalogFields)) {
        const value = forecast.snapshot_details[key]
        if (value == null) continue
        const row = document.createElement('div')
        row.append(element('dt', label), element('dd', String(value)))
        list.append(row)
      }
    }
    target.append(element('h3', group.querySelector('legend')!.textContent!), list)
  }
}

const historyList = document.querySelector<HTMLElement>('#history')!
const historyStatus = document.querySelector<HTMLElement>('#history-status')!
const more = document.querySelector<HTMLButtonElement>('#load-history')!
const predictionPage = document.querySelector<HTMLElement>('#prediction-page')!
const detail = document.querySelector<HTMLElement>('#prediction-detail')!
const workspace = shell.querySelector<HTMLElement>('.app-content')!
let historyCursor: { created_at: string; id: string } | undefined
let historyVersion = 0
let detailVersion = 0

async function openDetails() {
  const version = ++detailVersion
  const id = location.hash.match(/^#predictions\/([a-f0-9-]+)$/i)?.[1]
  predictionPage.hidden = !(id && currentSession)
  workspace.hidden = !predictionPage.hidden
  detail.replaceChildren()
  if (predictionPage.hidden || !supabase) return
  shell.classList.remove('sidebar-open')
  toggle.setAttribute('aria-expanded', 'false')
  updateSidebarAccess()
  predictionPage.querySelector('h1')!.focus()
  detail.textContent = 'Loading prediction…'
  const { data, error } = await supabase.from('predictions').select('*').eq('id', id).maybeSingle()
  if (version !== detailVersion) return
  if (error || !data) detail.textContent = error ? 'Could not load this prediction. Refresh to retry.' : 'This prediction is no longer available.'
  else renderForecast(detail, data as Forecast)
}
window.addEventListener('hashchange', openDetails)

function historyRow(record: Pick<Forecast, 'id' | 'player_name' | 'predicted_value_eur'>) {
  const row = element('div', '', 'history-row')
  const name = record.player_name || 'Unnamed player'
  const link = document.createElement('a')
  link.href = '#predictions/' + record.id
  link.append(element('span', name), element('small', money.format(record.predicted_value_eur)))
  const remove = document.createElement('button')
  remove.textContent = 'Delete prediction'
  remove.onclick = async () => {
    if (!supabase || !confirm('Delete this prediction for ' + name + ' from history and any collections?')) return
    const owner = currentSession?.user.id
    remove.disabled = true
    const { error } = await supabase.from('predictions').delete().eq('id', record.id)
    if (owner !== currentSession?.user.id) return
    if (error) {
      historyStatus.textContent = 'Could not delete the prediction. Try again.'
      remove.disabled = false
      return
    }
    if (location.hash === link.hash) location.hash = 'workspace'
    if (displayedId === record.id) updateSnapshot()
    void loadHistory(true)
  }
  row.append(link, actionMenu(name, [button('Add to collection', () => collections.pick(record.id)), remove]))
  return row
}

async function loadHistory(reset = false) {
  const version = ++historyVersion
  if (reset) {
    historyList.replaceChildren()
    historyCursor = undefined
  }
  more.hidden = true
  if (!currentSession || !supabase) return
  historyStatus.textContent = 'Loading predictions…'
  let request = supabase.from('predictions').select('id,created_at,player_name,predicted_value_eur')
    .order('created_at', { ascending: false }).order('id').limit(16)
  if (historyCursor) {
    const { created_at, id } = historyCursor
    request = request.or(`created_at.lt.${created_at},and(created_at.eq.${created_at},id.gt.${id})`)
  }
  const { data, error } = await request
  if (version !== historyVersion) return
  if (error) {
    historyStatus.textContent = 'Could not load prediction history.'
    more.textContent = 'Retry'
    more.hidden = false
    return
  }
  const page = data.slice(0, 15)
  historyCursor = page.at(-1)
  historyList.append(...page.map(historyRow))
  historyStatus.textContent = historyList.childElementCount ? '' : 'Your recent predictions will appear here.'
  more.textContent = 'Load more'
  more.hidden = data.length <= 15
}
more.onclick = () => void loadHistory()

const collections = setupCollections(() => currentSession, renderForecast, async (offset) => {
  const { data, error } = await supabase!.from('predictions').select('*')
    .order('created_at', { ascending: false }).order('id').range(offset, offset + 49)
  if (error) throw error
  return data as Forecast[]
}, (forecast) => (forecast.player_name || 'Unnamed player') + ' \u00b7 ' + money.format(forecast.predicted_value_eur))

if (supabase) {
  let restoring = true
  let sessionRemovedDuringRestore = false
  let sessionReceivedDuringRestore = false
  const restoreError = 'We could not restore your ScoutX session. Please sign in again.'

  supabase.auth.onAuthStateChange((event, session) => {
    if (event === 'INITIAL_SESSION') return
    if (restoring && event === 'SIGNED_OUT') sessionRemovedDuringRestore = true
    if (restoring) sessionReceivedDuringRestore = !!session
    renderSession(session)
  })

  void supabase.auth.getSession().then(({ data, error }) => {
    if (sessionReceivedDuringRestore) return
    if (error || (sessionRemovedDuringRestore && !data.session)) {
      restoreNotice.textContent = restoreError
    } else {
      renderSession(data.session)
    }
  }).catch(() => {
    if (!sessionReceivedDuringRestore) restoreNotice.textContent = restoreError
  }).finally(() => { restoring = false })
}
