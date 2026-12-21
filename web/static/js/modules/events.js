const STREAM_URL = "/api/events"
const RECONNECT_MIN_MS = 1000
const RECONNECT_MAX_MS = 30000

const handlers = new Map()
let eventSource = null
let reconnectDelay = RECONNECT_MIN_MS
let reconnectTimer = null
let started = false

function dispatch(type, data) {
  const set = handlers.get(type)
  if (!set) return
  for (const fn of set) {
    try {
      fn(data)
    } catch (_err) {
      // Swallow handler errors so one bad subscriber doesn't break the bus.
    }
  }
}

function handleSnapshot(snapshot) {
  if (!snapshot || typeof snapshot !== "object") return
  for (const [type, data] of Object.entries(snapshot)) {
    dispatch(type, data)
  }
}

/**
 * Open a server-sent event stream on ``url``. Each message's JSON goes to ``handlers.message``, and an
 * event named ``name`` to ``handlers[name]`` (a message that isn't JSON is skipped); an error closes the
 * stream and calls ``handlers.error``, which decides whether and when to open it again. Returns the
 * EventSource, to close it.
 */
export function openStream(url, handlers) {
  const source = new EventSource(url)
  for (const [name, handler] of Object.entries(handlers)) {
    if (name === "error") continue
    const listener = e => {
      let data
      try {
        data = JSON.parse(e.data)
      } catch (_err) {
        return
      }
      handler(data)
    }
    if (name === "message") source.onmessage = listener
    else source.addEventListener(name, listener)
  }
  source.onerror = () => {
    source.close()
    handlers.error?.()
  }
  return source
}

function connect() {
  eventSource?.close()
  try {
    eventSource = openStream(STREAM_URL, {
      snapshot: snapshot => {
        handleSnapshot(snapshot)
        reconnectDelay = RECONNECT_MIN_MS
      },
      message: event => {
        if (event?.type) dispatch(event.type, event.data)
      },
      error: () => {
        eventSource = null
        scheduleReconnect()
      },
    })
  } catch (_e) {
    scheduleReconnect()
  }
}

function scheduleReconnect() {
  if (reconnectTimer) return
  const delay = reconnectDelay
  reconnectDelay = Math.min(reconnectDelay * 2, RECONNECT_MAX_MS)
  reconnectTimer = setTimeout(() => {
    reconnectTimer = null
    connect()
  }, delay)
}

export function onEvent(type, handler) {
  if (!handlers.has(type)) handlers.set(type, new Set())
  handlers.get(type).add(handler)
  return () => handlers.get(type)?.delete(handler)
}

export function initEvents() {
  if (started) return
  started = true
  connect()
  window.addEventListener("pagehide", () => {
    if (reconnectTimer) {
      clearTimeout(reconnectTimer)
      reconnectTimer = null
    }
    eventSource?.close()
    eventSource = null
  })
}
