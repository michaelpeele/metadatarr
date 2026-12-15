import React from 'react'
import { render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import ImportBanner from '../src/components/ImportBanner'
import PosterGrid from '../src/components/PosterGrid'

const itemsResponse = (items) => ({
  items,
  total_items: items.length,
  matched_count: items.filter((e) => e.matched).length,
  unmatched_count: items.filter((e) => !e.matched).length,
})

const baseItem = {
  id: 'Alpha (2020)',
  title: 'Alpha',
  folder_path: 'Alpha (2020)',
  year: 2020,
  matched: true,
  match_id: 10,
  tmdb_id: 101,
  media_type: 'movie',
  poster_path: null,
}

describe('import banner', () => {
  it('shows running progress with current item', async () => {
    global.fetch.mockImplementation(async (input) => {
      const url = new URL(String(input), 'http://localhost')
      if (url.pathname === '/api/v1/import/status') {
        return globalThis.jsonResponse({
          job_id: 'job-1',
          state: 'running',
          running: true,
          phase: 'importing',
          total: 10,
          processed: 4,
          cached: 3,
          skipped: 1,
          failed: 0,
          current_item: 'Alpha (2020)',
        })
      }
      return globalThis.jsonResponse({})
    })

    render(<ImportBanner />)
    expect(await screen.findByText(/Loading metadata/)).toBeTruthy()
    expect(screen.getByText(/4 \/ 10/)).toBeTruthy()
    expect(screen.getByText('Alpha (2020)')).toBeTruthy()
  })

  it('hides when idle', async () => {
    global.fetch.mockImplementation(async () =>
      globalThis.jsonResponse({ state: 'idle', running: false }),
    )
    const { container } = render(<ImportBanner />)
    await waitFor(() => {
      expect(global.fetch.mock.calls.length).toBeGreaterThan(0)
    })
    expect(container.textContent).toBe('')
  })
})

describe('poster grid live refresh', () => {
  it('refills poster when importTick changes without unmounting', async () => {
    let poster = null
    global.fetch.mockImplementation(async (input) => {
      const url = new URL(String(input), 'http://localhost')
      if (url.pathname.match(/^\/api\/v1\/sources\/\d+\/items$/)) {
        return globalThis.jsonResponse(
          itemsResponse([{ ...baseItem, poster_path: poster }]),
        )
      }
      if (url.pathname === '/api/v1/import/status') {
        return globalThis.jsonResponse({ state: 'idle', running: false })
      }
      return globalThis.jsonResponse({})
    })

    const { rerender } = render(
      <PosterGrid sourceId={1} mediaType="movie" filter="all" importTick={0} />,
    )
    expect((await screen.findAllByText('Alpha'))[0]).toBeTruthy()
    expect(document.querySelector('img')).toBeNull()

    poster = 'https://image.tmdb.org/t/p/w500/alpha.jpg'
    rerender(<PosterGrid sourceId={1} mediaType="movie" filter="all" importTick={1} />)

    await waitFor(() => {
      expect(document.querySelector('img')?.getAttribute('src')).toContain('alpha.jpg')
    })
  })
})
