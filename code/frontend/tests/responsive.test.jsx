import React from 'react'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import App from '../src/App'
import MatchModal from '../src/components/MatchModal'
import PosterGrid from '../src/components/PosterGrid'

const candidate = {
  tmdb_id: 303,
  title: 'Viewport Candidate',
  release_date: '2021-05-05',
  vote_average: 8,
  vote_count: 25,
  media_type: 'movie',
}

describe('responsive layout contracts', () => {
  it('keeps visible icon nav with tap-sized controls at 320px', async () => {
    window.innerWidth = 320
    localStorage.setItem('metadatarr_api_key', 'test-key')
    global.fetch.mockImplementation(async (input) => {
      const pathname = new URL(String(input), 'http://localhost').pathname
      if (pathname === '/api/health') {
        return globalThis.jsonResponse({ status: 'healthy' })
      }
      if (pathname === '/api/v1/sources') {
        return globalThis.jsonResponse([])
      }
      if (pathname === '/api/v1/matches') {
        return globalThis.jsonResponse([])
      }
      return globalThis.jsonResponse({})
    })

    const { container } = render(<App />)
    const matchesButton = await screen.findByRole('button', { name: 'Matches' })
    const nav = container.querySelector('nav')

    expect(nav).toBeTruthy()
    expect(nav.querySelectorAll('svg')).toHaveLength(3)
    expect(matchesButton.className).toContain('px-4')
    expect(matchesButton.className).toContain('py-2')
    expect(screen.getByRole('button', { name: 'Sources' }).className).toContain('px-4 py-2')
  })

  it('compacts the header nav to icon-only buttons at 390px', async () => {
    window.innerWidth = 390
    localStorage.setItem('metadatarr_api_key', 'test-key')
    global.fetch.mockImplementation(async (input) => {
      const pathname = new URL(String(input), 'http://localhost').pathname
      if (pathname === '/api/health') {
        return globalThis.jsonResponse({ status: 'healthy' })
      }
      if (pathname === '/api/v1/sources') {
        return globalThis.jsonResponse([])
      }
      if (pathname === '/api/v1/matches') {
        return globalThis.jsonResponse([])
      }
      return globalThis.jsonResponse({})
    })

    const { container } = render(<App />)
    await screen.findByRole('button', { name: 'Matches' })

    const nav = container.querySelector('nav')
    expect(nav).toBeTruthy()
    const buttons = nav.querySelectorAll('button')
    expect(buttons).toHaveLength(3)

    const expectedNames = ['Matches', 'Sources', 'Settings']
    buttons.forEach((button, index) => {
      const name = expectedNames[index]
      expect(button.getAttribute('aria-label')).toBe(name)
      expect(button.getAttribute('title')).toBe(name)

      const label = button.querySelector('span')
      expect(label).toBeTruthy()
      expect(label.className).toContain('hidden')
      expect(label.className).toContain('sm:inline')
    })

    const headerRow = container.querySelector('header .flex-wrap')
    expect(headerRow).toBeTruthy()

    const h1 = container.querySelector('h1')
    expect(h1.className).toContain('text-lg')
    expect(h1.className).toContain('sm:text-2xl')

    const phaseSpan = screen.getByText('Phase 1 MVP')
    expect(phaseSpan.className).toContain('hidden')
    expect(phaseSpan.className).toContain('sm:inline')

    const onlinePill = (await screen.findByText('Online')).parentElement
    expect(onlinePill.className).toContain('hidden')
    expect(onlinePill.className).toContain('sm:flex')
  })

  it('uses two-column mobile grid classes at 375px', async () => {
    window.innerWidth = 375
    global.fetch.mockImplementation(async () =>
      globalThis.jsonResponse({
        items: [
          {
            id: 'Alpha (2020)',
            title: 'Alpha',
            folder_path: 'Alpha (2020)',
            year: 2020,
            matched: true,
            match_id: 10,
            tmdb_id: 101,
          },
        ],
        total_items: 1,
        matched_count: 1,
        unmatched_count: 0,
      }),
    )

    const { container } = render(<PosterGrid sourceId={1} mediaType="movie" filter="all" />)
    await screen.findAllByText('Alpha')

    const grid = container.querySelector('.grid')
    expect(grid.className).toContain('grid-cols-2')
    expect(grid.className).toContain('gap-4')
    expect(grid.className).toContain('md:grid-cols-4')
  })

  it('keeps poster actions reachable on touch at 390px', async () => {
    window.innerWidth = 390
    localStorage.setItem('metadatarr_api_key', 'test-key')
    global.fetch.mockImplementation(async (input, init = {}) => {
      const pathname = new URL(String(input), 'http://localhost').pathname
      if (/^\/api\/v1\/sources\/\d+\/items$/.test(pathname)) {
        return globalThis.jsonResponse({
          items: [
            {
              id: 'Alpha (2020)',
              title: 'Alpha',
              folder_path: 'Alpha (2020)',
              year: 2020,
              matched: true,
              match_id: 10,
              tmdb_id: 101,
              media_type: 'movie',
            },
          ],
          total_items: 1,
          matched_count: 1,
          unmatched_count: 0,
        })
      }
      if (pathname === '/api/v1/matches/10' && init.method === 'DELETE') {
        return globalThis.jsonResponse(null, 204)
      }
      return globalThis.jsonResponse({})
    })

    const { container } = render(<PosterGrid sourceId={1} mediaType="movie" filter="all" />)
    expect((await screen.findAllByText('Alpha'))[0]).toBeTruthy()

    const unmatch = screen.getByRole('button', { name: 'Unmatch' })
    expect(unmatch).toBeTruthy()

    const overlay = container.querySelector('.poster-actions')
    expect(overlay).toBeTruthy()

    const buttons = overlay.querySelectorAll('button')
    expect(buttons.length).toBeGreaterThan(0)
    buttons.forEach((button) => {
      expect(button.className).toContain('min-h-[44px]')
      expect(button.className).toContain('min-w-[44px]')
    })

    fireEvent.click(unmatch)
    expect(window.confirm).toHaveBeenCalledWith('Unmatch "Alpha"?')
    expect(
      global.fetch.mock.calls.some(
        ([input, init]) =>
          new URL(String(input), 'http://localhost').pathname === '/api/v1/matches/10' &&
          init?.method === 'DELETE',
      ),
    ).toBe(true)
  })

  it('gives matches primary controls 44px touch targets at 390px', async () => {
    window.innerWidth = 390
    localStorage.setItem('metadatarr_api_key', 'test-key')
    global.fetch.mockImplementation(async (input) => {
      const pathname = new URL(String(input), 'http://localhost').pathname
      if (pathname === '/api/health') {
        return globalThis.jsonResponse({ status: 'healthy' })
      }
      if (pathname === '/api/v1/sources') {
        return globalThis.jsonResponse([
          { id: 1, name: 'Media', source_type: 'local', base_path: '/mnt/media' },
        ])
      }
      if (pathname === '/api/v1/matches') {
        return globalThis.jsonResponse([])
      }
      if (/^\/api\/v1\/sources\/\d+\/items$/.test(pathname)) {
        return globalThis.jsonResponse({
          items: [],
          total_items: 0,
          matched_count: 0,
          unmatched_count: 0,
        })
      }
      return globalThis.jsonResponse({})
    })

    render(<App />)

    const movieToggle = await screen.findByRole('button', { name: 'Movies' })
    const tvToggle = screen.getByRole('button', { name: 'TV Shows' })
    for (const toggle of [movieToggle, tvToggle]) {
      expect(toggle.className).toContain('min-h-[44px]')
      expect(toggle.className).toContain('md:min-h-0')
    }

    const refresh = screen.getByTitle('Refresh matches')
    expect(refresh.className).toContain('min-h-[44px]')
    expect(refresh.className).toContain('min-w-[44px]')
    expect(refresh.className).toContain('md:min-h-0')
    expect(refresh.className).toContain('md:min-w-0')

    const sourceSelect = screen.getByRole('combobox')
    expect(sourceSelect.className).toContain('min-h-[44px]')
    expect(sourceSelect.className).toContain('md:min-h-0')

    const allChip = screen.getByRole('button', { name: 'All' })
    expect(allChip.className).toContain('filter-chip')
    expect(allChip.className).toContain('min-h-[44px]')
    expect(allChip.className).toContain('min-w-[44px]')
    expect(allChip.className).toContain('md:min-h-0')
    expect(allChip.className).toContain('md:min-w-0')
  })

  it('uses tablet grid classes and a viewport-bounded modal at 820px', async () => {
    window.innerWidth = 820
    global.fetch.mockImplementation(async () =>
      globalThis.jsonResponse({ candidates: [candidate], total_results: 1 }),
    )

    const { container } = render(
      <MatchModal
        item={{ title: 'Viewport Item', year: 2021, folder_path: 'Viewport Item (2021)' }}
        sourceId={1}
        mediaType="movie"
        onClose={vi.fn()}
        onComplete={vi.fn()}
      />,
    )

    expect(await screen.findByText('Viewport Candidate')).toBeTruthy()
    const overlay = container.firstChild
    const panel = overlay.firstChild
    const results = container.querySelector('.grid')

    expect(overlay.className).toContain('fixed inset-0')
    expect(overlay.className).toContain('p-4')
    expect(panel.className).toContain('w-full')
    expect(panel.className).toContain('max-w-4xl')
    expect(panel.className).toContain('max-h-[90vh]')
    expect(results.className).toContain('grid-cols-1')
    expect(results.className).toContain('md:grid-cols-2')
    await waitFor(() => {
      expect(screen.getByText('Select a match from the results').className).toContain('text-sm')
    })
  })
})


