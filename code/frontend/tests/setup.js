import { afterEach, beforeEach, vi } from 'vitest'
import { setAuthRequired } from '../src/api'

const jsonResponse = (body, status = 200) => ({
  ok: status >= 200 && status < 300,
  status,
  json: async () => body,
  text: async () => JSON.stringify(body),
  headers: {
    get: () => null,
  },
})

globalThis.jsonResponse = jsonResponse

beforeEach(() => {
  localStorage.clear()
  setAuthRequired(true)
  global.fetch = vi.fn(async () => jsonResponse({}))
  window.confirm = vi.fn(() => true)

  Object.defineProperty(navigator, 'clipboard', {
    configurable: true,
    value: {
      writeText: vi.fn(async () => {}),
    },
  })

  window.matchMedia = vi.fn().mockImplementation((query) => ({
    matches: false,
    media: query,
    onchange: null,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    addListener: vi.fn(),
    removeListener: vi.fn(),
    dispatchEvent: vi.fn(),
  }))
})

afterEach(() => {
  vi.clearAllMocks()
})
