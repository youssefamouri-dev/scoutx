import type { Session } from '@supabase/supabase-js'

type Collection = { id: string; name: string }

export function button(label: string, click: () => void) {
  const node = document.createElement('button')
  node.type = 'button'
  node.textContent = label
  node.onclick = click
  return node
}

export function actionMenu(name: string, actions: HTMLButtonElement[]) {
  const wrap = document.createElement('div')
  const panel = document.createElement('div')
  panel.popover = 'auto'
  panel.className = 'row-actions'
  const trigger = button('⋯', () => {})
  trigger.setAttribute('aria-label', 'Actions for ' + name)
  trigger.popoverTargetElement = panel
  panel.addEventListener('toggle', () => {
    if (!panel.matches(':popover-open')) return
    const rect = trigger.getBoundingClientRect()
    panel.style.left = Math.max(8, rect.right - panel.offsetWidth) + 'px'
    panel.style.top = Math.min(innerHeight - panel.offsetHeight - 8, rect.bottom) + 'px'
    actions[0].focus()
  })
  panel.addEventListener('click', () => panel.hidePopover(), true)
  panel.append(...actions)
  wrap.append(trigger, panel)
  return wrap
}

export function setupCollections<F extends { id: string }>(
  session: () => Session | null, render: (node: HTMLElement, forecast: F) => void,
  page: (offset: number) => Promise<F[]>, label: (forecast: F) => string,
) {
  const list = document.querySelector<HTMLElement>('#collections')!
  const status = document.querySelector<HTMLElement>('#collection-status')!
  const modal = document.createElement('dialog')
  modal.className = 'collection-dialog'
  modal.setAttribute('aria-labelledby', 'collection-title')
  modal.innerHTML = '<button class="close" aria-label="Close">×</button><h2 id="collection-title"></h2><div class="collection-body"></div><p role="status"></p>'
  document.body.append(modal)
  const body = modal.querySelector<HTMLElement>('.collection-body')!
  const notice = modal.querySelector<HTMLElement>('[role=status]')!
  let version = 0
  let listVersion = 0
  let busy = false
  const close = () => modal.close()
  modal.querySelector('button')!.onclick = close
  modal.oncancel = event => { if (busy) event.preventDefault() }

  function open(title: string) {
    const current = ++version
    modal.querySelector('h2')!.textContent = title
    body.replaceChildren()
    notice.textContent = ''
    if (!modal.open) modal.showModal()
    return () => version === current && modal.open
  }

  function api<T>(path?: string, method?: string, payload?: object): Promise<T>
  async function api(path = '', method = 'GET', payload?: object): Promise<unknown> {
    const token = session()?.access_token
    if (!token) throw Error('Sign in to access your collections.')
    const res = await fetch('/api/collections' + path, {
      method, headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' },
      body: payload && JSON.stringify(payload),
    })
    if (res.status === 404 && method === 'DELETE' && path.includes('/items/')) return
    if (!res.ok) throw Error(res.status === 404 ? 'This item is no longer available.' : 'Request failed. Try again.')
    return res.status === 204 ? undefined : await res.json()
  }

  async function submit(work: () => Promise<void>, failure?: string) {
    if (busy) return
    const current = version
    busy = true
    body.inert = true
    modal.querySelector('button')!.disabled = true
    notice.textContent = 'Saving…'
    try { await work() } catch (error) {
      if (version === current) notice.textContent = failure ?? (error instanceof Error ? error.message : 'Could not save. Try again.')
    } finally {
      busy = false
      body.inert = false
      modal.querySelector('button')!.disabled = false
    }
  }

  async function refresh() {
    const current = ++listVersion
    try {
      const rows = await api<Collection[]>()
      if (current !== listVersion) return
      list.replaceChildren()
      for (const collection of rows) {
        const row = document.createElement('div')
        row.className = 'history-row'
        const edit = () => void editor(collection)
        const title = button(collection.name, edit)
        title.className = 'collection-name'
        row.append(title, actionMenu(collection.name, [button('Edit collection', edit),
          button('Rename collection', () => naming(collection)), button('Delete collection', () => deletion(collection))]))
        list.append(row)
      }
      status.textContent = rows.length ? '' : 'Your collections will appear here.'
    } catch {
      if (current === listVersion) {
        status.textContent = 'Could not load collections. '
        status.append(button('Retry', refresh))
      }
    }
  }

  function deletion(c: Collection) {
    const active = open('Delete collection?')
    const copy = document.createElement('p')
    copy.textContent = 'Delete “' + c.name + '”? Its predictions will remain in your history and other collections.'
    body.append(copy, button('Cancel', close), button('Delete collection', () => submit(async () => {
      await api('/' + c.id, 'DELETE')
      if (active()) { close(); await refresh() }
    })))
  }

  function naming(c?: Collection, prediction?: string) {
    const active = open(c ? 'Rename collection' : 'New collection')
    const form = document.createElement('form')
    const input = document.createElement('input')
    input.required = true
    input.value = c?.name ?? ''
    const field = document.createElement('label')
    field.textContent = 'Collection name'
    field.append(input)
    const save = document.createElement('button')
    save.textContent = c ? 'Save name' : prediction ? 'Create and add' : 'Create collection'
    form.append(field, save)
    body.append(form)
    input.focus()
    input.select()
    let created: Collection | undefined
    form.onsubmit = event => {
      event.preventDefault()
      if (!input.value.trim()) { notice.textContent = 'Enter a collection name.'; return }
      void submit(async () => {
        const name = { name: input.value.trim() }
        if (!created) created = await api<Collection>(c ? '/' + c.id : '', c ? 'PATCH' : 'POST', name)
        if (!active()) return
        input.readOnly = true
        void refresh()
        if (prediction) await api('/' + created.id + '/items', 'POST', { prediction_id: prediction })
        if (active()) close()
      })
    }
  }

  async function pick(id: string) {
    const active = open('Add to collection')
    const search = document.createElement('input')
    search.type = 'search'
    search.placeholder = 'Search collections'
    search.setAttribute('aria-label', search.placeholder)
    const choices = document.createElement('div')
    body.append(search, choices, button('Add to new collection', () => naming(undefined, id)))
    notice.textContent = 'Loading collections…'
    search.focus()
    try {
      const rows = await api<Collection[]>()
      if (!active()) return
      const filter = () => {
        const matches = rows.filter(c => c.name.toLowerCase().includes(search.value.trim().toLowerCase()))
        choices.replaceChildren(...matches.map(c => button(c.name, () => submit(async () => {
          await api('/' + c.id + '/items', 'POST', { prediction_id: id })
          if (active()) { close(); status.textContent = 'Added to ' + c.name + '.' }
        }))))
        notice.textContent = matches.length ? '' : rows.length ? 'No matching collections.' : 'Create your first collection below.'
      }
      search.oninput = filter
      filter()
    } catch { if (active()) notice.replaceChildren('Could not load collections. ', button('Retry', () => pick(id))) }
  }

  async function editor(c: Collection) {
    const active = open(c.name)
    notice.textContent = 'Loading predictions…'
    try {
      const { forecasts } = await api<{ forecasts: F[] }>('/' + c.id)
      if (!active()) return
      notice.textContent = ''
      const saved = new Set(forecasts.map(f => f.id))
      const draft = new Map(forecasts.map(f => [f.id, f]))
      const members = document.createElement('div')
      const choices = document.createElement('div')
      const draw = () => {
        members.replaceChildren()
        if (!draft.size) members.textContent = 'No predictions in this collection.'
        for (const f of draft.values()) {
          const row = document.createElement('article')
          const details = document.createElement('details')
          const summary = document.createElement('summary')
          summary.textContent = label(f)
          const stats = document.createElement('div')
          stats.className = 'snapshot'
          details.addEventListener('toggle', () => { if (details.open && !stats.hasChildNodes()) render(stats, f) })
          details.append(summary, stats)
          row.append(details, button('Remove', () => { draft.delete(f.id); draw(); choices.replaceChildren() }))
          members.append(row)
        }
      }
      const add = button('Add predictions', () => load(0))
      async function load(offset: number) {
        if (add.disabled) return
        add.disabled = true
        if (!offset) choices.replaceChildren()
        notice.textContent = 'Loading predictions…'
        try {
          const records = await page(offset)
          if (!active()) return
          choices.querySelector('.next-page')?.remove()
          for (const f of records.filter(f => !draft.has(f.id))) {
            const choice = button('Add ' + label(f), () => { draft.set(f.id, f); choice.remove(); draw() })
            choices.append(choice)
          }
          if (records.length === 50) {
            const next = button('Load more predictions', () => load(offset + 50))
            next.className = 'next-page'
            choices.append(next)
          }
          notice.textContent = choices.childElementCount ? '' : 'No more predictions to add.'
        } catch { if (active()) notice.textContent = 'Could not load predictions. Select Add predictions to retry.' }
        finally { add.disabled = false }
      }
      draw()
      body.append(members, add, choices, button('Save changes', () => submit(async () => {
        for (const id of [...saved]) {
          if (!active()) return
          if (draft.has(id)) continue
          await api('/' + c.id + '/items/' + id, 'DELETE')
          saved.delete(id)
        }
        for (const id of draft.keys()) {
          if (!active()) return
          if (saved.has(id)) continue
          await api('/' + c.id + '/items', 'POST', { prediction_id: id })
          saved.add(id)
        }
        if (active()) { close(); status.textContent = 'Saved changes to ' + c.name + '.' }
      }, 'Could not finish saving. Select Save changes to retry the remaining edits.')))
    } catch { if (active()) notice.replaceChildren('Could not open collection. ', button('Retry', () => editor(c))) }
  }

  document.querySelector<HTMLButtonElement>('#new-collection')!.onclick = () => naming()
  return { pick, reset() {
    version++
    listVersion++
    close()
    list.replaceChildren()
    status.textContent = ''
    if (session()) void refresh()
  } }
}
