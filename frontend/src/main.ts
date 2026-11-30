type Player = {
  name: string
  club: string
  position: string
  value: number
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
const snapshotDate = '2025-06-30'
const money = new Intl.NumberFormat('en-IE', {
  style: 'currency',
  currency: 'EUR',
  maximumFractionDigits: 0,
})
const dateFormat = new Intl.DateTimeFormat('en-GB', {
  dateStyle: 'medium',
  timeZone: 'UTC',
})

function field(name: string, label: string, type = 'text', bounds = '') {
  return `<label>${label}<input name="${name}" type="${type}" ${bounds}></label>`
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
  <p class="note">Sample catalog · Illustrative season-end values</p><div class="results"></div></section>
  <form id="manual" hidden>
    <fieldset><legend>Player profile</legend><div class="form-grid">
    ${field('player', 'Player name')}${field('club', 'Club')}${field('competition', 'Competition')}
    <label>Position<select name="position"><option value="">Select position</option><option>Goalkeeper</option><option>Defender</option><option>Midfielder</option><option>Forward</option></select></label>
    ${field('age', 'Age', 'number', 'min="1" max="100"')}${field('nationality', 'Nationality')}
    </div></fieldset>
    <fieldset><legend>Season statistics</legend><div class="form-grid">
    ${stat('appearances', 'Appearances')}${stat('minutes', 'Minutes played')}${stat('goals', 'Goals')}${stat('assists', 'Assists')}${stat('yellow', 'Yellow cards')}${stat('red', 'Red cards')}
    </div></fieldset>
    <fieldset><legend>Season-end valuation</legend><div class="form-grid">
    ${field('date', 'Snapshot date', 'date')}${field('value', 'Last market value (€)', 'number', 'min="0" step="1"')}
    </div></fieldset>
  </form>
  <div class="snapshot" aria-live="polite" hidden><span class="note">Last known market value</span>
  <div class="value"></div><strong class="player-name"></strong><p class="note dates"></p></div>
  <button type="button" class="cta generate">Generate forecast <b aria-hidden="true">↗</b></button>`

const lookup = tool.querySelector<HTMLElement>('#lookup')!
const manual = tool.querySelector<HTMLFormElement>('#manual')!
const query = tool.querySelector<HTMLInputElement>('#query')!
const results = tool.querySelector<HTMLElement>('.results')!
const snapshot = tool.querySelector<HTMLElement>('.snapshot')!
const sourceButtons = tool.querySelectorAll<HTMLButtonElement>('.tabs button')
let selected: Player | undefined

function baselineDate(date: Date) {
  const lastDay = new Date(
    Date.UTC(date.getUTCFullYear(), date.getUTCMonth() + 7, 0),
  )
  lastDay.setUTCDate(Math.min(date.getUTCDate(), lastDay.getUTCDate()))
  return lastDay
}

function updateSnapshot() {
  const custom = !manual.hidden
  const data = new FormData(manual)
  const amount = custom ? String(data.get('value') ?? '') : selected?.value
  snapshot.hidden = amount === undefined || amount === '' || Number(amount) < 0
  if (snapshot.hidden) return
  const date = new Date(custom ? String(data.get('date')) : snapshotDate)
  snapshot.querySelector('.value')!.textContent = money.format(Number(amount))
  snapshot.querySelector('.player-name')!.textContent = custom
    ? String(data.get('player'))
    : selected!.name
  snapshot.querySelector('.dates')!.textContent = Number.isNaN(date.getTime())
    ? 'Enter a snapshot date to see the six-month horizon.'
    : `Snapshot ${dateFormat.format(date)} · Baseline for ${dateFormat.format(baselineDate(date))} assumes the same value.`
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
function selectPlayer(player: Player) {
  selected = player
  query.value = player.name
  results.replaceChildren()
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

function showPlayers() {
  const matches = catalog.filter((player) =>
    normalize(player.name).includes(normalize(query.value)),
  )
  results.replaceChildren()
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
  button.addEventListener('click', () => setSource(index === 1)),
)
manual.addEventListener('input', updateSnapshot)
manual.addEventListener('submit', (event) => event.preventDefault())
showPlayers()

const dialog = document.querySelector('dialog')!
for (const trigger of document.querySelectorAll(
  'button[data-auth], .generate',
)) {
  trigger.addEventListener('click', () => dialog.showModal())
}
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