describe('mobile hamburger navigation contracts', () => {
  it('opens and closes the hamburger menu and navigates from it', async () => {
    window.innerWidth = 390
    window.location.hash = ''
    localStorage.setItem('metadatarr_api_key', 'test-key')
    global.fetch.mockImplementation(async (input) => {
      const pathname = new URL(String(input), 'http://localhost').pathname
      if (pathname === '/api/health') {
        return globalThis.jsonResponse({ status: 'healthy' })
      }
      if (pathname === '/api/v1/sources') {
        return globalThis.jsonResponse([])
      }
      if (pathname === '/api/v1/matches') {
        return globalThis.jsonResponse([])
      }
      return globalThis.jsonResponse({})
    })

    render(<App />)
    const openButton = await screen.findByRole('button', { name: 'Open menu' })
    expect(openButton.getAttribute('aria-expanded')).toBe('false')

    fireEvent.click(openButton)

    const mobileNav = screen.getByRole('navigation', { name: 'Mobile navigation' })
    expect(within(mobileNav).getByRole('button', { name: 'Matches' })).toBeTruthy()
    expect(within(mobileNav).getByRole('button', { name: 'Sources' })).toBeTruthy()
    expect(within(mobileNav).getByRole('button', { name: 'Settings' })).toBeTruthy()
    expect(within(mobileNav).getAllByRole('button')).toHaveLength(3)

    fireEvent.click(within(mobileNav).getByRole('button', { name: 'Sources' }))

    expect(screen.queryByRole('navigation', { name: 'Mobile navigation' })).toBeNull()
    expect(window.location.hash).toBe('#sources')
    expect(screen.getByRole('button', { name: 'Open menu' })).toBeTruthy()
  })
})
